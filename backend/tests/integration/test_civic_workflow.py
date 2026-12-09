"""P5-01 R12: the repair workflow across the Civic API → PostgreSQL (PostGIS) → Redis
``notify.outbound`` (testcontainers; the real app in-process, RS256 tokens from a throw-away key).

Flow: triage → assign (Omar's crew) → reassign (Tarek's crew) → reassign back → start travel → start
work → completion at 51 m (``OUTSIDE_GEOFENCE``) → an 11-minute-old photo (``PHOTO_TOO_OLD``)
→ completion at 49 m → RESOLVED. Then the parallel double assignment of the same crew. Capture
points are made with PostGIS ``ST_Project`` (geodesic), never with degree arithmetic.
"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from citypulse_common.auth import AUDIENCE, ISSUER, StaticKeySource, rsa_public_jwk
from citypulse_common.settings import BaseServiceSettings
from citypulse_common.streams import NOTIFY_OUTBOUND
from civic.config import Settings
from civic.domain.media import new_media_key
from civic.main import API_PREFIX, build_services, create_app, create_redis, install_services
from pg_harness import Postgres

TICKETS = f"{API_PREFIX}/tickets"
WORK_ORDERS = f"{API_PREFIX}/work-orders"
PIN = (30.0444, 31.2357)  # lat, lng
# The seed's user ids (identity), used only as JWT subjects and crew members here. The crews,
# zone and category are this test's own (created and removed by the fixture), so the shared
# server keeps no rows that other civic tests could match (e.g. a zone over their points).
MONA = UUID("7c1a0000-0000-4000-8000-000000000001")  # MANAGER
DINA = UUID("7c1a0000-0000-4000-8000-000000000002")  # DISPATCHER
OMAR = UUID("7c1a0000-0000-4000-8000-000000000004")  # WORKER, the test's roads crew
TAREK = UUID("7c1a0000-0000-4000-8000-000000000008")  # WORKER, the test's parks crew
SARA = UUID("7c1a0000-0000-4000-8000-000000000009")  # CITIZEN, reporter
NOUR = UUID("7c1a0000-0000-4000-8000-000000000011")  # CITIZEN, upvoter


@dataclass
class World:
    client: httpx.AsyncClient
    admin: AsyncEngine
    redis: Redis
    key: RSAPrivateKey
    roads: int  # crew of Omar
    parks: int  # crew of Tarek
    category: int

    def auth(self, sub: UUID, role: str) -> dict[str, str]:
        now = int(time.time())
        claims = {
            "sub": str(sub),
            "role": role,
            "kyc_status": "VERIFIED",
            "phone": "+201000000000",
            "iss": ISSUER,
            "aud": AUDIENCE,
            "iat": now,
            "exp": now + 900,
        }
        kid = rsa_public_jwk(self.key.public_key())["kid"]
        token = jwt.encode(claims, self.key, algorithm="RS256", headers={"kid": kid})
        return {"Authorization": f"Bearer {token}"}

    async def sql(self, statement: str, params: dict[str, Any] | None = None) -> list[Any]:
        async with self.admin.begin() as conn:
            result = await conn.execute(text(statement), params or {})
            return list(result.all()) if result.returns_rows else []

    async def ticket(self) -> UUID:
        """A SUBMITTED ticket at PIN reported by Sara (+ history row), upvoted by Nour."""
        rows = await self.sql(
            """
            INSERT INTO civic.tickets (intake_receipt_id, reporter_id, category_id, status,
                                       location)
            VALUES (gen_random_uuid(), :sara, :category, 'SUBMITTED',
                    ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography)
            RETURNING id
            """,
            {"sara": SARA, "category": self.category, "lat": PIN[0], "lng": PIN[1]},
        )
        ticket_id = UUID(str(rows[0].id))
        await self.sql(
            "INSERT INTO civic.ticket_subscribers (ticket_id, user_id, source)"
            " VALUES (:t, :sara, 'REPORTER'), (:t, :nour, 'UPVOTE')",
            {"t": ticket_id, "sara": SARA, "nour": NOUR},
        )
        await self.sql(
            "INSERT INTO civic.ticket_status_history (ticket_id, from_status, to_status,"
            " actor_id, actor_role) VALUES (:t, NULL, 'SUBMITTED', :sara, 'CITIZEN')",
            {"t": ticket_id, "sara": SARA},
        )
        return ticket_id

    async def point(self, metres: float, azimuth: float = 135.0) -> tuple[float, float]:
        rows = await self.sql(
            """
            SELECT ST_Y(p::geometry) AS lat, ST_X(p::geometry) AS lng FROM (
              SELECT ST_Project(ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography,
                                CAST(:m AS float8), radians(CAST(:az AS float8))) AS p) q
            """,
            {"lat": PIN[0], "lng": PIN[1], "m": metres, "az": azimuth},
        )
        return float(rows[0].lat), float(rows[0].lng)

    async def pushes(self) -> list[tuple[str, str, str]]:
        """(template, user_id, dedupe_key) of every notify.outbound entry, in order."""
        out = []
        for _, fields in await self.redis.xrange(NOTIFY_OUTBOUND, "-", "+"):
            data = json.loads(fields["data"])
            assert fields["type"] == "notify.push"
            assert fields["producer"] == "civic"
            assert "+20" not in fields["data"]  # never a phone number in a push
            out.append((data["template"], data["user_id"], data["dedupe_key"]))
        return out


SETUP = [
    "INSERT INTO civic.departments (code, name) VALUES ('ROADS_P501', 'Roads P5-01')",
    "INSERT INTO civic.categories (department_id, code, name, sla_hours, sort_order)"
    " SELECT id, 'POTHOLE_P501', 'Pothole P5-01', 48, 90 FROM civic.departments"
    " WHERE code = 'ROADS_P501'",
    # far from every civic test point (Aswan), so it never resolves another test's zone
    "INSERT INTO civic.zones (name, boundary) VALUES ('Aswan P5-01',"
    " ST_Buffer(ST_SetSRID(ST_MakePoint(32.8998, 24.0889), 4326)::geography, 500))",
    "INSERT INTO civic.crews (zone_id, department_id, name)"
    " SELECT z.id, d.id, n FROM civic.zones z, civic.departments d,"
    " unnest(ARRAY['Roads P5-01', 'Parks P5-01']) AS n"
    " WHERE z.name = 'Aswan P5-01' AND d.code = 'ROADS_P501'",
]
TEARDOWN = [
    "TRUNCATE civic.tickets CASCADE",
    "DELETE FROM civic.crew_members WHERE crew_id IN"
    " (SELECT id FROM civic.crews WHERE name LIKE '% P5-01')",
    "DELETE FROM civic.crews WHERE name LIKE '% P5-01'",
    "DELETE FROM civic.zones WHERE name = 'Aswan P5-01'",
    "DELETE FROM civic.categories WHERE code = 'POTHOLE_P501'",
    "DELETE FROM civic.departments WHERE code = 'ROADS_P501'",
]


async def _run(engine: AsyncEngine, statements: list[str]) -> None:
    async with engine.begin() as conn:
        for statement in statements:
            await conn.execute(text(statement))


@pytest.fixture
async def world(
    migrations: Postgres,
    settings: BaseServiceSettings,
    engines: dict[str, AsyncEngine],
    redis: Redis,
    tmp_path: Path,
) -> AsyncIterator[World]:
    admin = engines["admin"]
    await _run(admin, TEARDOWN)  # a previous run that died half-way
    await _run(admin, SETUP)
    async with admin.begin() as conn:
        rows = await conn.execute(
            text("SELECT name, id FROM civic.crews WHERE name LIKE '% P5-01'")
        )
        crews: dict[str, int] = {str(r.name): int(r.id) for r in rows}
        category = (
            await conn.execute(text("SELECT id FROM civic.categories WHERE code = 'POTHOLE_P501'"))
        ).scalar_one()
        await conn.execute(
            text(
                "INSERT INTO civic.crew_members (crew_id, user_id, display_name)"
                " VALUES (:roads, :omar, 'Omar'), (:parks, :tarek, 'Tarek')"
            ),
            {
                "roads": crews["Roads P5-01"],
                "parks": crews["Parks P5-01"],
                "omar": OMAR,
                "tarek": TAREK,
            },
        )
    secrets = tmp_path / "secrets"
    secrets.mkdir()
    (secrets / "redis_password").write_text((settings.secrets_dir / "redis_password").read_text())
    (secrets / "minio_root_user").write_text("citypulse-test")
    (secrets / "minio_root_password").write_text("test-secret-key-0123456789")
    civic_settings = Settings(
        secrets_dir=secrets,
        redis_host=settings.redis_host,
        redis_port=settings.redis_port,
        storage_public_endpoint="http://localhost:9000",
    )
    client_redis = create_redis(civic_settings)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    services = await build_services(civic_settings, engine=engines["civic_svc"], redis=client_redis)
    services.keys = StaticKeySource([key.public_key()])
    app = create_app(civic_settings, services=services)
    install_services(app, services)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://civic") as client:
        try:
            yield World(
                client, admin, redis, key, crews["Roads P5-01"], crews["Parks P5-01"], category
            )
        finally:
            await client_redis.aclose()
            await _run(admin, TEARDOWN)


def completion(lat: float, lng: float, age: timedelta = timedelta(seconds=15)) -> dict[str, Any]:
    shot = datetime.now(UTC) - age
    return {
        "media_key": new_media_key(OMAR, uuid4()),
        "capture_location": {"lat": lat, "lng": lng, "accuracy_m": 7.0},
        "captured_at": shot.isoformat().replace("+00:00", "Z"),
    }


async def test_repair_flow_end_to_end(world: World) -> None:
    ticket = await world.ticket()
    mona, dina = world.auth(MONA, "MANAGER"), world.auth(DINA, "DISPATCHER")
    omar = world.auth(OMAR, "WORKER")

    # triage (no push to citizens)
    r = await world.client.post(
        f"{TICKETS}/{ticket}/triage", json={"severity": "HIGH", "note": "deep"}, headers=dina
    )
    assert r.status_code == 200, r.text
    assert (r.json()["status"], r.json()["severity"]) == ("TRIAGED", "HIGH")

    # assign → reassign → reassign back
    first = await world.client.post(
        f"{TICKETS}/{ticket}/assignments", json={"crew_id": world.roads}, headers=mona
    )
    assert first.status_code == 201, first.text
    to_parks = await world.client.post(
        f"{TICKETS}/{ticket}/assignments", json={"crew_id": world.parks}, headers=mona
    )
    assert to_parks.status_code == 201, to_parks.text
    back = await world.client.post(
        f"{TICKETS}/{ticket}/assignments", json={"crew_id": world.roads}, headers=mona
    )
    assert back.status_code == 201, back.text
    assert back.json()["ticket_status"] == "ASSIGNED"
    wo = back.json()["id"]
    statuses = await world.sql(
        "SELECT crew_id, status::text AS s FROM civic.work_orders WHERE ticket_id = :t"
        " ORDER BY assigned_at",
        {"t": ticket},
    )
    assert [(r.crew_id, r.s) for r in statuses] == [
        (world.roads, "CANCELLED"),
        (world.parks, "CANCELLED"),
        (world.roads, "ACTIVE"),
    ]

    # Omar's list shows it with a distance
    mine = await world.client.get(
        f"{WORK_ORDERS}/mine", params={"lat": PIN[0], "lng": PIN[1]}, headers=omar
    )
    assert [(i["id"], i["distance_m"]) for i in mine.json()["items"]] == [(wo, 0.0)]

    for action, expected in (("START_TRAVEL", "EN_ROUTE"), ("START_WORK", "IN_PROGRESS")):
        r = await world.client.post(
            f"{WORK_ORDERS}/{wo}/status", json={"action": action}, headers=omar
        )
        assert r.status_code == 200, r.text
        assert r.json()["ticket_status"] == expected

    before_failures = await world.pushes()
    # 51 m: outside the geofence
    r = await world.client.post(
        f"{WORK_ORDERS}/{wo}/completion", json=completion(*await world.point(51)), headers=omar
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "OUTSIDE_GEOFENCE"
    assert r.json()["distance_m"] == pytest.approx(51.0, abs=0.05)
    # 11 minutes old: too old (checked before the distance)
    r = await world.client.post(
        f"{WORK_ORDERS}/{wo}/completion",
        json=completion(*await world.point(10), age=timedelta(minutes=11)),
        headers=omar,
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "PHOTO_TOO_OLD"
    assert await world.pushes() == before_failures  # rolled back: nothing queued

    # 49 m: inside → RESOLVED
    r = await world.client.post(
        f"{WORK_ORDERS}/{wo}/completion", json=completion(*await world.point(49)), headers=omar
    )
    assert r.status_code == 200, r.text
    assert (r.json()["status"], r.json()["ticket_status"]) == ("COMPLETED", "RESOLVED")

    history = await world.sql(
        "SELECT from_status::text AS frm, to_status::text AS dst, actor_id, actor_role"
        " FROM civic.ticket_status_history WHERE ticket_id = :t ORDER BY changed_at, id",
        {"t": ticket},
    )
    assert [(h.frm, h.dst, h.actor_role) for h in history] == [
        (None, "SUBMITTED", "CITIZEN"),
        ("SUBMITTED", "TRIAGED", "DISPATCHER"),
        ("TRIAGED", "ASSIGNED", "MANAGER"),  # the two reassignments wrote no history row
        ("ASSIGNED", "EN_ROUTE", "WORKER"),
        ("EN_ROUTE", "IN_PROGRESS", "WORKER"),
        ("IN_PROGRESS", "RESOLVED", "WORKER"),
    ]
    audit = await world.sql(
        "SELECT action, details FROM civic.audit_log WHERE target_id = :t ORDER BY id",
        {"t": str(ticket)},
    )
    assert [a.action for a in audit] == [
        "TICKET_TRIAGED",
        "TICKET_ASSIGNED",
        "TICKET_REASSIGNED",
        "TICKET_REASSIGNED",
    ]
    assert audit[2].details == {"from_crew_id": world.roads, "to_crew_id": world.parks}
    assert audit[3].details == {"from_crew_id": world.parks, "to_crew_id": world.roads}
    media = await world.sql(
        "SELECT media_type::text AS m, ST_Distance(capture_location, t.location) AS d"
        " FROM civic.ticket_media m JOIN civic.tickets t ON t.id = m.ticket_id"
        " WHERE m.ticket_id = :t",
        {"t": ticket},
    )
    assert [(m.m, round(m.d)) for m in media] == [("COMPLETION", 49)]

    w1, w5, w3 = first.json()["id"], to_parks.json()["id"], wo
    assert await world.pushes() == [
        ("WORK_ORDER_ASSIGNED", str(OMAR), f"WORK_ORDER_ASSIGNED:{w1}:{OMAR}"),
        ("WORK_ORDER_CANCELLED", str(OMAR), f"WORK_ORDER_CANCELLED:{w1}:{OMAR}"),
        ("WORK_ORDER_ASSIGNED", str(TAREK), f"WORK_ORDER_ASSIGNED:{w5}:{TAREK}"),
        ("WORK_ORDER_CANCELLED", str(TAREK), f"WORK_ORDER_CANCELLED:{w5}:{TAREK}"),
        ("WORK_ORDER_ASSIGNED", str(OMAR), f"WORK_ORDER_ASSIGNED:{w3}:{OMAR}"),
        ("TICKET_RESOLVED", str(SARA), f"TICKET_RESOLVED:{ticket}:RESOLVED:{SARA}"),
        ("TICKET_UPDATED", str(NOUR), f"TICKET_UPDATED:{ticket}:RESOLVED:{NOUR}"),
    ]


async def test_parallel_double_assignment_of_the_same_crew(world: World) -> None:
    ticket = await world.ticket()
    mona, dina = world.auth(MONA, "MANAGER"), world.auth(DINA, "DISPATCHER")
    url = f"{TICKETS}/{ticket}/assignments"
    responses = await asyncio.gather(
        world.client.post(url, json={"crew_id": world.roads}, headers=mona),
        world.client.post(url, json={"crew_id": world.roads}, headers=dina),
    )
    codes = sorted(r.status_code for r in responses)
    assert codes == [201, 409], [r.text for r in responses]
    loser = next(r for r in responses if r.status_code == 409)
    assert loser.json()["code"] == "ACTIVE_WORK_ORDER_EXISTS"
    rows = await world.sql(
        "SELECT count(*) AS n FROM civic.work_orders WHERE ticket_id = :t AND status = 'ACTIVE'",
        {"t": ticket},
    )
    assert rows[0].n == 1
    assigned = [p for p in await world.pushes() if p[0] == "WORK_ORDER_ASSIGNED"]
    assert len(assigned) == 1  # only the winner queued a push
