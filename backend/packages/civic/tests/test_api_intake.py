"""P3-01 R4-R7: nearby, ``POST /tickets`` (202, validation, idempotency, 503), receipts."""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import pytest

from citypulse_common.idempotency import body_hash
from citypulse_common.streams import Envelope
from civic.adapters.intake_publisher import INTAKE_SCRIPT, idem_key
from civic.adapters.receipt_store import RECEIPT_TTL_S, RedisReceiptStore, receipt_key
from civic.domain.intake import IntakeMessage
from civic.domain.receipts import INTAKE_FAILED, ReceiptStatus
from civic.main import API_PREFIX

TICKETS = f"{API_PREFIX}/tickets"
NEARBY = f"{API_PREFIX}/tickets/nearby"
ORIGIN = {"lat": 30.0444, "lng": 31.2357}


def keys_of(sub: UUID, n: int) -> list[str]:
    return [f"uploads/{sub}/{uuid4()}.jpg" for _ in range(n)]


def report(sub: UUID, **changes: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "category_id": 1,
        "location": dict(ORIGIN),
        "landmark_text": "Near the metro exit",
        "media_keys": keys_of(sub, 1),
    }
    body.update(changes)
    return body


def assert_problem(resp: Any, status: int, code: str) -> dict[str, Any]:
    assert resp.status_code == status, resp.text
    assert resp.headers["content-type"] == "application/problem+json"
    body: dict[str, Any] = resp.json()
    assert body["code"] == code
    return body


async def submit(
    world: Any,
    sub: UUID,
    body: dict[str, Any],
    key: UUID | str | None = None,
    **headers: str,
) -> Any:
    hdrs = {**world.auth(sub=sub), **headers}
    if key is not None:
        hdrs["Idempotency-Key"] = str(key)
    return await world.client.post(TICKETS, json=body, headers=hdrs)


# ---------------------------------------------------------------- POST /tickets: success
async def test_report_is_queued_with_a_receipt_and_one_stream_entry(world: Any) -> None:
    sub, key, trace = uuid4(), uuid4(), uuid4().hex
    body = report(sub, media_keys=keys_of(sub, 3), landmark_text="  قرب محطة المترو  ")
    resp = await submit(world, sub, body, key, **{"X-Request-ID": trace})
    assert resp.status_code == 202, resp.text
    out = resp.json()
    receipt_id = UUID(out["receipt_id"])
    assert out == {
        "receipt_id": str(receipt_id),
        "status": "QUEUED",
        "poll": f"/api/civic/receipts/{receipt_id}",
    }

    # Receipt: written by the Lua script, readable by the shared RedisReceiptStore (P3-02).
    receipt = await RedisReceiptStore(world.redis).get(receipt_id)
    assert receipt is not None
    assert (receipt.status, receipt.reporter_id, receipt.ticket_id, receipt.failure_code) == (
        ReceiptStatus.QUEUED,
        sub,
        None,
        None,
    )
    assert receipt.created_at == receipt.updated_at
    assert RECEIPT_TTL_S - 5 <= await world.redis.ttl(receipt_key(receipt_id)) <= RECEIPT_TTL_S
    assert RECEIPT_TTL_S - 5 <= await world.redis.ttl(idem_key(sub, key)) <= RECEIPT_TTL_S

    # Stream entry: the envelope + a strict civic.report.submitted v1 payload.
    [(_, fields)] = await world.stream()
    envelope = Envelope.from_fields(fields)
    assert (envelope.type, envelope.v, envelope.producer) == ("civic.report.submitted", 1, "civic")
    assert envelope.trace_id == trace
    message = IntakeMessage.from_data(envelope.data)
    assert message.receipt_id == receipt_id
    assert message.reporter_id == sub
    assert message.category_id == 1
    assert message.upvote_ticket_id is None
    assert (message.location.lat, message.location.lng) == (30.0444, 31.2357)
    assert message.landmark_text == "قرب محطة المترو"  # trimmed
    assert list(message.media_keys) == body["media_keys"]
    assert abs(message.submitted_at - datetime.now(UTC)) < timedelta(seconds=10)
    assert receipt.created_at == message.submitted_at


async def test_upvote_without_photos_is_queued(world: Any) -> None:
    sub, target = uuid4(), uuid4()
    body = {"upvote_ticket_id": str(target), "location": ORIGIN, "media_keys": []}
    resp = await submit(world, sub, body, uuid4())
    assert resp.status_code == 202, resp.text
    [(_, fields)] = await world.stream()
    message = IntakeMessage.from_data(Envelope.from_fields(fields).data)
    assert message.is_upvote
    assert message.upvote_ticket_id == target
    assert message.category_id is None
    assert message.landmark_text is None
    assert message.media_keys == ()


async def test_empty_landmark_becomes_null(world: Any) -> None:
    sub = uuid4()
    assert (await submit(world, sub, report(sub, landmark_text="   "), uuid4())).status_code == 202
    [(_, fields)] = await world.stream()
    assert Envelope.from_fields(fields).data["landmark_text"] is None


# ---------------------------------------------------------------- idempotency
async def test_same_key_same_body_returns_the_first_receipt(world: Any) -> None:
    sub, key = uuid4(), uuid4()
    body = report(sub)
    first = await submit(world, sub, body, key)
    again = await submit(world, sub, body, key)
    assert first.status_code == again.status_code == 202
    assert again.json() == first.json()
    assert len(await world.stream()) == 1


async def test_equivalent_bodies_hash_the_same(world: Any) -> None:
    sub, key = uuid4(), uuid4()
    keys = keys_of(sub, 1)
    a = report(sub, media_keys=keys, location={"lat": 30, "lng": 31.2357}, landmark_text="x")
    b = report(sub, media_keys=keys, location={"lng": 31.2357, "lat": 30.0}, landmark_text=" x ")
    first, again = await submit(world, sub, a, key), await submit(world, sub, b, key)
    assert again.json()["receipt_id"] == first.json()["receipt_id"]
    assert len(await world.stream()) == 1


async def test_key_case_does_not_matter(world: Any) -> None:
    sub, key = uuid4(), uuid4()
    body = report(sub)
    first = await submit(world, sub, body, str(key).upper())
    again = await submit(world, sub, body, str(key))
    assert again.json()["receipt_id"] == first.json()["receipt_id"]


async def test_same_key_other_body_is_422_reused(world: Any) -> None:
    sub, key = uuid4(), uuid4()
    assert (await submit(world, sub, report(sub), key)).status_code == 202
    resp = await submit(world, sub, report(sub, landmark_text="another place"), key)
    problem = assert_problem(resp, 422, "IDEMPOTENCY_KEY_REUSED")
    assert problem["errors"][0]["field"] == "Idempotency-Key"
    assert len(await world.stream()) == 1


async def test_parallel_same_key_requests_queue_once(world: Any) -> None:
    sub, key = uuid4(), uuid4()
    body = report(sub)
    responses = await asyncio.gather(*(submit(world, sub, body, key) for _ in range(12)))
    assert {r.status_code for r in responses} == {202}
    assert len({r.json()["receipt_id"] for r in responses}) == 1
    assert await world.redis.xlen("civic.intake") == 1
    assert len(await world.redis.keys("civic:receipt:*")) == 1


async def test_keys_are_per_user(world: Any) -> None:
    key = uuid4()
    a, b = uuid4(), uuid4()
    ra, rb = await submit(world, a, report(a), key), await submit(world, b, report(b), key)
    assert ra.status_code == rb.status_code == 202
    assert ra.json()["receipt_id"] != rb.json()["receipt_id"]
    assert len(await world.stream()) == 2


async def test_stored_record_uses_the_contract_field_names(world: Any) -> None:
    sub, key = uuid4(), uuid4()
    body = report(sub)
    receipt_id = (await submit(world, sub, body, key)).json()["receipt_id"]
    raw = await world.redis.get(idem_key(sub, key))
    expected_hash = body_hash(
        {
            "category_id": 1,
            "upvote_ticket_id": None,
            "location": {"lat": 30.0444, "lng": 31.2357},
            "landmark_text": "Near the metro exit",
            "media_keys": body["media_keys"],
        }
    )
    assert raw == f'{{"receipt_id":"{receipt_id}","body_hash":"{expected_hash}"}}'


async def test_evalsha_falls_back_to_eval_after_a_script_flush(world: Any) -> None:
    sub = uuid4()
    await world.redis.script_flush()
    assert (await submit(world, sub, report(sub), uuid4())).status_code == 202
    assert len(await world.stream()) == 1
    assert "#!lua" in INTAKE_SCRIPT


@pytest.mark.parametrize("key", [None, "not-a-uuid", ""])
async def test_idempotency_key_is_required(world: Any, key: str | None) -> None:
    sub = uuid4()
    resp = await submit(world, sub, report(sub), key)
    problem = assert_problem(resp, 422, "VALIDATION_FAILED")
    assert problem["errors"][0]["field"] == "Idempotency-Key"
    assert await world.redis.xlen("civic.intake") == 0


# ---------------------------------------------------------------- validation and guards
def _bodies(sub: UUID) -> list[tuple[str, dict[str, Any], str]]:
    other = uuid4()
    k = keys_of(sub, 4)
    return [
        ("both", report(sub, upvote_ticket_id=str(uuid4())), "category_id"),
        ("neither", {"location": ORIGIN, "media_keys": k[:1]}, "category_id"),
        ("report without photo", report(sub, media_keys=[]), "media_keys"),
        ("four photos", report(sub, media_keys=k), "media_keys"),
        ("duplicate photo", report(sub, media_keys=[k[0], k[0]]), "media_keys"),
        ("upvote with 4", {"upvote_ticket_id": str(other), "location": ORIGIN, "media_keys": k},
         "media_keys"),
        ("malformed key", report(sub, media_keys=[f"uploads/{sub}/x.png"]), "media_keys.0"),
        ("landmark 201", report(sub, landmark_text="a" * 201), "landmark_text"),
        ("outside Egypt", report(sub, location={"lat": 51.5, "lng": -0.12}), "location"),
        ("bad lat", report(sub, location={"lat": 95, "lng": 31}), "location.lat"),
        ("inactive category", report(sub, category_id=99), "category_id"),
        ("category 0", report(sub, category_id=0), "category_id"),
        ("unknown field", report(sub, severity="HIGH"), "severity"),
        ("no location", {"category_id": 1, "media_keys": k[:1]}, "location"),
    ]  # fmt: skip


@pytest.mark.parametrize("case", range(14))
async def test_validation_failures(world: Any, case: int) -> None:
    sub = uuid4()
    name, body, field = _bodies(sub)[case]
    problem = assert_problem(await submit(world, sub, body, uuid4()), 422, "VALIDATION_FAILED")
    assert field in [e["field"] for e in problem["errors"]], name
    assert await world.redis.xlen("civic.intake") == 0


async def test_landmark_of_200_after_trimming_is_fine(world: Any) -> None:
    sub = uuid4()
    resp = await submit(world, sub, report(sub, landmark_text=f"  {'a' * 200}  "), uuid4())
    assert resp.status_code == 202, resp.text


async def test_another_users_key_is_403(world: Any) -> None:
    sub = uuid4()
    body = report(sub, media_keys=[*keys_of(sub, 1), *keys_of(uuid4(), 1)])
    assert_problem(await submit(world, sub, body, uuid4()), 403, "MEDIA_KEY_NOT_OWNED")
    assert await world.redis.xlen("civic.intake") == 0


async def test_unverified_citizen_is_403_kyc_required(world: Any) -> None:
    sub = uuid4()
    headers = {**world.auth(sub=sub, kyc="UNVERIFIED"), "Idempotency-Key": str(uuid4())}
    resp = await world.client.post(TICKETS, json=report(sub), headers=headers)
    assert_problem(resp, 403, "KYC_REQUIRED")


@pytest.mark.parametrize("role", ["WORKER", "DISPATCHER", "MANAGER"])
async def test_other_roles_are_403(world: Any, role: str) -> None:
    headers = {**world.auth(role), "Idempotency-Key": str(uuid4())}
    resp = await world.client.post(TICKETS, json=report(uuid4()), headers=headers)
    assert_problem(resp, 403, "AUTH_ROLE_FORBIDDEN")


async def test_needs_a_token(world: Any) -> None:
    resp = await world.client.post(TICKETS, json=report(uuid4()))
    assert_problem(resp, 401, "AUTH_REQUIRED")


async def test_redis_down_is_503_intake_unavailable(down_world: Any) -> None:
    sub = uuid4()
    resp = await submit(down_world, sub, report(sub), uuid4())
    problem = assert_problem(resp, 503, "INTAKE_UNAVAILABLE")
    assert problem["retryable"] is True
    assert resp.headers["Retry-After"] == "5"
    assert problem["type"] == "https://citypulse.local/problems/intake-unavailable"


async def test_redis_down_second_intake_is_fast_and_leaves_no_future(
    down_world: Any, caplog: pytest.LogCaptureFixture
) -> None:
    """P3-06 R3/AC2: the shared 5 s memo answers the second 503 without touching Redis.

    Guard for "Future exception was never retrieved": asyncio debug on, a loop exception handler
    and the ``asyncio`` logger captured, garbage collected after both requests.
    """
    import gc

    caplog.set_level(logging.ERROR, logger="asyncio")
    loop = asyncio.get_running_loop()
    contexts: list[dict[str, Any]] = []
    previous_handler, previous_debug = loop.get_exception_handler(), loop.get_debug()
    loop.set_exception_handler(lambda _loop, context: contexts.append(context))
    loop.set_debug(True)
    try:
        elapsed: list[float] = []
        for _ in range(2):
            sub = uuid4()
            started = time.perf_counter()
            resp = await submit(down_world, sub, report(sub), uuid4())
            elapsed.append(time.perf_counter() - started)
            assert_problem(resp, 503, "INTAKE_UNAVAILABLE")
            assert resp.headers["Retry-After"] == "5"
        gc.collect()
        await asyncio.sleep(0.1)  # let any orphaned future be finalised and reported
        gc.collect()
    finally:
        loop.set_debug(previous_debug)
        loop.set_exception_handler(previous_handler)
    # Touching Redis costs at least its 0.5 s connect timeout where a closed port is not refused at
    # once (Windows). Without Redis: 0.03 s, up to 0.14 s on a fully loaded laptop (P6-05 R5).
    assert elapsed[1] < 0.2, f"second 503 took {elapsed[1]:.3f} s"
    messages = [str(c.get("message")) for c in contexts] + [r.getMessage() for r in caplog.records]
    assert not [m for m in messages if "never retrieved" in m], messages


# ---------------------------------------------------------------- receipts
async def test_receipt_lifecycle_for_its_owner(world: Any) -> None:
    sub = uuid4()
    receipt_id = UUID((await submit(world, sub, report(sub), uuid4())).json()["receipt_id"])
    url = f"{API_PREFIX}/receipts/{receipt_id}"
    resp = await world.client.get(url, headers=world.auth(sub=sub))
    assert resp.status_code == 200
    assert resp.json() == {
        "receipt_id": str(receipt_id),
        "status": "QUEUED",
        "ticket_id": None,
        "failure_code": None,
    }
    store, ticket_id = RedisReceiptStore(world.redis), uuid4()
    await store.mark_accepted(receipt_id, ticket_id)
    body = (await world.client.get(url, headers=world.auth(sub=sub))).json()
    assert (body["status"], body["ticket_id"], body["failure_code"]) == (
        "ACCEPTED",
        str(ticket_id),
        None,
    )
    await store.mark_failed(receipt_id, INTAKE_FAILED)
    body = (await world.client.get(url, headers=world.auth(sub=sub))).json()
    assert (body["status"], body["ticket_id"], body["failure_code"]) == (
        "FAILED",
        None,
        "INTAKE_FAILED",
    )


async def test_receipt_of_someone_else_unknown_or_expired_is_404(world: Any) -> None:
    sub = uuid4()
    receipt_id = (await submit(world, sub, report(sub), uuid4())).json()["receipt_id"]
    url = f"{API_PREFIX}/receipts/{receipt_id}"
    assert_problem(await world.client.get(url, headers=world.auth()), 404, "RECEIPT_NOT_FOUND")
    unknown = f"{API_PREFIX}/receipts/{uuid4()}"
    assert_problem(
        await world.client.get(unknown, headers=world.auth(sub=sub)), 404, "RECEIPT_NOT_FOUND"
    )
    await world.redis.delete(receipt_key(UUID(receipt_id)))  # 24 h later
    assert_problem(
        await world.client.get(url, headers=world.auth(sub=sub)), 404, "RECEIPT_NOT_FOUND"
    )


async def test_receipt_guards(world: Any) -> None:
    url = f"{API_PREFIX}/receipts/{uuid4()}"
    assert_problem(await world.client.get(url), 401, "AUTH_REQUIRED")
    assert_problem(
        await world.client.get(url, headers=world.auth("DISPATCHER")), 403, "AUTH_ROLE_FORBIDDEN"
    )


async def test_receipt_when_redis_is_down(down_world: Any) -> None:
    resp = await down_world.client.get(
        f"{API_PREFIX}/receipts/{uuid4()}", headers=down_world.auth()
    )
    problem = assert_problem(resp, 503, "SERVICE_UNAVAILABLE")
    assert problem["retryable"] is True


# ---------------------------------------------------------------- nearby
async def nearby(world: Any, headers: dict[str, str] | None = None, **params: Any) -> Any:
    query = {"lat": ORIGIN["lat"], "lng": ORIGIN["lng"], "category_id": 1, **params}
    return await world.client.get(NEARBY, params=query, headers=headers or world.auth())


async def test_nearby_match_with_the_earliest_photo(world: Any) -> None:
    reporter = uuid4()
    ticket = await world.ticket(reporter, distance_m=20, azimuth=30, upvotes=4)
    now = datetime.now(UTC)
    later = await world.photo(ticket, reporter, created_at=now)
    first = await world.photo(ticket, reporter, created_at=now - timedelta(minutes=5))
    await world.photo(
        ticket, reporter, media_type="COMPLETION", created_at=now - timedelta(hours=1)
    )

    resp = await nearby(world)
    assert resp.status_code == 200, resp.text
    match = resp.json()["match"]
    assert match["ticket_id"] == str(ticket)
    assert match["status"] == "SUBMITTED"
    assert match["distance_m"] == 20.0
    assert match["upvote_count"] == 4
    url = urlsplit(match["photo_url"])
    assert url.path == f"/media/civic-media/{first}"
    assert later not in match["photo_url"]
    assert "X-Amz-Signature=" in url.query
    assert str(reporter) in first  # the key embeds the uploader, but no field names them


async def test_nearby_without_photo_and_without_match(world: Any) -> None:
    await world.ticket(uuid4(), distance_m=12.34)
    match = (await nearby(world)).json()["match"]
    assert match["distance_m"] == 12.3
    assert match["photo_url"] is None
    assert (await nearby(world, category_id=2)).json() == {"match": None}
    await world.sql("TRUNCATE civic.tickets CASCADE")
    assert (await nearby(world)).json() == {"match": None}


async def test_nearby_uses_the_30_m_boundary(world: Any) -> None:
    await world.ticket(uuid4(), distance_m=31)
    assert (await nearby(world)).json() == {"match": None}
    ticket = await world.ticket(uuid4(), distance_m=29)
    assert (await nearby(world)).json()["match"]["ticket_id"] == str(ticket)


@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"lat": 40.0}, "lat"),
        ({"lng": 20.0}, "lng"),
        ({"lat": 95.0}, "lat"),
        ({"category_id": 99}, "category_id"),
        ({"category_id": 0}, "category_id"),
        ({"lat": "abc"}, "lat"),
    ],
)
async def test_nearby_validation(world: Any, params: dict[str, Any], field: str) -> None:
    problem = assert_problem(await nearby(world, **params), 422, "VALIDATION_FAILED")
    assert problem["errors"][0]["field"] == field


async def test_nearby_guards(world: Any) -> None:
    assert_problem(await nearby(world, world.auth(kyc="PENDING")), 403, "KYC_REQUIRED")
    assert_problem(await nearby(world, world.auth("WORKER")), 403, "AUTH_ROLE_FORBIDDEN")
    assert_problem(await nearby(world, world.auth("MANAGER")), 403, "AUTH_ROLE_FORBIDDEN")
    resp = await world.client.get(NEARBY, params={"lat": 30, "lng": 31, "category_id": 1})
    assert_problem(resp, 401, "AUTH_REQUIRED")


async def test_literal_ticket_paths_are_not_shadowed(world: Any) -> None:
    sub = uuid4()
    assert (
        await world.client.get(f"{TICKETS}/mine", headers=world.auth(sub=sub))
    ).status_code == 200
    assert (await nearby(world)).status_code == 200
    missing = await world.client.get(f"{TICKETS}/{uuid4()}", headers=world.auth(sub=sub))
    assert_problem(missing, 404, "TICKET_NOT_FOUND")
