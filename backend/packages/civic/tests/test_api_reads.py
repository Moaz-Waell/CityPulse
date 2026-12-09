"""P3-01 R8/R9: ``GET /tickets/mine``, ``GET /tickets/{id}`` (visibility), ``GET /tickets``.

P5-01 R10b: ``GET /tickets/{id}`` carries ``work_order`` (ACTIVE, else the latest, else null).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest

from civic.main import API_PREFIX

TICKETS = f"{API_PREFIX}/tickets"
MINE = f"{API_PREFIX}/tickets/mine"
T0 = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)
# Points inside the seeded zones / outside every zone (lat, lng).
ZAMALEK = (30.0626, 31.2197)
FAR = (31.2001, 29.9187)  # Alexandria


def assert_problem(resp: Any, status: int, code: str) -> dict[str, Any]:
    assert resp.status_code == status, resp.text
    assert resp.headers["content-type"] == "application/problem+json"
    body: dict[str, Any] = resp.json()
    assert body["code"] == code
    return body


async def pages(world: Any, url: str, headers: dict[str, str], **params: Any) -> list[list[str]]:
    """Follow next_cursor to the end; return the ids of every page."""
    out: list[list[str]] = []
    cursor = None
    while True:
        query = {**params, **({"cursor": cursor} if cursor else {})}
        resp = await world.client.get(url, params=query, headers=headers)
        assert resp.status_code == 200, resp.text
        body = resp.json()
        out.append([i["id"] for i in body["items"]])
        cursor = body["next_cursor"]
        if cursor is None:
            return out


# ---------------------------------------------------------------- /tickets/mine
async def test_mine_lists_reported_and_upvoted_tickets_newest_first(world: Any) -> None:
    me, other = uuid4(), uuid4()
    reported = await world.ticket(me, created_at=T0, landmark="By the kiosk")
    upvoted = await world.ticket(other, created_at=T0 + timedelta(hours=1), upvotes=1)
    await world.subscribe(upvoted, me)
    await world.ticket(other, created_at=T0 + timedelta(hours=2))  # not mine

    resp = await world.client.get(MINE, headers=world.auth(sub=me))
    assert resp.status_code == 200
    body = resp.json()
    assert body["next_cursor"] is None
    assert [(i["id"], i["source"]) for i in body["items"]] == [
        (str(upvoted), "UPVOTE"),
        (str(reported), "REPORTER"),
    ]
    item = body["items"][1]
    assert set(item) == {
        "id",
        "category_id",
        "status",
        "location",
        "landmark_text",
        "upvote_count",
        "source",
        "created_at",
        "updated_at",
    }
    assert item["location"] == pytest.approx({"lat": 30.0444, "lng": 31.2357})
    assert item["landmark_text"] == "By the kiosk"
    assert item["created_at"] == "2026-12-01T08:00:00Z"


async def test_mine_cursor_round_trip(world: Any) -> None:
    me = uuid4()
    ids = [str(await world.ticket(me, created_at=T0 + timedelta(minutes=i))) for i in range(5)]
    # Same created_at: the id breaks the tie, so nothing is skipped or repeated.
    ids += [str(await world.ticket(me, created_at=T0 + timedelta(minutes=9))) for _ in range(2)]
    got = await pages(world, MINE, world.auth(sub=me), limit=2)
    assert [len(p) for p in got] == [2, 2, 2, 1]
    flat = [i for p in got for i in p]
    assert sorted(flat) == sorted(ids)
    assert len(set(flat)) == len(ids)
    assert flat[2:] == list(reversed(ids[:5]))


async def test_mine_validation_and_guards(world: Any) -> None:
    me = uuid4()
    cases = [
        ({"cursor": "garbage!"}, "cursor"),
        ({"cursor": "MjAyNnx4"}, "cursor"),  # base64 of "2026|x"
        ({"limit": 0}, "limit"),
        ({"limit": 101}, "limit"),
    ]
    for params, field in cases:
        resp = await world.client.get(MINE, params=params, headers=world.auth(sub=me))
        problem = assert_problem(resp, 422, "VALIDATION_FAILED")
        assert problem["errors"][0]["field"] == field
    assert_problem(await world.client.get(MINE), 401, "AUTH_REQUIRED")
    for role in ("WORKER", "DISPATCHER", "MANAGER"):
        resp = await world.client.get(MINE, headers=world.auth(role))
        assert_problem(resp, 403, "AUTH_ROLE_FORBIDDEN")


# ---------------------------------------------------------------- /tickets/{id}
async def detailed_ticket(world: Any, reporter: UUID) -> UUID:
    ticket = await world.ticket(reporter, created_at=T0, zone_id=1, upvotes=1)
    await world.history(ticket, "SUBMITTED", "TRIAGED", "DISPATCHER", T0 + timedelta(hours=2))
    await world.history(ticket, "TRIAGED", "ASSIGNED", "DISPATCHER", T0 + timedelta(hours=1))
    await world.photo(ticket, reporter, created_at=T0 + timedelta(seconds=2))
    await world.photo(ticket, reporter, created_at=T0 + timedelta(seconds=1))
    return ticket


async def test_detail_for_the_reporter(world: Any) -> None:
    reporter = uuid4()
    ticket = await detailed_ticket(world, reporter)
    resp = await world.client.get(f"{TICKETS}/{ticket}", headers=world.auth(sub=reporter))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["id"] == str(ticket)
    assert body["source"] == "REPORTER"
    assert body["severity"] == "MEDIUM"
    assert body["zone_id"] == 1
    assert body["resolved_at"] is None
    assert body["closed_at"] is None
    assert [(h["from_status"], h["to_status"]) for h in body["history"]] == [
        (None, "SUBMITTED"),
        ("TRIAGED", "ASSIGNED"),
        ("SUBMITTED", "TRIAGED"),
    ]  # ordered by changed_at, not by insertion
    assert set(body["history"][0]) == {
        "from_status",
        "to_status",
        "actor_role",
        "reason",
        "changed_at",
    }
    photos = body["photos"]
    assert [p["created_at"] for p in photos] == ["2026-12-01T08:00:01Z", "2026-12-01T08:00:02Z"]
    for photo in photos:
        assert set(photo) == {"id", "media_type", "url", "expires_at", "captured_at", "created_at"}
        assert photo["media_type"] == "INITIAL"
        assert "/media/civic-media/uploads/" in photo["url"]
        assert "X-Amz-Signature=" in photo["url"]
    assert "reporter_id" not in body
    assert body["work_order"] is None  # P5-01 R10b: no work order yet


async def test_visibility(world: Any) -> None:
    reporter, upvoter, crew_worker, other_worker = uuid4(), uuid4(), uuid4(), uuid4()
    ticket = await detailed_ticket(world, reporter)
    await world.subscribe(ticket, upvoter)
    await world.crew_member(crew_worker, crew_id=1)
    await world.crew_member(other_worker, crew_id=2)
    await world.work_order(ticket, crew_id=1, status="COMPLETED")  # any work order of the crew
    url = f"{TICKETS}/{ticket}"

    async def view(headers: dict[str, str]) -> Any:
        return await world.client.get(url, headers=headers)

    seen = {
        "upvoter": await view(world.auth(sub=upvoter)),
        "dispatcher": await view(world.auth("DISPATCHER")),
        "manager": await view(world.auth("MANAGER")),
        "crew worker": await view(world.auth("WORKER", sub=crew_worker)),
    }
    for who, resp in seen.items():
        assert resp.status_code == 200, who
        assert str(reporter) not in resp.text.replace(f"uploads/{reporter}/", ""), who
        assert "+20" not in resp.text, who
    assert seen["upvoter"].json()["source"] == "UPVOTE"
    assert seen["dispatcher"].json()["source"] is None
    assert seen["crew worker"].json()["source"] is None
    for who, resp in seen.items():  # P5-01 R10b: every viewer sees the work order
        work_order = resp.json()["work_order"]
        assert set(work_order) == {"id", "crew_id", "status", "assigned_at", "completed_at"}, who
        assert (work_order["crew_id"], work_order["status"]) == (1, "COMPLETED"), who

    for headers in (
        world.auth(),  # a stranger citizen
        world.auth(kyc="UNVERIFIED"),
        world.auth("WORKER", sub=other_worker),
        world.auth("WORKER"),
    ):
        assert_problem(await view(headers), 404, "TICKET_NOT_FOUND")
    unknown = await world.client.get(f"{TICKETS}/{uuid4()}", headers=world.auth("MANAGER"))
    assert_problem(unknown, 404, "TICKET_NOT_FOUND")
    assert_problem(await world.client.get(url), 401, "AUTH_REQUIRED")
    bad = await world.client.get(f"{TICKETS}/not-a-uuid", headers=world.auth("MANAGER"))
    assert_problem(bad, 422, "VALIDATION_FAILED")


async def test_detail_work_order_prefers_active_then_latest(world: Any) -> None:
    """P5-01 R10b: the ACTIVE work order wins over a later one; else the latest by assigned_at."""
    ticket = await world.ticket(uuid4(), status="ASSIGNED")
    url = f"{TICKETS}/{ticket}"
    staff = world.auth("MANAGER")
    await world.sql(
        "INSERT INTO civic.work_orders (ticket_id, crew_id, assigned_by, status, assigned_at)"
        " VALUES (:t, 2, gen_random_uuid(), 'ACTIVE', now() - interval '2 hours'),"
        "        (:t, 3, gen_random_uuid(), 'CANCELLED', now() - interval '1 hour')",
        {"t": ticket},
    )
    body = (await world.client.get(url, headers=staff)).json()
    assert (body["work_order"]["crew_id"], body["work_order"]["status"]) == (2, "ACTIVE")
    assert "assigned_by" not in body["work_order"]
    await world.sql(
        "UPDATE civic.work_orders SET status = 'CANCELLED' WHERE ticket_id = :t", {"t": ticket}
    )
    body = (await world.client.get(url, headers=staff)).json()
    assert (body["work_order"]["crew_id"], body["work_order"]["status"]) == (3, "CANCELLED")


# ---------------------------------------------------------------- GET /tickets (staff)
async def test_staff_list_filters(world: Any) -> None:
    a = await world.ticket(uuid4(), created_at=T0, zone_id=1)
    b = await world.ticket(
        uuid4(), created_at=T0 + timedelta(hours=1), status="TRIAGED", category_id=2
    )
    c = await world.ticket(uuid4(), created_at=T0 + timedelta(hours=2), at=ZAMALEK, zone_id=2)
    d = await world.ticket(uuid4(), created_at=T0 + timedelta(hours=3), at=FAR, status="REJECTED")
    headers = world.auth("DISPATCHER")

    async def ids(**params: Any) -> list[str]:
        resp = await world.client.get(TICKETS, params=params, headers=headers)
        assert resp.status_code == 200, resp.text
        return [i["id"] for i in resp.json()["items"]]

    assert await ids() == [str(d), str(c), str(b), str(a)]  # newest first
    assert await ids(status="TRIAGED") == [str(b)]
    assert await ids(status=["SUBMITTED", "REJECTED"]) == [str(d), str(c), str(a)]
    assert await ids(category_id=2) == [str(b)]
    assert await ids(zone_id=2) == [str(c)]
    assert await ids(bbox="31.20,30.03,31.25,30.07") == [str(c), str(b), str(a)]
    assert await ids(bbox="29.8,31.1,30.0,31.3") == [str(d)]
    assert await ids(bbox="31.20,30.03,31.25,30.07", status="SUBMITTED", zone_id=1) == [str(a)]

    resp = await world.client.get(TICKETS, headers=world.auth("MANAGER"))
    item = resp.json()["items"][0]
    assert set(item) == {
        "id",
        "category_id",
        "status",
        "severity",
        "location",
        "landmark_text",
        "upvote_count",
        "zone_id",
        "created_at",
        "updated_at",
    }
    assert item["location"] == pytest.approx({"lat": FAR[0], "lng": FAR[1]})


async def test_staff_list_cursor_round_trip(world: Any) -> None:
    ids = [str(await world.ticket(uuid4(), created_at=T0 + timedelta(minutes=i))) for i in range(5)]
    got = await pages(world, TICKETS, world.auth("MANAGER"), limit=2)
    assert got == [[ids[4], ids[3]], [ids[2], ids[1]], [ids[0]]]
    filtered = await pages(world, TICKETS, world.auth("MANAGER"), limit=1, status="SUBMITTED")
    assert [i for p in filtered for i in p] == list(reversed(ids))


@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"bbox": "1,2,3"}, "bbox"),
        ({"bbox": "a,b,c,d"}, "bbox"),
        ({"bbox": "31.3,30.0,31.2,30.1"}, "bbox"),  # min > max
        ({"bbox": "31.2,30.0,31.3,nan"}, "bbox"),
        ({"bbox": "190,0,191,1"}, "bbox"),
        ({"cursor": "%%%"}, "cursor"),
        ({"status": "OPEN"}, "status.0"),
        ({"limit": 500}, "limit"),
        ({"zone_id": 0}, "zone_id"),
    ],
)
async def test_staff_list_validation(world: Any, params: dict[str, Any], field: str) -> None:
    resp = await world.client.get(TICKETS, params=params, headers=world.auth("DISPATCHER"))
    problem = assert_problem(resp, 422, "VALIDATION_FAILED")
    assert problem["errors"][0]["field"] == field


@pytest.mark.parametrize("role", ["CITIZEN", "WORKER"])
async def test_staff_list_is_for_staff(world: Any, role: str) -> None:
    resp = await world.client.get(TICKETS, headers=world.auth(role))
    assert_problem(resp, 403, "AUTH_ROLE_FORBIDDEN")
    assert_problem(await world.client.get(TICKETS), 401, "AUTH_REQUIRED")
