"""Read SQL for tickets, zones and media access checks (architecture.md §17 "Read shapes").

One query per page (no N+1); keyset pagination on ``(created_at, id)`` newest first; coordinates
read with ``ST_Y``/``ST_X`` of the geometry cast. ``reporter_id`` is never selected for a reader
response: it is only compared in :meth:`SqlTicketQueries.is_reporter`.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from civic.domain.categories import Zone
from civic.domain.geo import LatLng
from civic.domain.ticket_reads import (
    CursorKey,
    HistoryRow,
    PhotoRow,
    TicketFilter,
    TicketRow,
    ViewScope,
    WorkOrderRef,
)
from civic.domain.tickets import MediaType

_COLUMNS = """
    t.id, t.category_id, t.status::text AS status, t.severity::text AS severity,
    ST_Y(t.location::geometry) AS lat, ST_X(t.location::geometry) AS lng,
    t.landmark_text, t.upvote_count, t.zone_id, t.created_at, t.updated_at,
    t.resolved_at, t.closed_at
"""
_AFTER = "(t.created_at, t.id) < (:after_at, :after_id)"

MINE_SQL = f"""
    SELECT {_COLUMNS}, s.source::text AS source
    FROM civic.tickets t
    JOIN civic.ticket_subscribers s ON s.ticket_id = t.id AND s.user_id = :user_id
    WHERE {{after}}
    ORDER BY t.created_at DESC, t.id DESC
    LIMIT :limit
"""  # noqa: S608 - fixed fragments only, every value is bound

GET_SQL = {
    ViewScope.ALL: f"""
        SELECT {_COLUMNS}, NULL::text AS source
        FROM civic.tickets t
        WHERE t.id = :ticket_id
    """,  # noqa: S608
    ViewScope.SUBSCRIBER: f"""
        SELECT {_COLUMNS}, s.source::text AS source
        FROM civic.tickets t
        JOIN civic.ticket_subscribers s ON s.ticket_id = t.id AND s.user_id = :user_id
        WHERE t.id = :ticket_id
    """,  # noqa: S608
    ViewScope.CREW: f"""
        SELECT {_COLUMNS}, NULL::text AS source
        FROM civic.tickets t
        WHERE t.id = :ticket_id
          AND EXISTS (
            SELECT 1
            FROM civic.work_orders w
            JOIN civic.crew_members m ON m.crew_id = w.crew_id
            WHERE w.ticket_id = t.id AND m.user_id = :user_id
          )
    """,  # noqa: S608
}

HISTORY_SQL = text(
    """
    SELECT from_status::text AS from_status, to_status::text AS to_status, actor_role, reason,
           changed_at
    FROM civic.ticket_status_history
    WHERE ticket_id = :ticket_id
    ORDER BY changed_at, id
    """
)
PHOTOS_SQL = text(
    """
    SELECT id, media_type::text AS media_type, storage_key, captured_at, created_at
    FROM civic.ticket_media
    WHERE ticket_id = :ticket_id
    ORDER BY created_at, id
    """
)
FIRST_INITIAL_SQL = text(
    """
    SELECT storage_key
    FROM civic.ticket_media
    WHERE ticket_id = :ticket_id AND media_type = CAST(:media_type AS civic.media_type)
    ORDER BY created_at, id
    LIMIT 1
    """
)
IS_REPORTER_SQL = text(
    "SELECT EXISTS (SELECT 1 FROM civic.tickets WHERE id = :ticket_id AND reporter_id = :user_id)"
)
IN_ACTIVE_CREW_SQL = text(
    """
    SELECT EXISTS (
      SELECT 1
      FROM civic.work_orders w
      JOIN civic.crew_members m ON m.crew_id = w.crew_id
      WHERE w.ticket_id = :ticket_id AND w.status = 'ACTIVE' AND m.user_id = :user_id
    )
    """
)
CURRENT_WORK_ORDER_SQL = text(
    """
    SELECT id, crew_id, status::text AS status, assigned_at, completed_at
    FROM civic.work_orders
    WHERE ticket_id = :ticket_id
    ORDER BY (status = 'ACTIVE') DESC, assigned_at DESC, id DESC
    LIMIT 1
    """
)
ZONES_SQL = text(
    "SELECT id, name, is_active, ST_AsGeoJSON(boundary) AS boundary FROM civic.zones ORDER BY id"
)


def _row(r: Any) -> TicketRow:
    return TicketRow(
        id=r.id,
        category_id=r.category_id,
        status=r.status,
        severity=r.severity,
        location=LatLng(lat=float(r.lat), lng=float(r.lng)),
        landmark_text=r.landmark_text,
        upvote_count=r.upvote_count,
        zone_id=r.zone_id,
        created_at=r.created_at,
        updated_at=r.updated_at,
        resolved_at=r.resolved_at,
        closed_at=r.closed_at,
        source=r.source,
    )


def _after(params: dict[str, Any], after: CursorKey | None) -> str:
    if after is None:
        return "TRUE"
    params["after_at"] = after.created_at
    params["after_id"] = after.id
    return _AFTER


class SqlTicketQueries:
    """Implements ``TicketReader``, ``ZoneReader`` and ``TicketAccess`` on ``civic_svc``."""

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def _all(self, sql: Any, params: dict[str, Any]) -> list[Any]:
        async with self._engine.connect() as conn:
            return list((await conn.execute(sql, params)).all())

    async def _scalar(self, sql: Any, params: dict[str, Any]) -> Any:
        async with self._engine.connect() as conn:
            return (await conn.execute(sql, params)).scalar()

    # ------------------------------------------------------------ TicketReader
    async def list_mine(
        self, user_id: UUID, *, limit: int, after: CursorKey | None
    ) -> list[TicketRow]:
        params: dict[str, Any] = {"user_id": user_id, "limit": limit}
        sql = text(MINE_SQL.format(after=_after(params, after)))
        return [_row(r) for r in await self._all(sql, params)]

    async def list_all(
        self, filters: TicketFilter, *, limit: int, after: CursorKey | None
    ) -> list[TicketRow]:
        params: dict[str, Any] = {"limit": limit}
        where = [_after(params, after)]
        if filters.statuses:
            where.append("t.status = ANY(CAST(:statuses AS civic.ticket_status[]))")
            params["statuses"] = [s.value for s in filters.statuses]
        if filters.zone_id is not None:
            where.append("t.zone_id = :zone_id")
            params["zone_id"] = filters.zone_id
        if filters.category_id is not None:
            where.append("t.category_id = :category_id")
            params["category_id"] = filters.category_id
        if filters.bbox is not None:
            where.append(
                "ST_Intersects(t.location, "
                "ST_MakeEnvelope(:min_lng, :min_lat, :max_lng, :max_lat, 4326)::geography)"
            )
            box = filters.bbox
            params |= {
                "min_lng": box.min_lng,
                "min_lat": box.min_lat,
                "max_lng": box.max_lng,
                "max_lat": box.max_lat,
            }
        sql = text(
            f"""
            SELECT {_COLUMNS}, NULL::text AS source
            FROM civic.tickets t
            WHERE {" AND ".join(where)}
            ORDER BY t.created_at DESC, t.id DESC
            LIMIT :limit
            """  # noqa: S608 - fixed fragments only, every value is bound
        )
        return [_row(r) for r in await self._all(sql, params)]

    async def get(self, ticket_id: UUID, *, scope: ViewScope, user_id: UUID) -> TicketRow | None:
        params: dict[str, Any] = {"ticket_id": ticket_id}
        if scope is not ViewScope.ALL:
            params["user_id"] = user_id
        rows = await self._all(text(GET_SQL[scope]), params)
        return _row(rows[0]) if rows else None

    async def history(self, ticket_id: UUID) -> list[HistoryRow]:
        return [
            HistoryRow(
                from_status=r.from_status,
                to_status=r.to_status,
                actor_role=r.actor_role,
                reason=r.reason,
                changed_at=r.changed_at,
            )
            for r in await self._all(HISTORY_SQL, {"ticket_id": ticket_id})
        ]

    async def photos(self, ticket_id: UUID) -> list[PhotoRow]:
        return [
            PhotoRow(
                id=r.id,
                media_type=r.media_type,
                storage_key=r.storage_key,
                captured_at=r.captured_at,
                created_at=r.created_at,
            )
            for r in await self._all(PHOTOS_SQL, {"ticket_id": ticket_id})
        ]

    async def earliest_initial_photo(self, ticket_id: UUID) -> str | None:
        key = await self._scalar(
            FIRST_INITIAL_SQL, {"ticket_id": ticket_id, "media_type": MediaType.INITIAL.value}
        )
        return None if key is None else str(key)

    async def current_work_order(self, ticket_id: UUID) -> WorkOrderRef | None:
        rows = await self._all(CURRENT_WORK_ORDER_SQL, {"ticket_id": ticket_id})
        if not rows:
            return None
        r = rows[0]
        return WorkOrderRef(
            id=r.id,
            crew_id=r.crew_id,
            status=r.status,
            assigned_at=r.assigned_at,
            completed_at=r.completed_at,
        )

    # ------------------------------------------------------------ TicketAccess
    async def is_reporter(self, ticket_id: UUID, user_id: UUID) -> bool:
        return bool(
            await self._scalar(IS_REPORTER_SQL, {"ticket_id": ticket_id, "user_id": user_id})
        )

    async def in_active_crew(self, ticket_id: UUID, user_id: UUID) -> bool:
        return bool(
            await self._scalar(IN_ACTIVE_CREW_SQL, {"ticket_id": ticket_id, "user_id": user_id})
        )

    # ------------------------------------------------------------ ZoneReader
    async def list_zones(self) -> list[Zone]:
        return [
            Zone(id=r.id, name=r.name, is_active=r.is_active, boundary=json.loads(r.boundary))
            for r in await self._all(ZONES_SQL, {})
        ]
