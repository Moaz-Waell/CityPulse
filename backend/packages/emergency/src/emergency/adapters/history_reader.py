"""``SqlHistoryReader``: SELECT-only reads of ``citypulse_db.emergency`` (login ``emergency_svc``).

The emergency service never writes PostgreSQL (D4-6); these rows come from the archive consumer
(P4-03). Columns are listed explicitly: ``reporter_phone`` is never selected. The engine is
created on the first query (not at startup), so the service starts while PostgreSQL or its secret
is missing, and ``hide_parameters`` keeps bound values out of errors and logs.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from emergency.domain.alerts import AlertStatus, AlertView, Branch, Priority
from emergency.domain.ports import CallRecord, HistoryEntry, HistoryPage, HistoryQuery

_VIEW_COLUMNS = """
    e.id::text AS id, e.branch::text AS branch, e.sub_type, e.priority::text AS priority,
    e.status::text AS status,
    ST_Y(e.initial_location::geometry) AS lat, ST_X(e.initial_location::geometry) AS lng,
    e.reporter_kyc_status::text AS reporter_kyc_status, e.handled_by::text AS handled_by,
    e.audio_key IS NOT NULL AS audio_available, e.last_event_seq AS seq, e.created_at,
    e.acknowledged_at, e.dispatched_at, e.on_scene_at, e.closed_at
"""

# Only the constant column list is spliced in; every value is a bound parameter.
ALERT_SQL = f"SELECT {_VIEW_COLUMNS} FROM emergency.emergencies e WHERE e.id = CAST(:id AS uuid)"  # noqa: S608
AUDIO_KEY_SQL = "SELECT audio_key FROM emergency.emergencies WHERE id = CAST(:id AS uuid)"
# The reporter's own rows (RECEIVED, CANCELLED) show ``actor_id: null``: the history has no
# actor_role column, and the API never exposes the reporter's id (architect decision on P4-01).
HISTORY_SQL = """
    SELECT h.from_status::text AS from_status, h.to_status::text AS to_status,
           (CASE WHEN h.actor_id = a.reporter_id THEN NULL ELSE h.actor_id END)::text AS actor_id,
           h.changed_at
    FROM emergency.emergency_status_history h
    JOIN emergency.emergencies a ON a.id = h.emergency_id
    WHERE h.emergency_id = CAST(:id AS uuid)
    ORDER BY h.changed_at, h.id
"""
CALLS_SQL = """
    SELECT id::text AS id, status::text AS status, requested_at, answered_at, ended_at,
           duration_sec
    FROM emergency.emergency_calls
    WHERE emergency_id = CAST(:id AS uuid)
    ORDER BY requested_at, id
"""
SEARCH_SQL = """
    SELECT {columns} FROM emergency.emergencies e
    WHERE e.created_at >= :since AND e.created_at < :until {filters}
    ORDER BY e.created_at DESC, e.id DESC
    LIMIT :limit
"""


def view_of(row: Any) -> AlertView:
    return AlertView(
        id=row.id,
        branch=Branch(row.branch),
        sub_type=row.sub_type,
        priority=Priority(row.priority),
        status=AlertStatus(row.status),
        lat=float(row.lat),
        lng=float(row.lng),
        accuracy_m=None,  # not archived (Table 3.17)
        reporter_kyc_status=row.reporter_kyc_status,
        handled_by=row.handled_by,
        audio_available=bool(row.audio_available),
        seq=int(row.seq),
        created_at=row.created_at,
        acknowledged_at=row.acknowledged_at,
        dispatched_at=row.dispatched_at,
        on_scene_at=row.on_scene_at,
        closed_at=row.closed_at,
    )


class SqlHistoryReader:
    """:class:`emergency.domain.ports.HistoryReader` on PostgreSQL."""

    def __init__(
        self,
        url: Callable[[], str] | None = None,
        *,
        engine: AsyncEngine | None = None,
        pool_size: int = 5,
    ) -> None:
        if url is None and engine is None:
            raise ValueError("give a URL factory or an engine")
        self._url = url
        self._engine = engine
        self._owned = engine is None
        self._pool_size = pool_size

    def _db(self) -> AsyncEngine:
        if self._engine is None:
            if self._url is None:  # pragma: no cover - the constructor guarantees one of them
                raise RuntimeError("no database URL")
            self._engine = create_async_engine(
                self._url(), pool_pre_ping=True, pool_size=self._pool_size, hide_parameters=True
            )
        return self._engine

    async def _rows(self, sql: str, params: dict[str, Any]) -> list[Any]:
        async with self._db().connect() as conn:
            result = await conn.execute(text(sql), params)
            return list(result.all())

    async def alert(self, alert_id: str) -> AlertView | None:
        rows = await self._rows(ALERT_SQL, {"id": alert_id})
        return view_of(rows[0]) if rows else None

    async def audio_key(self, alert_id: str) -> str | None:
        rows = await self._rows(AUDIO_KEY_SQL, {"id": alert_id})
        return rows[0].audio_key if rows else None

    async def history(self, alert_id: str) -> list[HistoryEntry]:
        rows = await self._rows(HISTORY_SQL, {"id": alert_id})
        return [
            HistoryEntry(
                from_status=AlertStatus(r.from_status) if r.from_status else None,
                to_status=AlertStatus(r.to_status),
                actor_id=r.actor_id,
                changed_at=r.changed_at,
            )
            for r in rows
        ]

    async def calls(self, alert_id: str) -> list[CallRecord]:
        rows = await self._rows(CALLS_SQL, {"id": alert_id})
        return [
            CallRecord(
                id=r.id,
                status=r.status,
                requested_at=r.requested_at,
                answered_at=r.answered_at,
                ended_at=r.ended_at,
                duration_sec=r.duration_sec,
            )
            for r in rows
        ]

    async def search(self, query: HistoryQuery) -> HistoryPage:
        params: dict[str, Any] = {
            "since": query.since,
            "until": query.until,
            "limit": query.limit + 1,  # one extra row tells whether a next page exists
        }
        filters: list[str] = []
        if query.branch is not None:
            filters.append("AND e.branch::text = :branch")
            params["branch"] = query.branch.value
        if query.status is not None:
            filters.append("AND e.status::text = :status")
            params["status"] = query.status.value
        if query.after is not None:
            filters.append("AND (e.created_at, e.id) < (:after_ts, CAST(:after_id AS uuid))")
            params["after_ts"], params["after_id"] = query.after
        sql = SEARCH_SQL.format(columns=_VIEW_COLUMNS, filters=" ".join(filters))
        rows = await self._rows(sql, params)
        items = [view_of(r) for r in rows[: query.limit]]
        more = len(rows) > query.limit
        last = items[-1] if more and items else None
        return HistoryPage(items, (last.created_at, last.id) if last else None)

    async def aclose(self) -> None:
        if self._owned and self._engine is not None:
            await self._engine.dispose()
