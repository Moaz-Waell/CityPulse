"""PostgreSQL side of the crew work orders (architecture.md §20.1-§20.3).

:class:`SqlAssignmentTx` extends the kernel's :class:`SqlTicketTx` (§20.1 extension rule) with the
work-order statements; wire it with ``SqlUnitOfWork(engine, SqlAssignmentTx)``. The ticket is
always locked first (``SqlTicketTx.lock``), then its work order ``FOR UPDATE``.

Distances are geodesic ``ST_Distance`` on ``geography`` (metres), computed in PostGIS, never in
Python. :class:`SqlWorkOrderQueries` serves ``GET /work-orders/mine`` and ``GET /crews``.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine

from civic.adapters.workflow_repository import SqlTicketTx
from civic.domain.geo import LatLng
from civic.domain.tickets import MediaType, TicketStatus
from civic.domain.work_orders import (
    ActiveWorkOrderConflict,
    Crew,
    Severity,
    WorkOrder,
    WorkOrderItem,
    WorkOrderStatus,
)

ACTIVE_UNIQUE_INDEX = "uq_work_orders_ticket_id_active"
_POINT = "ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography"
_WO = "id, ticket_id, crew_id, status::text AS status, assigned_at, completed_at"

SET_SEVERITY_SQL = text(
    "UPDATE civic.tickets SET severity = CAST(:severity AS civic.ticket_severity),"
    " updated_at = now() WHERE id = :id"
)
CREW_SQL = text(
    "SELECT id, name, zone_id, department_id, is_active FROM civic.crews WHERE id = :id"
)
CREWS_SQL = text("SELECT id, name, zone_id, department_id, is_active FROM civic.crews ORDER BY id")
MEMBERS_SQL = text(
    "SELECT user_id FROM civic.crew_members WHERE crew_id = :crew_id ORDER BY joined_at, user_id"
)
IS_MEMBER_SQL = text(
    "SELECT EXISTS (SELECT 1 FROM civic.crew_members WHERE crew_id = :crew_id"
    " AND user_id = :user_id)"
)
WORK_ORDER_SQL = text(f"SELECT {_WO} FROM civic.work_orders WHERE id = :id")  # noqa: S608
WORK_ORDER_LOCK_SQL = text(
    f"SELECT {_WO} FROM civic.work_orders WHERE id = :id FOR UPDATE"  # noqa: S608
)
ACTIVE_WORK_ORDER_SQL = text(
    f"SELECT {_WO} FROM civic.work_orders"  # noqa: S608
    " WHERE ticket_id = :ticket_id AND status = 'ACTIVE' FOR UPDATE"
)
CANCEL_SQL = text(
    "UPDATE civic.work_orders SET status = 'CANCELLED' WHERE id = :id AND status = 'ACTIVE'"
)
INSERT_WORK_ORDER_SQL = text(
    f"""
    INSERT INTO civic.work_orders (ticket_id, crew_id, assigned_by, status)
    VALUES (:ticket_id, :crew_id, :assigned_by, 'ACTIVE')
    RETURNING {_WO}
    """  # noqa: S608 - column list constant
)
COMPLETE_SQL = text(
    f"""
    UPDATE civic.work_orders SET status = 'COMPLETED', completed_at = now()
    WHERE id = :id AND status = 'ACTIVE'
    RETURNING {_WO}
    """  # noqa: S608 - column list constant
)
DISTANCE_SQL = text(
    f"SELECT ST_Distance(location, {_POINT}) AS d FROM civic.tickets WHERE id = :id"  # noqa: S608
)
INSERT_PHOTO_SQL = text(
    f"""
    INSERT INTO civic.ticket_media (ticket_id, work_order_id, media_type, storage_key,
                                    capture_location, captured_at, uploaded_by)
    VALUES (:ticket_id, :work_order_id, CAST(:media_type AS civic.media_type), :key,
            {_POINT}, :captured_at, :uploaded_by)
    ON CONFLICT (storage_key) DO NOTHING
    RETURNING id
    """  # noqa: S608 - point expression constant
)

_MINE = """
    SELECT w.id, w.ticket_id, w.crew_id, w.status::text AS status, w.assigned_at,
           w.completed_at, t.status::text AS ticket_status, t.category_id,
           t.severity::text AS severity, ST_Y(t.location::geometry) AS lat,
           ST_X(t.location::geometry) AS lng, t.landmark_text, {distance} AS distance_m
    FROM civic.work_orders w
    JOIN civic.tickets t ON t.id = w.ticket_id
    WHERE w.status = 'ACTIVE'
      AND w.crew_id IN (SELECT crew_id FROM civic.crew_members WHERE user_id = :user_id)
    ORDER BY {order}
    LIMIT :limit
"""
MINE_NEAR_SQL = text(
    _MINE.format(
        distance=f"ST_Distance(t.location, {_POINT})",
        order="distance_m ASC, w.assigned_at ASC, w.id ASC",
    )
)
MINE_SQL = text(_MINE.format(distance="NULL::float8", order="w.assigned_at ASC, w.id ASC"))


def _uuid(value: Any) -> UUID:
    return value if isinstance(value, UUID) else UUID(str(value))


def _work_order(r: Any) -> WorkOrder:
    return WorkOrder(
        id=_uuid(r.id),
        ticket_id=_uuid(r.ticket_id),
        crew_id=int(r.crew_id),
        status=WorkOrderStatus(r.status),
        assigned_at=r.assigned_at,
        completed_at=r.completed_at,
    )


def _crew(r: Any) -> Crew:
    return Crew(
        id=int(r.id),
        name=str(r.name),
        zone_id=int(r.zone_id),
        department_id=int(r.department_id),
        is_active=bool(r.is_active),
    )


class SqlAssignmentTx(SqlTicketTx):
    """:class:`civic.domain.work_orders.AssignmentTx` on the kernel transaction's connection."""

    async def set_severity(self, ticket_id: UUID, severity: Severity) -> None:
        await self.conn.execute(SET_SEVERITY_SQL, {"id": ticket_id, "severity": severity.value})

    async def crew(self, crew_id: int) -> Crew | None:
        row = (await self.conn.execute(CREW_SQL, {"id": crew_id})).first()
        return None if row is None else _crew(row)

    async def crew_members(self, crew_id: int) -> list[UUID]:
        rows = (await self.conn.execute(MEMBERS_SQL, {"crew_id": crew_id})).all()
        return [_uuid(r.user_id) for r in rows]

    async def is_crew_member(self, crew_id: int, user_id: UUID) -> bool:
        params = {"crew_id": crew_id, "user_id": user_id}
        return bool((await self.conn.execute(IS_MEMBER_SQL, params)).scalar())

    async def work_order(self, work_order_id: UUID, *, for_update: bool) -> WorkOrder | None:
        sql = WORK_ORDER_LOCK_SQL if for_update else WORK_ORDER_SQL
        row = (await self.conn.execute(sql, {"id": work_order_id})).first()
        return None if row is None else _work_order(row)

    async def active_work_order(self, ticket_id: UUID) -> WorkOrder | None:
        row = (await self.conn.execute(ACTIVE_WORK_ORDER_SQL, {"ticket_id": ticket_id})).first()
        return None if row is None else _work_order(row)

    async def cancel_work_order(self, work_order_id: UUID) -> None:
        await self.conn.execute(CANCEL_SQL, {"id": work_order_id})

    async def insert_work_order(
        self, ticket_id: UUID, crew_id: int, assigned_by: UUID
    ) -> WorkOrder:
        params = {"ticket_id": ticket_id, "crew_id": crew_id, "assigned_by": assigned_by}
        try:
            row = (await self.conn.execute(INSERT_WORK_ORDER_SQL, params)).one()
        except IntegrityError as exc:
            if ACTIVE_UNIQUE_INDEX in str(exc.orig):
                raise ActiveWorkOrderConflict from None
            raise
        return _work_order(row)

    async def distance_m(self, ticket_id: UUID, point: LatLng) -> float:
        params = {"id": ticket_id, "lat": point.lat, "lng": point.lng}
        return float((await self.conn.execute(DISTANCE_SQL, params)).scalar_one())

    async def insert_completion_photo(
        self,
        *,
        ticket_id: UUID,
        work_order_id: UUID,
        media_key: str,
        location: LatLng,
        captured_at: datetime,
        uploaded_by: UUID,
    ) -> bool:
        row = (
            await self.conn.execute(
                INSERT_PHOTO_SQL,
                {
                    "ticket_id": ticket_id,
                    "work_order_id": work_order_id,
                    "media_type": MediaType.COMPLETION.value,
                    "key": media_key,
                    "lat": location.lat,
                    "lng": location.lng,
                    "captured_at": captured_at,
                    "uploaded_by": uploaded_by,
                },
            )
        ).first()
        return row is not None

    async def complete_work_order(self, work_order_id: UUID) -> WorkOrder:
        row = (await self.conn.execute(COMPLETE_SQL, {"id": work_order_id})).one()
        return _work_order(row)


class SqlWorkOrderQueries:
    """``WorkOrderReader`` and ``CrewReader`` on the ``civic_svc`` pool (read-only)."""

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def mine(self, user_id: UUID, at: LatLng | None, *, limit: int) -> list[WorkOrderItem]:
        params: dict[str, Any] = {"user_id": user_id, "limit": limit}
        if at is not None:
            params |= {"lat": at.lat, "lng": at.lng}
        async with self._engine.connect() as conn:
            rows = (await conn.execute(MINE_SQL if at is None else MINE_NEAR_SQL, params)).all()
        return [
            WorkOrderItem(
                work_order=_work_order(r),
                ticket_status=TicketStatus(r.ticket_status),
                category_id=int(r.category_id),
                severity=str(r.severity),
                location=LatLng(lat=float(r.lat), lng=float(r.lng)),
                landmark_text=r.landmark_text,
                distance_m=None if r.distance_m is None else float(r.distance_m),
            )
            for r in rows
        ]

    async def list_crews(self) -> list[Crew]:
        async with self._engine.connect() as conn:
            return [_crew(r) for r in (await conn.execute(CREWS_SQL)).all()]


__all__ = ["ACTIVE_UNIQUE_INDEX", "SqlAssignmentTx", "SqlWorkOrderQueries"]
