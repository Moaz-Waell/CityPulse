"""P6-01 R11 (API + PostGIS): FR-14 analytics endpoints (§21.2).

Data is built per test (``world`` truncates tickets, so work orders and ratings go too) and the
materialized views are refreshed explicitly (the worker does it every 5 min in the stack).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import quote
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from civic.adapters.analytics_queries import SqlAnalyticsReader
from civic.api.deps import ANALYTICS_ATTR
from civic.domain.analytics import AnalyticsService
from civic.main import API_PREFIX

HEATMAP = f"{API_PREFIX}/analytics/heatmap"
TIMES = f"{API_PREFIX}/analytics/response-times"
RATINGS = f"{API_PREFIX}/analytics/crew-ratings"
ORIGIN_CELL = [31.236, 30.044]  # ST_SnapToGrid((31.2357, 30.0444), 0.002)


def iso(at: datetime) -> str:
    return quote(at.isoformat().replace("+00:00", "Z"))


def problem(resp: Any, status: int, code: str) -> dict[str, Any]:
    assert resp.status_code == status, resp.text
    assert resp.headers["content-type"] == "application/problem+json"
    body: dict[str, Any] = resp.json()
    assert body["code"] == code
    return body


async def refresh(world: Any) -> None:
    await world.sql("REFRESH MATERIALIZED VIEW civic.mv_defect_heatmap")
    await world.sql("REFRESH MATERIALIZED VIEW civic.mv_response_times")


async def resolved_work_order(
    world: Any, crew_id: int, minutes: float, *, category_id: int = 1, at: datetime | None = None
) -> UUID:
    """A RESOLVED ticket whose work order took ``minutes`` from assignment to RESOLVED."""
    resolved = at or datetime.now(UTC) - timedelta(hours=1)
    assigned = resolved - timedelta(minutes=minutes)
    ticket = await world.ticket(uuid4(), category_id=category_id, status="RESOLVED")
    rows = await world.sql(
        "INSERT INTO civic.work_orders (ticket_id, crew_id, assigned_by, status, assigned_at,"
        " completed_at) VALUES (:t, :c, gen_random_uuid(), 'COMPLETED', :a, :r) RETURNING id",
        {"t": ticket, "c": crew_id, "a": assigned, "r": resolved},
    )
    await world.history(ticket, "IN_PROGRESS", "RESOLVED", "WORKER", resolved)
    work_order: UUID = rows[0].id
    return work_order


async def rate(world: Any, work_order: UUID, speed: int, quality: int, at: datetime) -> None:
    await world.sql(
        "INSERT INTO civic.ratings (work_order_id, rated_by, speed_rating, quality_rating,"
        " created_at) VALUES (:w, gen_random_uuid(), :s, :q, :c)",
        {"w": work_order, "s": speed, "q": quality, "c": at},
    )


# ---------------------------------------------------------------- guards and windows
@pytest.mark.parametrize("url", [HEATMAP, f"{TIMES}?group_by=crew", RATINGS])
async def test_manager_only(world: Any, url: str) -> None:
    problem(await world.client.get(url), 401, "AUTH_REQUIRED")
    for role in ("CITIZEN", "WORKER", "DISPATCHER"):
        problem(await world.client.get(url, headers=world.auth(role)), 403, "AUTH_ROLE_FORBIDDEN")


@pytest.mark.parametrize(
    ("query", "field"),
    [
        ("from=2026-12-01T00:00:00", "from"),  # naive
        ("to=2026-12-01T00:00:00", "to"),
        ("from=2026-12-01T00:00:00Z&to=2026-12-01T00:00:00Z", "from"),
        ("from=2026-08-01T00:00:00Z&to=2026-12-01T00:00:00Z", "from"),  # > 90 days
        ("from=yesterday", "from"),
    ],
)
async def test_window_problems(world: Any, query: str, field: str) -> None:
    for url in (f"{HEATMAP}?{query}", f"{TIMES}?group_by=crew&{query}", f"{RATINGS}?{query}"):
        resp = await world.client.get(url, headers=world.auth("MANAGER"))
        body = problem(resp, 422, "VALIDATION_FAILED")
        assert body["errors"][0]["field"] == field


@pytest.mark.parametrize("query", ["", "?group_by=zone"])
async def test_group_by_required(world: Any, query: str) -> None:
    resp = await world.client.get(f"{TIMES}{query}", headers=world.auth("MANAGER"))
    assert problem(resp, 422, "VALIDATION_FAILED")["errors"][0]["field"] == "group_by"


@pytest.mark.parametrize("bbox", ["1,2,3", "31.3,30,31.2,30.1", "a,b,c,d", "0,0,1,95"])
async def test_bbox_problems(world: Any, bbox: str) -> None:
    resp = await world.client.get(f"{HEATMAP}?bbox={bbox}", headers=world.auth("MANAGER"))
    assert problem(resp, 422, "VALIDATION_FAILED")["errors"][0]["field"] == "bbox"


# ---------------------------------------------------------------- heatmap
async def _heat_data(world: Any) -> None:
    reporter = uuid4()
    await world.ticket(reporter, category_id=1)  # origin cell, category 1
    await world.ticket(reporter, category_id=2)  # origin cell, category 2
    await world.ticket(reporter, category_id=1, distance_m=3000)  # 3 km north
    await world.ticket(reporter, category_id=1, status="CLOSED_VERIFIED")  # not open
    old = datetime.now(UTC) - timedelta(days=10)
    await world.ticket(reporter, category_id=1, distance_m=6000, created_at=old)
    await refresh(world)


async def test_heatmap_view_sums_categories(world: Any) -> None:
    await _heat_data(world)
    resp = await world.client.get(HEATMAP, headers=world.auth("MANAGER"))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert {k: body[k] for k in ("type", "cell_size_deg", "source", "truncated")} == {
        "type": "FeatureCollection",
        "cell_size_deg": 0.002,
        "source": "view",
        "truncated": False,
    }
    assert len(body["features"]) == 3
    first = body["features"][0]
    assert first == {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": ORIGIN_CELL},
        "properties": {"category_id": None, "open_count": 2},
    }
    assert [f["properties"]["open_count"] for f in body["features"]] == [2, 1, 1]

    one = (await world.client.get(f"{HEATMAP}?category_id=2", headers=world.auth("MANAGER"))).json()
    assert [f["properties"] for f in one["features"]] == [{"category_id": 2, "open_count": 1}]
    none = await world.client.get(f"{HEATMAP}?category_id=999", headers=world.auth("MANAGER"))
    assert none.json()["features"] == []


async def test_heatmap_bbox_and_live_window(world: Any) -> None:
    await _heat_data(world)
    headers = world.auth("MANAGER")
    boxed = (await world.client.get(f"{HEATMAP}?bbox=31.2,30.0,31.3,30.05", headers=headers)).json()
    assert [f["geometry"]["coordinates"] for f in boxed["features"]] == [ORIGIN_CELL]

    since = datetime.now(UTC) - timedelta(days=5)
    live = (await world.client.get(f"{HEATMAP}?from={iso(since)}", headers=headers)).json()
    assert live["source"] == "live"
    assert [f["properties"]["open_count"] for f in live["features"]] == [2, 1]  # old one out

    # a ticket reported after the refresh: only the live query sees it
    await world.ticket(uuid4(), category_id=3, distance_m=9000)
    view = (await world.client.get(HEATMAP, headers=headers)).json()
    live = (await world.client.get(f"{HEATMAP}?from={iso(since)}", headers=headers)).json()
    assert (len(view["features"]), len(live["features"])) == (3, 3)


async def test_heatmap_truncated(world: Any, api_db: Any) -> None:
    await _heat_data(world)
    engine = create_async_engine(api_db.url("civic_svc"), poolclass=NullPool)
    setattr(
        world.app.state,
        ANALYTICS_ATTR,
        AnalyticsService(SqlAnalyticsReader(engine), max_features=2),
    )
    try:
        body = (await world.client.get(HEATMAP, headers=world.auth("MANAGER"))).json()
    finally:
        await engine.dispose()
    assert body["truncated"] is True
    assert [f["properties"]["open_count"] for f in body["features"]] == [2, 1]


# ---------------------------------------------------------------- response times
async def test_response_time_percentiles(world: Any) -> None:
    for minutes in (10, 20, 30, 40):
        await resolved_work_order(world, 1, minutes)
    await resolved_work_order(world, 2, 60, category_id=2)
    await resolved_work_order(world, 2, 60, category_id=2)
    # resolved 40 days ago: outside the default 30-day window
    await resolved_work_order(world, 2, 500, at=datetime.now(UTC) - timedelta(days=40))
    await refresh(world)
    headers = world.auth("MANAGER")

    body = (await world.client.get(f"{TIMES}?group_by=crew", headers=headers)).json()
    # crew 1: [10, 20, 30, 40] → p50 25, p90 = 30 + 0.7 * 10; crew 2: [60, 60]
    assert body == {
        "rows": [
            {"group": 1, "p50_minutes": 25.0, "p90_minutes": 37.0, "count": 4},
            {"group": 2, "p50_minutes": 60.0, "p90_minutes": 60.0, "count": 2},
        ],
        # all: [10, 20, 30, 40, 60, 60] → p50 35, p90 = 60
        "overall": {"p50_minutes": 35.0, "p90_minutes": 60.0, "count": 6},
    }
    by_category = (await world.client.get(f"{TIMES}?group_by=category", headers=headers)).json()
    assert [(r["group"], r["count"]) for r in by_category["rows"]] == [(1, 4), (2, 2)]

    empty = datetime.now(UTC) - timedelta(days=80)
    resp = await world.client.get(
        f"{TIMES}?group_by=crew&from={iso(empty)}&to={iso(empty + timedelta(days=20))}",
        headers=headers,
    )
    assert resp.json() == {"rows": [], "overall": None}


# ---------------------------------------------------------------- crew ratings
async def test_crew_ratings(world: Any) -> None:
    hour_ago = datetime.now(UTC) - timedelta(hours=1)
    await rate(world, await resolved_work_order(world, 1, 10), 5, 4, hour_ago)
    await rate(world, await resolved_work_order(world, 1, 10), 4, 3, hour_ago)
    await rate(world, await resolved_work_order(world, 3, 10), 3, 5, hour_ago)
    old = datetime.now(UTC) - timedelta(days=45)
    await rate(world, await resolved_work_order(world, 3, 10), 1, 1, old)
    headers = world.auth("MANAGER")

    body = (await world.client.get(RATINGS, headers=headers)).json()
    assert body == {
        "rows": [
            {"crew_id": 1, "avg_speed": 4.5, "avg_quality": 3.5, "count": 2},
            {"crew_id": 3, "avg_speed": 3.0, "avg_quality": 5.0, "count": 1},
        ],
        "overall": {"avg_speed": 4.0, "avg_quality": 4.0, "count": 3},
    }
    since = old - timedelta(days=1)
    wide = (await world.client.get(f"{RATINGS}?from={iso(since)}", headers=headers)).json()
    assert wide["overall"] == {"avg_speed": 3.25, "avg_quality": 3.25, "count": 4}

    empty = datetime.now(UTC) - timedelta(days=80)
    resp = await world.client.get(
        f"{RATINGS}?from={iso(empty)}&to={iso(empty + timedelta(days=1))}", headers=headers
    )
    assert resp.json() == {"rows": [], "overall": None}


async def test_statement_timeout_is_503(world: Any, api_db: Any) -> None:
    engine = create_async_engine(api_db.url("civic_svc"), poolclass=NullPool)
    setattr(
        world.app.state,
        ANALYTICS_ATTR,
        AnalyticsService(SqlAnalyticsReader(engine, timeout_ms=300)),
    )
    lock = await world.admin.connect()
    try:
        await lock.begin()
        await lock.execute(text("LOCK TABLE civic.ratings IN ACCESS EXCLUSIVE MODE"))
        resp = await world.client.get(RATINGS, headers=world.auth("MANAGER"))
    finally:
        await lock.rollback()
        await lock.close()
        await engine.dispose()
    body = problem(resp, 503, "SERVICE_UNAVAILABLE")
    assert body["retryable"] is True
    assert resp.headers["retry-after"] == "5"


def test_openapi_documents_the_routes(world: Any) -> None:
    paths = world.app.openapi()["paths"]
    for path in ("heatmap", "response-times", "crew-ratings"):
        op = paths[f"/api/civic/analytics/{path}"]["get"]
        assert op["tags"] == ["Admin & Analytics"]
        assert op["summary"]
        assert {c for c in op["responses"] if c.startswith(("4", "5"))} == {
            "401", "403", "422", "503",
        }  # fmt: skip


@pytest.mark.parametrize("category_id", [40_000, 2_147_483_648, 0, -1])
async def test_heatmap_out_of_range_category_is_empty(world: Any, category_id: int) -> None:
    """An id no SMALLINT ``category_id`` can hold is an unknown category: empty, never a 500."""
    headers = world.auth("MANAGER")
    for query in ("", f"&from={iso(datetime.now(UTC) - timedelta(days=1))}"):
        resp = await world.client.get(
            f"{HEATMAP}?category_id={category_id}{query}", headers=headers
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["features"] == []
        assert resp.json()["source"] == ("live" if query else "view")
