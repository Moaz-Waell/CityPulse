"""P5-02 R1-R4: the Feedback routes on the real app (PostGIS + Redis), problem shapes, guards.

RESOLVED tickets are reached through the P5-01 endpoints (assign → travel → work → completion).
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
DISPUTES = f"{API_PREFIX}/disputes"
OMAR = UUID("7c1a0000-0000-4000-8000-000000000004")  # seeded, crew 1
ORIGIN = (30.0444, 31.2357)
DISPUTE_KEYS = {
    "id",
    "ticket_id",
    "work_order_id",
    "status",
    "reason",
    "created_at",
    "decided_at",
    "decision_reason",
}
ITEM_KEYS = DISPUTE_KEYS | {"crew_id", "ticket", "photos"}
PHOTO_KEYS = {"id", "media_type", "url", "expires_at", "captured_at", "created_at"}


def assert_problem(resp: Any, status: int, code: str) -> dict[str, Any]:
    assert resp.status_code == status, resp.text
    assert resp.headers["content-type"] == "application/problem+json"
    body: dict[str, Any] = resp.json()
    assert body["code"] == code
    assert body["type"] == f"https://citypulse.local/problems/{code.lower().replace('_', '-')}"
    return body


def field_of(body: dict[str, Any]) -> str:
    return str(body["errors"][0]["field"])


async def pushes(world: Any) -> list[dict[str, Any]]:
    entries = await world.redis.xrange("notify.outbound", "-", "+")
    return [json.loads(fields["data"]) for _, fields in entries]


def omar(world: Any) -> dict[str, str]:
    headers: dict[str, str] = world.auth("WORKER", sub=OMAR)
    return headers


def citizen(world: Any, sub: UUID) -> dict[str, str]:
    headers: dict[str, str] = world.auth("CITIZEN", sub=sub)
    return headers


async def resolved(world: Any, reporter: UUID, upvoter: UUID | None = None) -> tuple[UUID, str]:
    """A ticket at ORIGIN taken to RESOLVED through the P5-01 endpoints (crew 1, Omar)."""
    ticket = await world.ticket(reporter)
    await world.subscribe(ticket, upvoter or uuid4())
    await world.photo(ticket, reporter)  # an INITIAL photo for the "before" list
    resp = await world.client.post(
        f"{TICKETS}/{ticket}/assignments", json={"crew_id": 1}, headers=world.auth("MANAGER")
    )
    assert resp.status_code == 201, resp.text
    wo = str(resp.json()["id"])
    for action in ("START_TRAVEL", "START_WORK"):
        r = await world.client.post(
            f"{WORK_ORDERS}/{wo}/status", json={"action": action}, headers=omar(world)
        )
        assert r.status_code == 200, r.text
    shot = (datetime.now(UTC) - timedelta(seconds=10)).isoformat().replace("+00:00", "Z")
    r = await world.client.post(
        f"{WORK_ORDERS}/{wo}/completion",
        json={
            "media_key": new_media_key(OMAR, uuid4()),
            "capture_location": {"lat": ORIGIN[0], "lng": ORIGIN[1], "accuracy_m": 5.0},
            "captured_at": shot,
        },
        headers=omar(world),
    )
    assert r.status_code == 200, r.text
    assert r.json()["ticket_status"] == "RESOLVED"
    return ticket, wo


def rate(speed: Any = 5, quality: Any = 4, **extra: Any) -> dict[str, Any]:
    return {"speed_rating": speed, "quality_rating": quality, **extra}


def dispute_body(owner: UUID, reason: str = "The hole is back") -> dict[str, Any]:
    return {"reason": reason, "media_key": new_media_key(owner, uuid4())}


async def post_dispute(world: Any, ticket: UUID, who: UUID, body: dict[str, Any]) -> Any:
    return await world.client.post(
        f"{TICKETS}/{ticket}/disputes", json=body, headers=citizen(world, who)
    )


async def decide(world: Any, dispute_id: str, decision: str, reason: str = "Checked") -> Any:
    return await world.client.post(
        f"{DISPUTES}/{dispute_id}/decision",
        json={"decision": decision, "reason": reason},
        headers=world.auth("MANAGER"),
    )


# ---------------------------------------------------------------- guards
ROUTES = [
    ("post", f"{TICKETS}/{uuid4()}/confirmation", rate()),
    ("post", f"{TICKETS}/{uuid4()}/disputes", dispute_body(uuid4())),
    ("get", DISPUTES, None),
    ("post", f"{DISPUTES}/{uuid4()}/decision", {"decision": "ACCEPT", "reason": "x"}),
]


@pytest.mark.parametrize(("method", "url", "body"), ROUTES)
async def test_every_route_needs_a_token(world: Any, method: str, url: str, body: Any) -> None:
    resp = await world.client.request(method, url, json=body)
    assert_problem(resp, 401, "AUTH_REQUIRED")


@pytest.mark.parametrize(
    ("method", "url", "body", "roles"),
    [
        (*ROUTES[0], ("WORKER", "DISPATCHER", "MANAGER")),
        (*ROUTES[1], ("WORKER", "DISPATCHER", "MANAGER")),
        (*ROUTES[2], ("CITIZEN", "WORKER", "DISPATCHER")),
        (*ROUTES[3], ("CITIZEN", "WORKER", "DISPATCHER")),
    ],
)
async def test_wrong_role_is_403(
    world: Any, method: str, url: str, body: Any, roles: tuple[str, ...]
) -> None:
    for role in roles:
        resp = await world.client.request(method, url, json=body, headers=world.auth(role))
        assert_problem(resp, 403, "AUTH_ROLE_FORBIDDEN")


async def test_citizen_without_kyc_reaches_the_use_case(world: Any) -> None:
    """``require_roles(CITIZEN)`` only: no KYC re-check (the reporter was VERIFIED)."""
    reporter = uuid4()
    ticket, _ = await resolved(world, reporter)
    resp = await world.client.post(
        f"{TICKETS}/{ticket}/confirmation",
        json=rate(),
        headers=world.auth("CITIZEN", sub=reporter, kyc="PENDING"),
    )
    assert resp.status_code == 201, resp.text


# ---------------------------------------------------------------- R1 confirmation
async def test_confirmation_closes_verified_and_answers_the_citizen_detail(world: Any) -> None:
    reporter, upvoter = uuid4(), uuid4()
    ticket, wo = await resolved(world, reporter, upvoter)
    before = len(await pushes(world))
    resp = await world.client.post(
        f"{TICKETS}/{ticket}/confirmation",
        json=rate(5, 4, comment="  Quick and clean  "),
        headers=citizen(world, reporter),
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert (body["id"], body["status"], body["source"]) == (
        str(ticket),
        "CLOSED_VERIFIED",
        "REPORTER",
    )
    assert body["closed_at"] is not None
    assert body["history"][-1]["to_status"] == "CLOSED_VERIFIED"
    assert body["history"][-1]["actor_role"] == "CITIZEN"
    assert "reporter_id" not in json.dumps(body)
    rows = await world.sql(
        "SELECT work_order_id, rated_by, speed_rating, quality_rating, comment FROM civic.ratings"
    )
    assert [
        (str(r.work_order_id), r.rated_by, r.speed_rating, r.quality_rating, r.comment)
        for r in rows
    ] == [(wo, reporter, 5, 4, "Quick and clean")]
    new = (await pushes(world))[before:]
    assert [(p["template"], p["user_id"], p["params"]["status"]) for p in new] == [
        ("TICKET_UPDATED", str(upvoter), "CLOSED_VERIFIED")
    ]


async def test_confirmation_blank_comment_is_stored_as_null(world: Any) -> None:
    reporter = uuid4()
    ticket, _ = await resolved(world, reporter)
    resp = await world.client.post(
        f"{TICKETS}/{ticket}/confirmation",
        json=rate(comment="   "),
        headers=citizen(world, reporter),
    )
    assert resp.status_code == 201, resp.text
    assert [r.comment for r in await world.sql("SELECT comment FROM civic.ratings")] == [None]


async def test_confirmation_errors_in_order(world: Any) -> None:
    reporter, upvoter = uuid4(), uuid4()
    pending = await world.ticket(reporter)  # SUBMITTED
    await world.subscribe(pending, upvoter)
    url = f"{TICKETS}/{pending}/confirmation"
    bad = rate(0, 9, comment="x" * 501)
    # unknown ticket, and a ticket the caller cannot see → 404 (no existence leak)
    for target in (uuid4(), pending):
        resp = await world.client.post(
            f"{TICKETS}/{target}/confirmation", json=bad, headers=citizen(world, uuid4())
        )
        assert_problem(resp, 404, "TICKET_NOT_FOUND")
    # an upvoter sees it but is not the reporter → 403, before the ratings and the status
    resp = await world.client.post(url, json=bad, headers=citizen(world, upvoter))
    body = assert_problem(resp, 403, "NOT_TICKET_REPORTER")
    assert body["title"] == "Only the reporter can do this"
    # ratings and comment → 422 with the field, before the status
    for payload, field in (
        (rate(0, 4), "speed_rating"),
        (rate(5, 6), "quality_rating"),
        (rate(comment="x" * 501), "comment"),
    ):
        resp = await world.client.post(url, json=payload, headers=citizen(world, reporter))
        assert field_of(assert_problem(resp, 422, "VALIDATION_FAILED")) == field
    # not RESOLVED → 409 with current_status
    resp = await world.client.post(url, json=rate(), headers=citizen(world, reporter))
    body = assert_problem(resp, 409, "TICKET_INVALID_TRANSITION")
    assert body["current_status"] == "SUBMITTED"


async def test_confirmation_twice_is_409(world: Any) -> None:
    reporter = uuid4()
    ticket, _ = await resolved(world, reporter)
    url = f"{TICKETS}/{ticket}/confirmation"
    assert (
        await world.client.post(url, json=rate(), headers=citizen(world, reporter))
    ).status_code == 201
    resp = await world.client.post(url, json=rate(), headers=citizen(world, reporter))
    assert assert_problem(resp, 409, "TICKET_INVALID_TRANSITION")["current_status"] == (
        "CLOSED_VERIFIED"
    )


@pytest.mark.parametrize("payload", [rate("five"), rate(4.5), {"speed_rating": 5}, rate(extra="x")])
async def test_confirmation_malformed_body_is_422(world: Any, payload: dict[str, Any]) -> None:
    resp = await world.client.post(
        f"{TICKETS}/{uuid4()}/confirmation", json=payload, headers=citizen(world, uuid4())
    )
    assert_problem(resp, 422, "VALIDATION_FAILED")


# ---------------------------------------------------------------- R2 dispute
async def test_dispute_escalates_and_queues_no_push(world: Any) -> None:
    reporter = uuid4()
    ticket, wo = await resolved(world, reporter)
    before = await pushes(world)
    body = dispute_body(reporter, "  Water again  ")
    resp = await post_dispute(world, ticket, reporter, body)
    assert resp.status_code == 201, resp.text
    out = resp.json()
    assert set(out) == DISPUTE_KEYS
    assert (out["ticket_id"], out["work_order_id"], out["status"], out["reason"]) == (
        str(ticket),
        wo,
        "OPEN",
        "Water again",
    )
    assert (out["decided_at"], out["decision_reason"]) == (None, None)
    assert out["created_at"].endswith("Z") or "+00:00" in out["created_at"]
    assert await pushes(world) == before  # managers: console badge only (D-M3-31)
    media = await world.sql(
        "SELECT work_order_id, media_type::text AS m, capture_location, captured_at, uploaded_by"
        " FROM civic.ticket_media WHERE storage_key = :k",
        {"k": body["media_key"]},
    )
    assert [
        (str(r.work_order_id), r.m, r.capture_location, r.captured_at, r.uploaded_by) for r in media
    ] == [(wo, "DISPUTE", None, None, reporter)]
    detail = await world.client.get(f"{TICKETS}/{ticket}", headers=citizen(world, reporter))
    assert detail.json()["status"] == "DISPUTED_ESCALATED"


async def test_dispute_errors_in_order(world: Any) -> None:
    reporter, upvoter = uuid4(), uuid4()
    ticket, _ = await resolved(world, reporter, upvoter)
    bad = {"reason": "   ", "media_key": "nope"}
    for target, who in ((uuid4(), reporter), (ticket, uuid4())):
        assert_problem(await post_dispute(world, target, who, bad), 404, "TICKET_NOT_FOUND")
    assert_problem(await post_dispute(world, ticket, upvoter, bad), 403, "NOT_TICKET_REPORTER")
    resp = await post_dispute(world, ticket, reporter, bad)
    assert field_of(assert_problem(resp, 422, "VALIDATION_FAILED")) == "reason"
    resp = await post_dispute(world, ticket, reporter, {"reason": "x" * 501, "media_key": "nope"})
    assert field_of(assert_problem(resp, 422, "VALIDATION_FAILED")) == "reason"
    resp = await post_dispute(world, ticket, reporter, {"reason": "ok", "media_key": "nope"})
    assert field_of(assert_problem(resp, 422, "VALIDATION_FAILED")) == "media_key"
    resp = await post_dispute(world, ticket, reporter, dispute_body(upvoter))
    assert_problem(resp, 403, "MEDIA_KEY_NOT_OWNED")
    first = dispute_body(reporter)
    assert (await post_dispute(world, ticket, reporter, first)).status_code == 201
    # a second dispute: DISPUTE_EXISTS (before the status, which is now DISPUTED_ESCALATED)
    body = assert_problem(
        await post_dispute(world, ticket, reporter, dispute_body(reporter)), 409, "DISPUTE_EXISTS"
    )
    assert body["title"] == "A dispute already exists"
    # another RESOLVED ticket of the same reporter: reusing the first photo key → 422 media_key
    other, _ = await resolved(world, reporter)
    resp = await post_dispute(world, other, reporter, first)
    assert field_of(assert_problem(resp, 422, "VALIDATION_FAILED")) == "media_key"
    assert (await world.client.get(f"{TICKETS}/{other}", headers=citizen(world, reporter))).json()[
        "status"
    ] == "RESOLVED"


async def test_dispute_on_a_ticket_that_is_not_resolved_is_409(world: Any) -> None:
    reporter = uuid4()
    pending = await world.ticket(reporter)
    resp = await post_dispute(world, pending, reporter, dispute_body(reporter))
    assert assert_problem(resp, 409, "TICKET_INVALID_TRANSITION")["current_status"] == "SUBMITTED"


async def test_dispute_after_confirmation_is_409_invalid_transition(world: Any) -> None:
    reporter = uuid4()
    ticket, _ = await resolved(world, reporter)
    await world.client.post(
        f"{TICKETS}/{ticket}/confirmation", json=rate(), headers=citizen(world, reporter)
    )
    resp = await post_dispute(world, ticket, reporter, dispute_body(reporter))
    body = assert_problem(resp, 409, "TICKET_INVALID_TRANSITION")
    assert body["current_status"] == "CLOSED_VERIFIED"


# ---------------------------------------------------------------- R3 list
async def open_dispute(world: Any) -> tuple[UUID, str, UUID, str]:
    reporter = uuid4()
    ticket, wo = await resolved(world, reporter)
    resp = await post_dispute(world, ticket, reporter, dispute_body(reporter))
    assert resp.status_code == 201, resp.text
    return ticket, wo, reporter, str(resp.json()["id"])


async def test_list_shows_before_after_and_dispute_photos(world: Any) -> None:
    ticket, wo, reporter, dispute_id = await open_dispute(world)
    resp = await world.client.get(DISPUTES, headers=world.auth("MANAGER"))
    assert resp.status_code == 200, resp.text
    page = resp.json()
    assert page["next_cursor"] is None
    [item] = page["items"]
    assert set(item) == ITEM_KEYS
    assert (item["id"], item["ticket_id"], item["work_order_id"], item["crew_id"]) == (
        dispute_id,
        str(ticket),
        wo,
        1,
    )
    assert set(item["ticket"]) == {
        "id",
        "category_id",
        "status",
        "severity",
        "location",
        "landmark_text",
        "zone_id",
        "upvote_count",
    }
    assert item["ticket"]["status"] == "DISPUTED_ESCALATED"
    photos = item["photos"]
    assert [p["media_type"] for p in photos["before"]] == ["INITIAL"]
    assert [p["media_type"] for p in photos["after"]] == ["COMPLETION"]
    assert photos["dispute"]["media_type"] == "DISPUTE"
    for photo in [*photos["before"], *photos["after"], photos["dispute"]]:
        assert set(photo) == PHOTO_KEYS
        assert photo["url"].startswith("http://localhost:9000/media/civic-media/uploads/")
        assert "X-Amz-Signature" in photo["url"]
    text = resp.text
    # Photo keys embed the uploader's sub by design (ADR-005, as in GET /tickets/{id}); no other
    # field carries the reporter's id.
    for photo in [*photos["before"], *photos["after"], photos["dispute"]]:
        text = text.replace(json.dumps(photo["url"])[1:-1], "")
    assert str(reporter) not in text
    for leak in ("reporter_id", "raised_by", "decided_by", "+20"):
        assert leak not in text


async def test_list_filters_by_status_and_pages(world: Any) -> None:
    ids = [(await open_dispute(world))[3] for _ in range(3)]
    manager = world.auth("MANAGER")
    first = (await world.client.get(DISPUTES, params={"limit": 2}, headers=manager)).json()
    assert [i["id"] for i in first["items"]] == [ids[2], ids[1]]
    rest = (
        await world.client.get(
            DISPUTES, params={"limit": 2, "cursor": first["next_cursor"]}, headers=manager
        )
    ).json()
    assert ([i["id"] for i in rest["items"]], rest["next_cursor"]) == ([ids[0]], None)
    assert (await decide(world, ids[0], "ACCEPT")).status_code == 200
    accepted = (
        await world.client.get(DISPUTES, params={"status": "ACCEPTED"}, headers=manager)
    ).json()
    assert [(i["id"], i["status"]) for i in accepted["items"]] == [(ids[0], "ACCEPTED")]
    still_open = (await world.client.get(DISPUTES, headers=manager)).json()
    assert [i["id"] for i in still_open["items"]] == [ids[2], ids[1]]


@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"limit": 0}, "limit"),
        ({"limit": 101}, "limit"),
        ({"cursor": "!!"}, "cursor"),
        ({"status": "CLOSED"}, "status"),
    ],
)
async def test_list_validation(world: Any, params: dict[str, Any], field: str) -> None:
    resp = await world.client.get(DISPUTES, params=params, headers=world.auth("MANAGER"))
    assert field_of(assert_problem(resp, 422, "VALIDATION_FAILED")) == field


# ---------------------------------------------------------------- R4 decision
async def test_accept_reopens_and_tells_the_reporter_and_upvoters(world: Any) -> None:
    reporter, upvoter = uuid4(), uuid4()
    ticket, _ = await resolved(world, reporter, upvoter)
    resp = await post_dispute(world, ticket, reporter, dispute_body(reporter))
    dispute_id = resp.json()["id"]
    before = len(await pushes(world))
    resp = await decide(world, dispute_id, "ACCEPT", "  Crew will return  ")
    assert resp.status_code == 200, resp.text
    out = resp.json()
    assert set(out) == DISPUTE_KEYS
    assert (out["status"], out["decision_reason"]) == ("ACCEPTED", "Crew will return")
    assert out["decided_at"] is not None
    detail = (await world.client.get(f"{TICKETS}/{ticket}", headers=world.auth("MANAGER"))).json()
    assert (detail["status"], detail["resolved_at"]) == ("REOPENED", None)
    assert detail["history"][-1]["reason"] == "Crew will return"
    new = (await pushes(world))[before:]
    assert [(p["template"], p["user_id"]) for p in new] == [
        ("DISPUTE_DECIDED", str(reporter)),
        ("TICKET_UPDATED", str(upvoter)),
    ]
    assert new[0]["params"]["decision"] == "ACCEPTED"
    audit = await world.sql(
        "SELECT action, target_type, details FROM civic.audit_log WHERE target_id = :d",
        {"d": dispute_id},
    )
    assert [(a.action, a.target_type) for a in audit] == [("DISPUTE_ACCEPTED", "dispute")]
    assert audit[0].details["ticket_id"] == str(ticket)


async def test_reject_closes_by_manager_and_a_second_decision_is_409(world: Any) -> None:
    ticket, _, _, dispute_id = await open_dispute(world)
    resp = await decide(world, dispute_id, "REJECT")
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "REJECTED"
    detail = (await world.client.get(f"{TICKETS}/{ticket}", headers=world.auth("MANAGER"))).json()
    assert detail["status"] == "CLOSED_BY_MANAGER"
    assert detail["closed_at"] is not None
    body = assert_problem(await decide(world, dispute_id, "ACCEPT"), 409, "DISPUTE_ALREADY_DECIDED")
    assert body["title"] == "Dispute already decided"


async def test_decision_errors(world: Any) -> None:
    assert_problem(await decide(world, str(uuid4()), "ACCEPT", ""), 404, "NOT_FOUND")
    _, _, _, dispute_id = await open_dispute(world)
    for reason in ("", "   ", "x" * 501):
        resp = await decide(world, dispute_id, "ACCEPT", reason)
        assert field_of(assert_problem(resp, 422, "VALIDATION_FAILED")) == "reason"
    resp = await decide(world, dispute_id, "MAYBE")
    assert_problem(resp, 422, "VALIDATION_FAILED")


async def test_decision_on_a_ticket_moved_meanwhile_is_409_invalid_transition(world: Any) -> None:
    ticket, _, _, dispute_id = await open_dispute(world)
    await world.sql("UPDATE civic.tickets SET status = 'RESOLVED' WHERE id = :t", {"t": ticket})
    body = assert_problem(
        await decide(world, dispute_id, "ACCEPT"), 409, "TICKET_INVALID_TRANSITION"
    )
    assert body["current_status"] == "RESOLVED"
    rows = await world.sql("SELECT status::text AS s FROM civic.disputes")
    assert [r.s for r in rows] == ["OPEN"]  # rolled back


# ---------------------------------------------------------------- OpenAPI
def test_openapi_documents_the_feedback_routes(world: Any) -> None:
    spec = world.app.openapi()
    routes = {
        ("post", "/api/civic/tickets/{ticket_id}/confirmation"): (
            "201",
            {"401", "403", "404", "409", "422"},
        ),
        ("post", "/api/civic/tickets/{ticket_id}/disputes"): (
            "201",
            {"401", "403", "404", "409", "422"},
        ),
        ("get", "/api/civic/disputes"): ("200", {"401", "403", "422"}),
        ("post", "/api/civic/disputes/{dispute_id}/decision"): (
            "200",
            {"401", "403", "404", "409", "422"},
        ),
    }
    for (method, path), (ok, problems) in routes.items():
        op = spec["paths"][path][method]
        assert op["tags"] == ["Feedback"], path
        assert op["summary"], path
        assert {ok} | problems <= set(op["responses"]), path
    schemas = spec["components"]["schemas"]
    assert set(schemas["DisputeOut"]["properties"]) == DISPUTE_KEYS
    assert set(schemas["DisputeItem"]["properties"]) == ITEM_KEYS
    speed = schemas["ConfirmationIn"]["properties"]["speed_rating"]
    assert (speed["minimum"], speed["maximum"]) == (1, 5)
    assert schemas["DecisionIn"]["properties"]["reason"]["maxLength"] == 500
