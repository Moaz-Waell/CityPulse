"""P5-01 R6-R10 through the HTTP API (real PostGIS + Redis, signed tokens).

Role guards (401/403), the §20.3 problem shapes (``current_status``, ``distance_m``), the
response shapes of ``WorkOrderOut`` / ``WorkOrderItem`` and the pushes queued on
``notify.outbound`` after commit. Capture points are built with ``ST_Project`` (geodesic).
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest

from civic.domain.media import new_media_key
from civic.main import API_PREFIX

TICKETS = f"{API_PREFIX}/tickets"
WORK_ORDERS = f"{API_PREFIX}/work-orders"
OMAR = UUID("7c1a0000-0000-4000-8000-000000000004")  # seeded, crew 1
TAREK = UUID("7c1a0000-0000-4000-8000-000000000008")  # seeded, crew 5
ORIGIN = (30.0444, 31.2357)
WORK_ORDER_KEYS = {
    "id",
    "ticket_id",
    "crew_id",
    "status",
    "ticket_status",
    "assigned_at",
    "completed_at",
}


def assert_problem(resp: Any, status: int, code: str) -> dict[str, Any]:
    assert resp.status_code == status, resp.text
    assert resp.headers["content-type"] == "application/problem+json"
    body: dict[str, Any] = resp.json()
    assert body["code"] == code
    return body


def iso(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat().replace("+00:00", "Z")


async def projected(world: Any, metres: float, azimuth: float = 90.0) -> tuple[float, float]:
    rows = await world.sql(
        """
        SELECT ST_Y(p::geometry) AS lat, ST_X(p::geometry) AS lng FROM (
          SELECT ST_Project(ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography,
                            CAST(:m AS float8), radians(CAST(:az AS float8))) AS p) q
        """,
        {"lat": ORIGIN[0], "lng": ORIGIN[1], "m": metres, "az": azimuth},
    )
    return float(rows[0].lat), float(rows[0].lng)


async def pushes(world: Any) -> list[dict[str, Any]]:
    entries = await world.redis.xrange("notify.outbound", "-", "+")
    return [json.loads(fields["data"]) for _, fields in entries]


async def assign(world: Any, ticket: UUID, crew_id: int, role: str = "MANAGER") -> Any:
    return await world.client.post(
        f"{TICKETS}/{ticket}/assignments", json={"crew_id": crew_id}, headers=world.auth(role)
    )


async def in_progress(world: Any, reporter: UUID | None = None) -> tuple[UUID, str]:
    """A ticket at ORIGIN, assigned to crew 1 and moved to IN_PROGRESS through the API."""
    ticket = await world.ticket(reporter or uuid4())
    resp = await assign(world, ticket, 1)
    assert resp.status_code == 201, resp.text
    wo = resp.json()["id"]
    for action in ("START_TRAVEL", "START_WORK"):
        r = await world.client.post(
            f"{WORK_ORDERS}/{wo}/status", json={"action": action}, headers=omar(world)
        )
        assert r.status_code == 200, r.text
    return ticket, wo


def omar(world: Any) -> dict[str, str]:
    headers: dict[str, str] = world.auth("WORKER", sub=OMAR)
    return headers


def completion(
    lat: float, lng: float, *, owner: UUID = OMAR, age: timedelta = timedelta(seconds=20)
) -> dict[str, Any]:
    return {
        "media_key": new_media_key(owner, uuid4()),
        "capture_location": {"lat": lat, "lng": lng, "accuracy_m": 6.5},
        "captured_at": iso(datetime.now(UTC) - age),
    }


# ---------------------------------------------------------------- guards
ROUTES = [
    ("post", f"{TICKETS}/{uuid4()}/triage", {"severity": "LOW"}),
    ("post", f"{TICKETS}/{uuid4()}/reject", {"reason": "x"}),
    ("post", f"{TICKETS}/{uuid4()}/assignments", {"crew_id": 1}),
    ("get", f"{WORK_ORDERS}/mine", None),
    ("post", f"{WORK_ORDERS}/{uuid4()}/status", {"action": "START_TRAVEL"}),
    ("post", f"{WORK_ORDERS}/{uuid4()}/completion", completion(*ORIGIN)),
]


@pytest.mark.parametrize(("method", "url", "body"), ROUTES)
async def test_every_route_needs_a_token(world: Any, method: str, url: str, body: Any) -> None:
    resp = await world.client.request(method, url, json=body)
    assert_problem(resp, 401, "AUTH_REQUIRED")


@pytest.mark.parametrize(
    ("method", "url", "body", "roles"),
    [
        (*ROUTES[0], ("CITIZEN", "WORKER")),
        (*ROUTES[1], ("CITIZEN", "WORKER")),
        (*ROUTES[2], ("CITIZEN", "WORKER")),
        (*ROUTES[3], ("CITIZEN", "DISPATCHER", "MANAGER")),
        (*ROUTES[4], ("CITIZEN", "DISPATCHER", "MANAGER")),
        (*ROUTES[5], ("CITIZEN", "DISPATCHER", "MANAGER")),
    ],
)
async def test_wrong_role_is_403(
    world: Any, method: str, url: str, body: Any, roles: tuple[str, ...]
) -> None:
    for role in roles:
        resp = await world.client.request(method, url, json=body, headers=world.auth(role))
        assert_problem(resp, 403, "AUTH_ROLE_FORBIDDEN")


# ---------------------------------------------------------------- triage / reject
async def test_triage_returns_staff_detail(world: Any) -> None:
    ticket = await world.ticket(uuid4())
    resp = await world.client.post(
        f"{TICKETS}/{ticket}/triage",
        json={"severity": "HIGH", "note": "  deep pothole  "},
        headers=world.auth("DISPATCHER"),
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert (body["status"], body["severity"], body["source"]) == ("TRIAGED", "HIGH", None)
    assert body["history"][-1]["reason"] == "deep pothole"
    assert body["history"][-1]["actor_role"] == "DISPATCHER"
    assert body["work_order"] is None
    assert await pushes(world) == []


async def test_triage_blank_note_becomes_null_and_long_note_is_422(world: Any) -> None:
    ticket = await world.ticket(uuid4())
    staff = world.auth("MANAGER")
    long = await world.client.post(
        f"{TICKETS}/{ticket}/triage", json={"severity": "LOW", "note": "x" * 501}, headers=staff
    )
    body = assert_problem(long, 422, "VALIDATION_FAILED")
    assert body["errors"][0]["field"] == "note"
    ok = await world.client.post(
        f"{TICKETS}/{ticket}/triage", json={"severity": "LOW", "note": "   "}, headers=staff
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["history"][-1]["reason"] is None


async def test_triage_errors(world: Any) -> None:
    staff = world.auth("MANAGER")
    unknown = await world.client.post(
        f"{TICKETS}/{uuid4()}/triage", json={"severity": "LOW"}, headers=staff
    )
    assert_problem(unknown, 404, "TICKET_NOT_FOUND")
    ticket = await world.ticket(uuid4(), status="RESOLVED")
    conflict = await world.client.post(
        f"{TICKETS}/{ticket}/triage", json={"severity": "LOW"}, headers=staff
    )
    body = assert_problem(conflict, 409, "TICKET_INVALID_TRANSITION")
    assert body["current_status"] == "RESOLVED"
    assert body["type"] == "https://citypulse.local/problems/ticket-invalid-transition"
    bad = await world.client.post(
        f"{TICKETS}/{ticket}/triage", json={"severity": "URGENT"}, headers=staff
    )
    assert_problem(bad, 422, "VALIDATION_FAILED")


async def test_reject_pushes_to_subscribers(world: Any) -> None:
    reporter, upvoter = uuid4(), uuid4()
    ticket = await world.ticket(reporter)
    await world.subscribe(ticket, upvoter)
    staff = world.auth("MANAGER")
    blank = await world.client.post(
        f"{TICKETS}/{ticket}/reject", json={"reason": "  "}, headers=staff
    )
    assert assert_problem(blank, 422, "VALIDATION_FAILED")["errors"][0]["field"] == "reason"
    resp = await world.client.post(
        f"{TICKETS}/{ticket}/reject", json={"reason": " duplicate "}, headers=staff
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "REJECTED"
    assert resp.json()["closed_at"] is not None
    sent = await pushes(world)
    assert [(p["template"], p["user_id"]) for p in sent] == [
        ("TICKET_REJECTED", str(reporter)),
        ("TICKET_REJECTED", str(upvoter)),
    ]


# ---------------------------------------------------------------- assign
async def test_assign_and_reassign(world: Any) -> None:
    ticket = await world.ticket(uuid4())
    first = await assign(world, ticket, 1, "DISPATCHER")
    assert first.status_code == 201, first.text
    body = first.json()
    assert set(body) == WORK_ORDER_KEYS
    assert (body["crew_id"], body["status"], body["ticket_status"], body["completed_at"]) == (
        1,
        "ACTIVE",
        "ASSIGNED",
        None,
    )
    same = await assign(world, ticket, 1)
    assert_problem(same, 409, "ACTIVE_WORK_ORDER_EXISTS")
    second = await assign(world, ticket, 5)
    assert second.status_code == 201, second.text
    assert (second.json()["crew_id"], second.json()["ticket_status"]) == (5, "ASSIGNED")
    sent = await pushes(world)
    assert [(p["template"], p["user_id"]) for p in sent] == [
        ("WORK_ORDER_ASSIGNED", str(OMAR)),
        ("WORK_ORDER_CANCELLED", str(OMAR)),
        ("WORK_ORDER_ASSIGNED", str(TAREK)),
    ]
    assert sent[0]["deep_link"] == f"citypulse://work-orders/{body['id']}"
    assert sent[0]["dedupe_key"] == f"WORK_ORDER_ASSIGNED:{body['id']}:{OMAR}"
    detail = await world.client.get(f"{TICKETS}/{ticket}", headers=world.auth("MANAGER"))
    assert detail.json()["work_order"]["id"] == second.json()["id"]
    history = [(h["from_status"], h["to_status"]) for h in detail.json()["history"]]
    assert history == [(None, "SUBMITTED"), ("SUBMITTED", "ASSIGNED")]  # reassign: no row


async def test_assign_errors_in_order(world: Any) -> None:
    await world.sql("UPDATE civic.crews SET is_active = false WHERE id = 4")
    try:
        for crew_id in (4, 999):
            resp = await assign(world, uuid4(), crew_id)  # unknown ticket, but crew first
            body = assert_problem(resp, 422, "CREW_INACTIVE")
            assert body["errors"][0]["field"] == "crew_id"
    finally:
        await world.sql("UPDATE civic.crews SET is_active = true WHERE id = 4")
    assert_problem(await assign(world, uuid4(), 1), 404, "TICKET_NOT_FOUND")
    closed = await world.ticket(uuid4(), status="CLOSED_AUTO")
    body = assert_problem(await assign(world, closed, 1), 409, "TICKET_INVALID_TRANSITION")
    assert body["current_status"] == "CLOSED_AUTO"
    busy = await world.ticket(uuid4(), status="EN_ROUTE")
    await world.work_order(busy, crew_id=1)
    assert_problem(await assign(world, busy, 5), 409, "ACTIVE_WORK_ORDER_EXISTS")


# ---------------------------------------------------------------- crew: mine + status
async def test_mine_with_and_without_position(world: Any) -> None:
    near = await world.ticket(uuid4(), distance_m=100, azimuth=90, landmark="by the kiosk")
    far = await world.ticket(uuid4(), distance_m=800, azimuth=90)
    for ticket in (far, near):
        assert (await assign(world, ticket, 1)).status_code == 201
    other = await world.ticket(uuid4())
    assert (await assign(world, other, 5)).status_code == 201

    resp = await world.client.get(
        f"{WORK_ORDERS}/mine", params={"lat": ORIGIN[0], "lng": ORIGIN[1]}, headers=omar(world)
    )
    assert resp.status_code == 200, resp.text
    items = resp.json()["items"]
    assert [i["ticket_id"] for i in items] == [str(near), str(far)]
    assert set(items[0]) == WORK_ORDER_KEYS | {
        "category_id",
        "severity",
        "location",
        "landmark_text",
        "distance_m",
    }
    assert items[0]["distance_m"] == pytest.approx(100.0, abs=0.1)
    assert items[0]["distance_m"] == round(items[0]["distance_m"], 1)
    assert items[0]["landmark_text"] == "by the kiosk"
    assert items[0]["ticket_status"] == "ASSIGNED"

    plain = await world.client.get(f"{WORK_ORDERS}/mine", headers=omar(world))
    assert [i["ticket_id"] for i in plain.json()["items"]] == [str(far), str(near)]
    assert {i["distance_m"] for i in plain.json()["items"]} == {None}


@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"lat": 30.0}, "lng"),
        ({"lng": 31.0}, "lat"),
        ({"lat": 91, "lng": 0}, "lat"),
        ({"lat": 0, "lng": 181}, "lng"),
    ],
)
async def test_mine_validation(world: Any, params: dict[str, Any], field: str) -> None:
    resp = await world.client.get(f"{WORK_ORDERS}/mine", params=params, headers=omar(world))
    body = assert_problem(resp, 422, "VALIDATION_FAILED")
    assert body["errors"][0]["field"] == field


async def test_mine_accepts_any_wgs84_position(world: Any) -> None:
    resp = await world.client.get(
        f"{WORK_ORDERS}/mine", params={"lat": -33.9, "lng": 151.2}, headers=omar(world)
    )
    assert resp.status_code == 200, resp.text  # no Egypt box here


async def test_status_errors(world: Any) -> None:
    unknown = await world.client.post(
        f"{WORK_ORDERS}/{uuid4()}/status", json={"action": "START_TRAVEL"}, headers=omar(world)
    )
    assert_problem(unknown, 403, "NOT_ASSIGNED_CREW")
    ticket = await world.ticket(uuid4())
    wo = (await assign(world, ticket, 5)).json()["id"]
    other = await world.client.post(
        f"{WORK_ORDERS}/{wo}/status", json={"action": "START_TRAVEL"}, headers=omar(world)
    )
    assert_problem(other, 403, "NOT_ASSIGNED_CREW")
    tarek = world.auth("WORKER", sub=TAREK)
    early = await world.client.post(
        f"{WORK_ORDERS}/{wo}/status", json={"action": "START_WORK"}, headers=tarek
    )
    assert assert_problem(early, 409, "TICKET_INVALID_TRANSITION")["current_status"] == "ASSIGNED"
    bad = await world.client.post(
        f"{WORK_ORDERS}/{wo}/status", json={"action": "COMPLETE"}, headers=tarek
    )
    assert_problem(bad, 422, "VALIDATION_FAILED")
    ok = await world.client.post(
        f"{WORK_ORDERS}/{wo}/status", json={"action": "START_TRAVEL"}, headers=tarek
    )
    assert ok.status_code == 200, ok.text
    assert (ok.json()["status"], ok.json()["ticket_status"]) == ("ACTIVE", "EN_ROUTE")


# ---------------------------------------------------------------- completion
async def test_completion_at_49_m_resolves(world: Any) -> None:
    reporter, upvoter = uuid4(), uuid4()
    ticket, wo = await in_progress(world, reporter)
    await world.subscribe(ticket, upvoter)
    body = completion(*await projected(world, 49))
    resp = await world.client.post(f"{WORK_ORDERS}/{wo}/completion", json=body, headers=omar(world))
    assert resp.status_code == 200, resp.text
    out = resp.json()
    assert set(out) == WORK_ORDER_KEYS
    assert (out["status"], out["ticket_status"]) == ("COMPLETED", "RESOLVED")
    assert out["completed_at"] is not None
    sent = [p for p in await pushes(world) if p["template"].startswith("TICKET_")]
    assert [(p["template"], p["user_id"]) for p in sent] == [
        ("TICKET_RESOLVED", str(reporter)),
        ("TICKET_UPDATED", str(upvoter)),
    ]
    detail = (await world.client.get(f"{TICKETS}/{ticket}", headers=world.auth("MANAGER"))).json()
    assert detail["status"] == "RESOLVED"
    assert detail["resolved_at"] is not None
    assert detail["work_order"]["status"] == "COMPLETED"
    assert [p["media_type"] for p in detail["photos"]] == ["COMPLETION"]


async def test_completion_at_51_m_is_outside_geofence(world: Any) -> None:
    _, wo = await in_progress(world)
    resp = await world.client.post(
        f"{WORK_ORDERS}/{wo}/completion",
        json=completion(*await projected(world, 51)),
        headers=omar(world),
    )
    body = assert_problem(resp, 422, "OUTSIDE_GEOFENCE")
    assert body["distance_m"] == pytest.approx(51.0, abs=0.05)
    assert body["title"] == "Photo taken outside the work site"
    assert body["detail"] == (
        f"The completion photo was taken {body['distance_m']:.1f} m from the ticket location "
        "(limit 50 m)."
    )
    assert body["errors"][0]["field"] == "capture_location"
    assert body["retryable"] is False


async def test_completion_error_order(world: Any) -> None:
    _, wo = await in_progress(world)
    url = f"{WORK_ORDERS}/{wo}/completion"
    far = await projected(world, 500)

    async def post(body: dict[str, Any], headers: dict[str, str] | None = None) -> Any:
        return await world.client.post(url, json=body, headers=headers or omar(world))

    old_far = completion(*far, age=timedelta(minutes=11))
    stranger = world.auth("WORKER")
    assert_problem(await post(old_far, stranger), 403, "NOT_ASSIGNED_CREW")
    malformed = {**old_far, "media_key": "uploads/not-a-key.jpg"}
    body = assert_problem(await post(malformed), 422, "VALIDATION_FAILED")
    assert body["errors"][0]["field"] == "media_key"
    assert_problem(
        await post(completion(*far, owner=uuid4(), age=timedelta(minutes=11))),
        403,
        "MEDIA_KEY_NOT_OWNED",
    )
    future = completion(*far, age=timedelta(seconds=-120))
    body = assert_problem(await post(future), 422, "VALIDATION_FAILED")
    assert body["errors"][0]["field"] == "captured_at"
    body = assert_problem(await post(old_far), 422, "PHOTO_TOO_OLD")
    assert body["errors"][0]["field"] == "captured_at"
    assert_problem(await post(completion(*far)), 422, "OUTSIDE_GEOFENCE")
    naive = {**completion(*ORIGIN), "captured_at": "2026-12-09T10:00:00"}
    assert_problem(await post(naive), 422, "VALIDATION_FAILED")
    bad_accuracy = completion(*ORIGIN)
    bad_accuracy["capture_location"]["accuracy_m"] = 10_001
    assert_problem(await post(bad_accuracy), 422, "VALIDATION_FAILED")

    ok = completion(*ORIGIN)
    assert (await post(ok)).status_code == 200
    again = await post(ok)  # ticket now RESOLVED: state answers before the key
    assert assert_problem(again, 409, "TICKET_INVALID_TRANSITION")["current_status"] == "RESOLVED"


async def test_completion_duplicate_key_is_422(world: Any) -> None:
    _, first_wo = await in_progress(world)
    used = completion(*ORIGIN)
    assert (
        await world.client.post(
            f"{WORK_ORDERS}/{first_wo}/completion", json=used, headers=omar(world)
        )
    ).status_code == 200
    _, second_wo = await in_progress(world)
    resp = await world.client.post(
        f"{WORK_ORDERS}/{second_wo}/completion", json=used, headers=omar(world)
    )
    body = assert_problem(resp, 422, "VALIDATION_FAILED")
    assert body["errors"][0]["field"] == "media_key"


# ---------------------------------------------------------------- OpenAPI
def test_openapi_documents_the_workflow_routes(world: Any) -> None:
    spec = world.app.openapi()
    routes = {
        ("post", "/api/civic/tickets/{ticket_id}/triage"): {"401", "403", "404", "409", "422"},
        ("post", "/api/civic/tickets/{ticket_id}/reject"): {"401", "403", "404", "409", "422"},
        ("post", "/api/civic/tickets/{ticket_id}/assignments"): {"401", "403", "404", "409", "422"},
        ("get", "/api/civic/work-orders/mine"): {"401", "403", "422"},
        ("post", "/api/civic/work-orders/{work_order_id}/status"): {"401", "403", "409", "422"},
        ("post", "/api/civic/work-orders/{work_order_id}/completion"): {"401", "403", "409", "422"},
    }
    for (method, path), problems in routes.items():
        op = spec["paths"][path][method]
        assert op["tags"] == ["Workflow"], path
        assert op["summary"], path
        assert problems <= set(op["responses"]), path
    assert "201" in spec["paths"]["/api/civic/tickets/{ticket_id}/assignments"]["post"]["responses"]
    schemas = spec["components"]["schemas"]
    assert set(schemas["WorkOrderOut"]["properties"]) == WORK_ORDER_KEYS
    assert "distance_m" in schemas["WorkOrderItem"]["properties"]
