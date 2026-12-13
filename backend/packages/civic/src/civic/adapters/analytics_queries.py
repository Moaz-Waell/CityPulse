"""FR-14 analytics queries (P6-01, architecture.md §21.2).

Each query runs in its own read transaction that starts with ``SET LOCAL statement_timeout``
(5 s; ``SET`` takes no bind parameter, so the validated integer is formatted in). A statement
timeout (SQLSTATE 57014), an administrator shutdown (57P0x), a connection error (class 08) or a
socket error becomes :class:`AnalyticsUnavailableError` (the API answers ``503
SERVICE_UNAVAILABLE``). Any other database error is a bug and propagates (``500``).

* Heatmap without a window: ``civic.mv_defect_heatmap`` (refreshed every 5 min by the worker).
* Heatmap with a window: ``civic.tickets`` live, with the view's open statuses and its
  ``ST_SnapToGrid(location::geometry, 0.002)`` grid, ``created_at`` in ``[from, to)``.
* Response times: ``civic.mv_response_times``, ``percentile_cont`` per group and overall in one
  statement (``GROUPING SETS``), rounded to 1 decimal.
* Crew ratings: ``civic.ratings`` joined to ``civic.work_orders``, averages rounded to 2 decimals.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from civic.domain.analytics import (
    AnalyticsUnavailableError,
    BBox,
    CrewRatings,
    GroupBy,
    HeatCell,
    RatingRow,
    RatingStats,
    ResponseTimes,
    TimeRow,
    TimeStats,
    Window,
)

STATEMENT_TIMEOUT_MS = 5_000
_UNAVAILABLE_STATES = {"57014", "57P01", "57P02", "57P03"}

_BBOX_FILTER = "ST_Intersects(cell, ST_MakeEnvelope(:min_lng, :min_lat, :max_lng, :max_lat, 4326))"

# Fixed SQL fragments only: nothing below is built from request text.
_HEATMAP_VIEW = """
SELECT ST_X(cell) AS lng, ST_Y(cell) AS lat, sum(open_count)::integer AS open_count
FROM civic.mv_defect_heatmap
WHERE {where}
GROUP BY cell
ORDER BY open_count DESC, lng, lat
LIMIT :limit
"""
# The view's 8 open states and grid (migration 0001, ``MV_DEFECT_HEATMAP``).
_HEATMAP_LIVE = """
SELECT ST_X(cell) AS lng, ST_Y(cell) AS lat, count(*)::integer AS open_count
FROM (
    SELECT t.category_id,
           ST_SnapToGrid(t.location::geometry, 0.002)::geometry(Point, 4326) AS cell
    FROM civic.tickets AS t
    WHERE t.status IN ('SUBMITTED', 'TRIAGED', 'ASSIGNED', 'EN_ROUTE', 'IN_PROGRESS',
                       'RESOLVED', 'DISPUTED_ESCALATED', 'REOPENED')
      AND t.created_at >= :start AND t.created_at < :end
) AS s
WHERE {where}
GROUP BY cell
ORDER BY open_count DESC, lng, lat
LIMIT :limit
"""

_GROUP_COLUMN = {GroupBy.CREW: "crew_id", GroupBy.CATEGORY: "category_id"}
_RESPONSE_TIMES = """
SELECT {col} AS grp,
       GROUPING({col}) AS is_total,
       round((percentile_cont(0.5) WITHIN GROUP (ORDER BY minutes_to_resolve))::numeric, 1)
           AS p50_minutes,
       round((percentile_cont(0.9) WITHIN GROUP (ORDER BY minutes_to_resolve))::numeric, 1)
           AS p90_minutes,
       count(*)::integer AS n
FROM civic.mv_response_times
WHERE resolved_at >= :start AND resolved_at < :end
GROUP BY GROUPING SETS (({col}), ())
ORDER BY is_total, grp
"""
CREW_RATINGS_SQL = text(
    """
    SELECT w.crew_id AS grp,
           GROUPING(w.crew_id) AS is_total,
           round(avg(r.speed_rating), 2) AS avg_speed,
           round(avg(r.quality_rating), 2) AS avg_quality,
           count(*)::integer AS n
    FROM civic.ratings AS r
    JOIN civic.work_orders AS w ON w.id = r.work_order_id
    WHERE r.created_at >= :start AND r.created_at < :end
    GROUP BY GROUPING SETS ((w.crew_id), ())
    ORDER BY is_total, grp
    """
)


def _unavailable(exc: BaseException) -> bool:
    if isinstance(exc, OSError | TimeoutError):
        return True
    if isinstance(exc, DBAPIError):
        if exc.connection_invalidated:
            return True
        orig = exc.orig
        state = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
        if state is None:  # asyncpg wraps its exception one level deeper
            inner = getattr(orig, "__cause__", None)
            state = getattr(inner, "sqlstate", None)
        if isinstance(state, str) and (state in _UNAVAILABLE_STATES or state.startswith("08")):
            return True
        return isinstance(getattr(orig, "__cause__", None), OSError | TimeoutError)
    return False


def _where(category_id: int | None, bbox: BBox | None) -> tuple[str, dict[str, Any]]:
    clauses: list[str] = ["true"]
    params: dict[str, Any] = {}
    if category_id is not None:
        clauses.append("category_id = :category_id")
        params["category_id"] = category_id
    if bbox is not None:
        clauses.append(_BBOX_FILTER)
        params.update(
            min_lng=bbox.min_lng, min_lat=bbox.min_lat, max_lng=bbox.max_lng, max_lat=bbox.max_lat
        )
    return " AND ".join(clauses), params


class SqlAnalyticsReader:
    """:class:`civic.domain.analytics.AnalyticsReader` on the civic engine (``civic_svc``)."""

    def __init__(self, engine: AsyncEngine, *, timeout_ms: int = STATEMENT_TIMEOUT_MS) -> None:
        self._engine = engine
        self._timeout_ms = int(timeout_ms)

    @asynccontextmanager
    async def _read(self) -> AsyncIterator[AsyncConnection]:
        try:
            async with self._engine.begin() as conn:
                await conn.execute(text(f"SET LOCAL statement_timeout = '{self._timeout_ms}ms'"))
                yield conn
        except (DBAPIError, OSError, TimeoutError) as exc:
            if _unavailable(exc):
                raise AnalyticsUnavailableError(type(exc).__name__) from None
            raise

    async def _cells(
        self, sql: str, category_id: int | None, bbox: BBox | None, params: dict[str, Any]
    ) -> list[HeatCell]:
        where, filters = _where(category_id, bbox)
        async with self._read() as conn:
            rows = (await conn.execute(text(sql.format(where=where)), {**params, **filters})).all()
        return [
            HeatCell(lng=r.lng, lat=r.lat, category_id=category_id, open_count=r.open_count)
            for r in rows
        ]

    async def heatmap_view(
        self, *, category_id: int | None, bbox: BBox | None, limit: int
    ) -> list[HeatCell]:
        return await self._cells(_HEATMAP_VIEW, category_id, bbox, {"limit": limit})

    async def heatmap_live(
        self, *, category_id: int | None, bbox: BBox | None, window: Window, limit: int
    ) -> list[HeatCell]:
        params = {"limit": limit, "start": window.start, "end": window.end}
        return await self._cells(_HEATMAP_LIVE, category_id, bbox, params)

    async def response_times(self, *, group_by: GroupBy, window: Window) -> ResponseTimes:
        sql = text(_RESPONSE_TIMES.format(col=_GROUP_COLUMN[group_by]))
        async with self._read() as conn:
            rows = (await conn.execute(sql, {"start": window.start, "end": window.end})).all()
        groups = [
            TimeRow(
                group=r.grp,
                p50_minutes=float(r.p50_minutes),
                p90_minutes=float(r.p90_minutes),
                count=r.n,
            )
            for r in rows
            if not r.is_total
        ]
        total = next((r for r in rows if r.is_total), None)
        overall = (
            None
            if total is None or total.n == 0
            else TimeStats(
                p50_minutes=float(total.p50_minutes),
                p90_minutes=float(total.p90_minutes),
                count=total.n,
            )
        )
        return ResponseTimes(rows=groups, overall=overall)

    async def crew_ratings(self, *, window: Window) -> CrewRatings:
        async with self._read() as conn:
            params = {"start": window.start, "end": window.end}
            rows = (await conn.execute(CREW_RATINGS_SQL, params)).all()
        groups = [
            RatingRow(
                crew_id=r.grp,
                avg_speed=float(r.avg_speed),
                avg_quality=float(r.avg_quality),
                count=r.n,
            )
            for r in rows
            if not r.is_total
        ]
        total = next((r for r in rows if r.is_total), None)
        overall = (
            None
            if total is None or total.n == 0
            else RatingStats(
                avg_speed=float(total.avg_speed),
                avg_quality=float(total.avg_quality),
                count=total.n,
            )
        )
        return CrewRatings(rows=groups, overall=overall)


__all__ = ["STATEMENT_TIMEOUT_MS", "SqlAnalyticsReader"]
