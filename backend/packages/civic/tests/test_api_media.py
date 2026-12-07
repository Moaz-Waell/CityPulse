"""P3-01 R3: ``POST /media/upload-urls``: INITIAL, DISPUTE, COMPLETION and every 403 rule."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import pytest

from civic.domain.media import MEDIA_KEY_RE
from civic.main import API_PREFIX

URL = f"{API_PREFIX}/media/upload-urls"


async def post(world: Any, body: dict[str, Any], headers: dict[str, str]) -> Any:
    return await world.client.post(URL, json=body, headers=headers)


def assert_problem(resp: Any, status: int, code: str) -> dict[str, Any]:
    assert resp.status_code == status, resp.text
    assert resp.headers["content-type"] == "application/problem+json"
    body: dict[str, Any] = resp.json()
    assert body["code"] == code
    return body


# ---------------------------------------------------------------- INITIAL
@pytest.mark.parametrize("count", [1, 2, 3])
async def test_initial_urls_for_a_verified_citizen(world: Any, count: int) -> None:
    sub = uuid4()
    before = datetime.now(UTC)
    resp = await post(world, {"media_type": "INITIAL", "count": count}, world.auth(sub=sub))
    assert resp.status_code == 200, resp.text
    items = resp.json()["items"]
    assert len(items) == count
    assert len({i["key"] for i in items}) == count
    for item in items:
        assert MEDIA_KEY_RE.fullmatch(item["key"])
        assert item["key"].startswith(f"uploads/{sub}/")
        assert item["method"] == "PUT"
        assert item["headers"] == {"Content-Type": "image/jpeg"}
        assert item["max_bytes"] == 1_048_576
        url = urlsplit(item["url"])
        assert f"{url.scheme}://{url.netloc}" == "http://localhost:9000"  # public endpoint
        assert url.path == f"/media/civic-media/{item['key']}"
        assert "X-Amz-Signature=" in url.query
        assert "X-Amz-Expires=900" in url.query
        expires = datetime.fromisoformat(item["expires_at"])
        assert before + timedelta(seconds=890) <= expires <= before + timedelta(seconds=905)
        assert item["expires_at"].endswith("Z")


async def test_initial_needs_kyc(world: Any) -> None:
    resp = await post(world, {"media_type": "INITIAL", "count": 1}, world.auth(kyc="PENDING"))
    assert_problem(resp, 403, "KYC_REQUIRED")


@pytest.mark.parametrize(
    ("role", "media_type"),
    [("WORKER", "INITIAL"), ("WORKER", "DISPUTE"), ("CITIZEN", "COMPLETION")],
)
async def test_role_that_cannot_use_the_type(world: Any, role: str, media_type: str) -> None:
    body = {"media_type": media_type, "count": 1, "ticket_id": str(uuid4())}
    resp = await post(world, body, world.auth(role))
    assert_problem(resp, 403, "AUTH_ROLE_FORBIDDEN")


@pytest.mark.parametrize("role", ["DISPATCHER", "MANAGER"])
async def test_staff_cannot_upload(world: Any, role: str) -> None:
    resp = await post(world, {"media_type": "INITIAL", "count": 1}, world.auth(role))
    assert_problem(resp, 403, "AUTH_ROLE_FORBIDDEN")


async def test_needs_a_token(world: Any) -> None:
    resp = await world.client.post(URL, json={"media_type": "INITIAL", "count": 1})
    assert_problem(resp, 401, "AUTH_REQUIRED")


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"media_type": "INITIAL", "count": 0}, "count"),
        ({"media_type": "INITIAL", "count": 4}, "count"),
        ({"media_type": "INITIAL"}, "count"),
        ({"media_type": "AUDIO", "count": 1}, "media_type"),
        ({"media_type": "INITIAL", "count": 1, "extra": 1}, "extra"),
        ({"media_type": "DISPUTE", "count": 1}, "ticket_id"),
    ],
)
async def test_validation(world: Any, body: dict[str, Any], field: str) -> None:
    problem = assert_problem(await post(world, body, world.auth()), 422, "VALIDATION_FAILED")
    assert field in [e["field"] for e in problem["errors"]]


async def test_completion_without_ticket_is_422(world: Any) -> None:
    resp = await post(world, {"media_type": "COMPLETION", "count": 1}, world.auth("WORKER"))
    problem = assert_problem(resp, 422, "VALIDATION_FAILED")
    assert problem["errors"][0]["field"] == "ticket_id"


# ---------------------------------------------------------------- DISPUTE
async def test_dispute_urls_for_the_reporter_only(world: Any) -> None:
    reporter, upvoter = uuid4(), uuid4()
    ticket = await world.ticket(reporter, status="RESOLVED")
    await world.subscribe(ticket, upvoter)
    body = {"media_type": "DISPUTE", "count": 1, "ticket_id": str(ticket)}

    ok = await post(world, body, world.auth(sub=reporter))
    assert ok.status_code == 200, ok.text
    assert ok.json()["items"][0]["key"].startswith(f"uploads/{reporter}/")

    assert_problem(await post(world, body, world.auth(sub=upvoter)), 403, "NOT_TICKET_REPORTER")
    assert_problem(await post(world, body, world.auth()), 403, "NOT_TICKET_REPORTER")
    unknown = {**body, "ticket_id": str(uuid4())}
    assert_problem(await post(world, unknown, world.auth(sub=reporter)), 403, "NOT_TICKET_REPORTER")


# ---------------------------------------------------------------- COMPLETION
async def completion(world: Any, worker: UUID, ticket: UUID) -> Any:
    body = {"media_type": "COMPLETION", "count": 2, "ticket_id": str(ticket)}
    return await post(world, body, world.auth("WORKER", sub=worker))


async def test_completion_urls_for_the_active_crew_only(world: Any) -> None:
    crew_worker, other_worker = uuid4(), uuid4()
    await world.crew_member(crew_worker, crew_id=1)
    await world.crew_member(other_worker, crew_id=2)
    ticket = await world.ticket(uuid4(), status="IN_PROGRESS")
    await world.work_order(ticket, crew_id=1, status="ACTIVE")

    ok = await completion(world, crew_worker, ticket)
    assert ok.status_code == 200, ok.text
    assert len(ok.json()["items"]) == 2
    assert all(i["key"].startswith(f"uploads/{crew_worker}/") for i in ok.json()["items"])

    assert_problem(await completion(world, other_worker, ticket), 403, "NOT_ASSIGNED_CREW")
    assert_problem(await completion(world, uuid4(), ticket), 403, "NOT_ASSIGNED_CREW")
    assert_problem(await completion(world, crew_worker, uuid4()), 403, "NOT_ASSIGNED_CREW")


async def test_completion_needs_an_active_work_order(world: Any) -> None:
    worker = uuid4()
    await world.crew_member(worker, crew_id=1)
    ticket = await world.ticket(uuid4(), status="RESOLVED")
    await world.work_order(ticket, crew_id=1, status="COMPLETED")
    assert_problem(await completion(world, worker, ticket), 403, "NOT_ASSIGNED_CREW")
