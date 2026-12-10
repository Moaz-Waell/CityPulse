"""P5-02 R8: the feedback loop across the Civic API → PostgreSQL (PostGIS) → Redis
``notify.outbound`` → worker timer functions (testcontainers; the real app in-process, RS256
tokens from a throw-away key).

RESOLVED tickets come from the P5-01 endpoints (triage → assign → travel → work → completion);
only the SUBMITTED ticket itself is inserted, as in P5-01's R12. Flow:

* ticket A: upvoter confirms → 403; reporter confirms 5/4 → CLOSED_VERIFIED + rating;
* ticket B: dispute → DISPUTED_ESCALATED + OPEN dispute → second dispute → 409 → GET /disputes
  with before / after / dispute URLs → ACCEPT → REOPENED (``resolved_at`` null) → assign →
  reassign → resolve again → confirm rates the **new** work order;
* ticket C: dispute → REJECT → CLOSED_BY_MANAGER → decide again → 409;
* auto-close: D (RESOLVED 73 h) closed by one timer run as SYSTEM, F (fresh) kept; E confirmed
  between the selection and the lock is skipped;
* both views refresh and ``mv_response_times`` holds A's work order;
* ``notify.outbound`` holds the expected pushes, none for a new dispute, and every one renders.
"""

from __future__ import annotations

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
from civic.adapters.feedback_repository import SqlAutoCloseQueries, SqlViewRefresher
from civic.adapters.notify_publisher import RedisCivicNotifier
from civic.adapters.workflow_repository import SqlUnitOfWork
from civic.config import Settings
from civic.domain.media import new_media_key
from civic.main import API_PREFIX, build_services, create_app, create_redis, install_services
from pg_harness import Postgres
from worker.civic.auto_close import AutoCloser
from worker.civic.views import refresh_views_once
from worker.identity.notify.templates import render_push

TICKETS = f"{API_PREFIX}/tickets"
WORK_ORDERS = f"{API_PREFIX}/work-orders"
DISPUTES = f"{API_PREFIX}/disputes"
PIN = (30.0444, 31.2357)  # lat, lng
MONA = UUID("7c1a0000-0000-4000-8000-000000000001")  # MANAGER
DINA = UUID("7c1a0000-0000-4000-8000-000000000002")  # DISPATCHER
OMAR = UUID("7c1a0000-0000-4000-8000-000000000004")  # WORKER, the test's roads crew
TAREK = UUID("7c1a0000-0000-4000-8000-000000000008")  # WORKER, the test's parks crew
SARA = UUID("7c1a0000-0000-4000-8000-000000000009")  # CITIZEN, reporter
NOUR = UUID("7c1a0000-0000-4000-8000-000000000011")  # CITIZEN, upvoter
SEVENTY_TWO_H = 259_200


@dataclass
class World:
    client: httpx.AsyncClient
    admin: AsyncEngine
    civic: AsyncEngine
    redis: Redis
    key: RSAPrivateKey
    roads: int
    parks: int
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
        """A SUBMITTED ticket at PIN reported by Sara (+ INITIAL photo), upvoted by Nour."""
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
        await self.sql(
            "INSERT INTO civic.ticket_media (ticket_id, media_type, storage_key, uploaded_by)"
            " VALUES (:t, 'INITIAL', :k, :sara)",
            {"t": ticket_id, "k": new_media_key(SARA, uuid4()), "sara": SARA},
        )
        return ticket_id

    async def post(self, url: str, body: dict[str, Any], who: UUID, role: str) -> httpx.Response:
        return await self.client.post(url, json=body, headers=self.auth(who, role))

    async def assign(self, ticket: UUID, crew_id: int) -> str:
        r = await self.post(
            f"{TICKETS}/{ticket}/assignments", {"crew_id": crew_id}, MONA, "MANAGER"
        )
        assert r.status_code == 201, r.text
        return str(r.json()["id"])

    async def work_and_complete(self, wo: str, worker: UUID = OMAR) -> None:
        for action in ("START_TRAVEL", "START_WORK"):
            r = await self.post(f"{WORK_ORDERS}/{wo}/status", {"action": action}, worker, "WORKER")
            assert r.status_code == 200, r.text
        shot = (datetime.now(UTC) - timedelta(seconds=10)).isoformat().replace("+00:00", "Z")
        body = {
            "media_key": new_media_key(worker, uuid4()),
            "capture_location": {"lat": PIN[0], "lng": PIN[1], "accuracy_m": 6.0},
            "captured_at": shot,
        }
        r = await self.post(f"{WORK_ORDERS}/{wo}/completion", body, worker, "WORKER")
        assert r.status_code == 200, r.text
        assert r.json()["ticket_status"] == "RESOLVED"

    async def resolved(self) -> tuple[UUID, str]:
        """A ticket taken to RESOLVED through the P5-01 endpoints by the roads crew."""
        ticket = await self.ticket()
        r = await self.post(f"{TICKETS}/{ticket}/triage", {"severity": "HIGH"}, DINA, "DISPATCHER")
        assert r.status_code == 200, r.text
        wo = await self.assign(ticket, self.roads)
        await self.work_and_complete(wo)
        return ticket, wo

    async def confirm(self, ticket: UUID, who: UUID = SARA) -> httpx.Response:
        body = {"speed_rating": 5, "quality_rating": 4, "comment": "Thanks"}
        return await self.post(f"{TICKETS}/{ticket}/confirmation", body, who, "CITIZEN")

    async def dispute(self, ticket: UUID) -> httpx.Response:
        body = {"reason": "Still leaking", "media_key": new_media_key(SARA, uuid4())}
        return await self.post(f"{TICKETS}/{ticket}/disputes", body, SARA, "CITIZEN")

    async def decide(self, dispute_id: str, decision: str) -> httpx.Response:
        body = {"decision": decision, "reason": "Checked on site"}
        return await self.post(f"{DISPUTES}/{dispute_id}/decision", body, MONA, "MANAGER")

    async def status(self, ticket: UUID) -> tuple[str, Any, Any]:
        rows = await self.sql(
            "SELECT status::text AS s, resolved_at, closed_at FROM civic.tickets WHERE id = :t",
            {"t": ticket},
        )
        return rows[0].s, rows[0].resolved_at, rows[0].closed_at

    async def outbound(self) -> list[dict[str, Any]]:
        out = []
        for _, fields in await self.redis.xrange(NOTIFY_OUTBOUND, "-", "+"):
            assert fields["type"] == "notify.push"
            assert "+20" not in fields["data"]  # never a phone number in a push
            out.append(json.loads(fields["data"]))
        return out


SETUP = [
    "INSERT INTO civic.departments (code, name) VALUES ('ROADS_P502', 'Roads P5-02')",
    "INSERT INTO civic.categories (department_id, code, name, sla_hours, sort_order)"
    " SELECT id, 'POTHOLE_P502', 'Pothole P5-02', 48, 91 FROM civic.departments"
    " WHERE code = 'ROADS_P502'",
    # far from every civic test point (Luxor), so it never resolves another test's zone
    "INSERT INTO civic.zones (name, boundary) VALUES ('Luxor P5-02',"
    " ST_Buffer(ST_SetSRID(ST_MakePoint(32.6396, 25.6872), 4326)::geography, 500))",
    "INSERT INTO civic.crews (zone_id, department_id, name)"
    " SELECT z.id, d.id, n FROM civic.zones z, civic.departments d,"
    " unnest(ARRAY['Roads P5-02', 'Parks P5-02']) AS n"
    " WHERE z.name = 'Luxor P5-02' AND d.code = 'ROADS_P502'",
]
TEARDOWN = [
    "TRUNCATE civic.tickets CASCADE",
    "DELETE FROM civic.crew_members WHERE crew_id IN"
    " (SELECT id FROM civic.crews WHERE name LIKE '% P5-02')",
    "DELETE FROM civic.crews WHERE name LIKE '% P5-02'",
    "DELETE FROM civic.zones WHERE name = 'Luxor P5-02'",
    "DELETE FROM civic.categories WHERE code = 'POTHOLE_P502'",
    "DELETE FROM civic.departments WHERE code = 'ROADS_P502'",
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
            text("SELECT name, id FROM civic.crews WHERE name LIKE '% P5-02'")
        )
        crews: dict[str, int] = {str(r.name): int(r.id) for r in rows}
        category = (
            await conn.execute(text("SELECT id FROM civic.categories WHERE code = 'POTHOLE_P502'"))
        ).scalar_one()
        await conn.execute(
            text(
                "INSERT INTO civic.crew_members (crew_id, user_id, display_name)"
                " VALUES (:roads, :omar, 'Omar'), (:parks, :tarek, 'Tarek')"
            ),
            {
                "roads": crews["Roads P5-02"],
                "parks": crews["Parks P5-02"],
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
                client,
                admin,
                engines["civic_svc"],
                redis,
                key,
                crews["Roads P5-02"],
                crews["Parks P5-02"],
                category,
            )
        finally:
            await client_redis.aclose()
            await _run(admin, TEARDOWN)


def closer(world: World) -> AutoCloser:
    """The ``civic.auto_close`` timer function as the worker builds it (civic_svc pool)."""
    return AutoCloser(
        SqlAutoCloseQueries(world.civic),
        SqlUnitOfWork(world.civic),
        RedisCivicNotifier(world.redis),
        after_s=SEVENTY_TWO_H,
    )


async def test_feedback_loop_end_to_end(world: World) -> None:
    # ---------------------------------------------------------------- A: confirm
    a, a_wo = await world.resolved()
    r = await world.confirm(a, who=NOUR)
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "NOT_TICKET_REPORTER"
    r = await world.confirm(a)
    assert r.status_code == 201, r.text
    assert (r.json()["status"], r.json()["source"]) == ("CLOSED_VERIFIED", "REPORTER")
    ratings = await world.sql(
        "SELECT work_order_id, rated_by, speed_rating, quality_rating FROM civic.ratings"
    )
    assert [
        (str(x.work_order_id), x.rated_by, x.speed_rating, x.quality_rating) for x in ratings
    ] == [(a_wo, SARA, 5, 4)]

    # ---------------------------------------------------------------- B: dispute → accept → redo
    b, b_wo = await world.resolved()
    before_dispute = len(await world.outbound())
    r = await world.dispute(b)
    assert r.status_code == 201, r.text
    b_dispute = r.json()
    assert (b_dispute["status"], b_dispute["work_order_id"]) == ("OPEN", b_wo)
    assert len(await world.outbound()) == before_dispute  # no push for a new dispute
    assert (await world.status(b))[0] == "DISPUTED_ESCALATED"
    r = await world.dispute(b)
    assert r.status_code == 409, r.text
    assert r.json()["code"] == "DISPUTE_EXISTS"

    listed = await world.client.get(DISPUTES, headers=world.auth(MONA, "MANAGER"))
    assert listed.status_code == 200, listed.text
    [item] = listed.json()["items"]
    assert (item["id"], item["ticket_id"], item["crew_id"]) == (
        b_dispute["id"],
        str(b),
        world.roads,
    )
    photos = item["photos"]
    urls = [p["url"] for p in [*photos["before"], *photos["after"], photos["dispute"]]]
    assert [len(photos["before"]), len(photos["after"])] == [1, 1]
    assert all("X-Amz-Signature" in u and "/media/civic-media/uploads/" in u for u in urls)
    assert "reporter_id" not in listed.text
    assert "raised_by" not in listed.text

    r = await world.decide(b_dispute["id"], "ACCEPT")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "ACCEPTED"
    status, resolved_at, _ = await world.status(b)
    assert (status, resolved_at) == ("REOPENED", None)
    # the crew returns: assign (parks) → reassign (roads) → resolve again
    first = await world.assign(b, world.parks)
    redo = await world.assign(b, world.roads)
    assert redo != first
    await world.work_and_complete(redo)
    r = await world.confirm(b)
    assert r.status_code == 201, r.text
    rated = await world.sql(
        "SELECT r.work_order_id FROM civic.ratings r JOIN civic.work_orders w"
        " ON w.id = r.work_order_id WHERE w.ticket_id = :t",
        {"t": b},
    )
    assert [str(x.work_order_id) for x in rated] == [redo]  # the new resolving work order

    # ---------------------------------------------------------------- C: dispute → reject
    c, _ = await world.resolved()
    r = await world.dispute(c)
    c_dispute = r.json()["id"]
    r = await world.decide(c_dispute, "REJECT")
    assert r.status_code == 200, r.text
    status, _, closed_at = await world.status(c)
    assert status == "CLOSED_BY_MANAGER"
    assert closed_at is not None
    r = await world.decide(c_dispute, "ACCEPT")
    assert r.status_code == 409, r.text
    assert r.json()["code"] == "DISPUTE_ALREADY_DECIDED"

    # ---------------------------------------------------------------- auto-close
    d, _ = await world.resolved()
    f, _ = await world.resolved()  # fresh: stays RESOLVED
    await world.sql(
        "UPDATE civic.tickets SET resolved_at = now() - interval '73 hours' WHERE id = :t",
        {"t": d},
    )
    assert await closer(world).run_once() == 1
    status, _, closed_at = await world.status(d)
    assert status == "CLOSED_AUTO"
    assert closed_at is not None
    assert (await world.status(f))[0] == "RESOLVED"
    history = await world.sql(
        "SELECT actor_id, actor_role FROM civic.ticket_status_history"
        " WHERE ticket_id = :t AND to_status = 'CLOSED_AUTO'",
        {"t": d},
    )
    assert [(h.actor_id, h.actor_role) for h in history] == [(None, "SYSTEM")]

    e, _ = await world.resolved()
    await world.sql(
        "UPDATE civic.tickets SET resolved_at = now() - interval '73 hours' WHERE id = :t",
        {"t": e},
    )
    timer = closer(world)
    selected = await timer.due_ids()
    assert selected == [e]
    assert (await world.confirm(e)).status_code == 201  # confirmed between select and lock
    assert [await timer.close_one(i) for i in selected] == [False]
    assert (await world.status(e))[0] == "CLOSED_VERIFIED"

    # ---------------------------------------------------------------- views
    assert await refresh_views_once(SqlViewRefresher(world.civic)) == {
        "mv_defect_heatmap": True,
        "mv_response_times": True,
    }
    response = await world.sql("SELECT work_order_id FROM civic.mv_response_times")
    assert a_wo in {str(x.work_order_id) for x in response}

    # ---------------------------------------------------------------- notify.outbound
    sent = await world.outbound()
    seen = {
        (p["template"], p["user_id"], p["params"].get("status") or p["params"].get("decision"))
        for p in sent
    }
    for expected in [
        ("WORK_ORDER_ASSIGNED", str(OMAR), None),
        ("WORK_ORDER_ASSIGNED", str(TAREK), None),
        ("WORK_ORDER_CANCELLED", str(TAREK), None),
        ("TICKET_RESOLVED", str(SARA), None),
        ("TICKET_UPDATED", str(NOUR), "RESOLVED"),
        ("TICKET_UPDATED", str(NOUR), "CLOSED_VERIFIED"),
        ("DISPUTE_DECIDED", str(SARA), "ACCEPTED"),
        ("TICKET_UPDATED", str(NOUR), "REOPENED"),
        ("DISPUTE_DECIDED", str(SARA), "REJECTED"),
        ("TICKET_UPDATED", str(NOUR), "CLOSED_BY_MANAGER"),
        ("TICKET_UPDATED", str(SARA), "CLOSED_AUTO"),
        ("TICKET_UPDATED", str(NOUR), "CLOSED_AUTO"),
    ]:
        assert expected in seen, expected
    # no push ever names DISPUTED_ESCALATED or goes to a manager
    assert all(p["params"].get("status") != "DISPUTED_ESCALATED" for p in sent)
    assert all(p["user_id"] != str(MONA) for p in sent)
    # the worker can render every one of them (no dead letter for a missing text)
    for push in sent:
        for lang in ("en", "ar"):
            rendered = render_push(push["template"], {**push["params"], "lang": lang})
            assert rendered.title
            assert rendered.body
