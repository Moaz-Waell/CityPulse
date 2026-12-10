"""Crew work orders: read models, the assignment transaction port, and the crew use cases
(architecture.md §20.2-§20.3, FR-09, FR-10). Pure Python; ports only.

Lock order (everywhere): the ticket ``FOR UPDATE`` first, then its work order ``FOR UPDATE``.
Crew actions read the work order **without** a lock for the crew check (``403
NOT_ASSIGNED_CREW``, also for an unknown id), then lock the ticket and re-read the work order
``FOR UPDATE`` before the state checks.

Completion (FR-10) checks, first failure answers: crew → work order ``ACTIVE`` + ticket
IN_PROGRESS (``409``) → media key format (``422``) and owner (``403 MEDIA_KEY_NOT_OWNED``) →
``captured_at`` > 60 s in the future (``422 VALIDATION_FAILED``) → older than
:data:`PHOTO_MAX_AGE_S` (``422 PHOTO_TOO_OLD``) → PostGIS distance > :data:`GEOFENCE_M`
(``422 OUTSIDE_GEOFENCE`` + ``distance_m``) → key already stored (``422``, ``media_key``).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Final, Protocol
from uuid import UUID

from civic.domain.access import (
    MEDIA_KEY_NOT_OWNED,
    NOT_ASSIGNED_CREW,
    OUTSIDE_GEOFENCE,
    PHOTO_TOO_OLD,
    WORKER,
    Caller,
    ForbiddenError,
    InvalidInputError,
)
from civic.domain.dedup import CivicNotifier
from civic.domain.geo import LatLng
from civic.domain.media import is_media_key, key_owned_by
from civic.domain.notifications import pushes_for_move
from civic.domain.ticket_state_machine import Action, InvalidTransition, plan
from civic.domain.tickets import TicketStatus
from civic.domain.workflow import Actor, LockedTicket, PushOutbox, TicketTx, UnitOfWork

#: FR-10: the completion photo must be taken within this many metres of the ticket (§20.8).
GEOFENCE_M: Final = 50
#: FR-10: and no older than this many seconds at the server clock (§20.8).
PHOTO_MAX_AGE_S: Final = 600
#: Clock skew allowed for a ``captured_at`` in the future.
FUTURE_SKEW_S: Final = 60
#: ``GET /work-orders/mine`` returns at most this many items (no cursor).
MINE_LIMIT: Final = 100


class WorkOrderStatus(StrEnum):
    ACTIVE = "ACTIVE"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class Severity(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


@dataclass(frozen=True, slots=True)
class WorkOrder:
    id: UUID
    ticket_id: UUID
    crew_id: int
    status: WorkOrderStatus
    assigned_at: datetime
    completed_at: datetime | None


@dataclass(frozen=True, slots=True)
class WorkOrderView:
    """``WorkOrderOut``: the work order and its ticket's status after the action."""

    work_order: WorkOrder
    ticket_status: TicketStatus


@dataclass(frozen=True, slots=True)
class WorkOrderItem:
    """``WorkOrderItem`` of ``GET /work-orders/mine``."""

    work_order: WorkOrder
    ticket_status: TicketStatus
    category_id: int
    severity: str
    location: LatLng
    landmark_text: str | None
    distance_m: float | None


@dataclass(frozen=True, slots=True)
class Crew:
    id: int
    name: str
    zone_id: int
    department_id: int
    is_active: bool


@dataclass(frozen=True, slots=True)
class CompletionPhoto:
    media_key: str
    location: LatLng
    accuracy_m: float
    captured_at: datetime


class ActiveWorkOrderConflict(Exception):  # noqa: N818 - a signal, mapped to 409 by the use case
    """Raised by the adapter on a unique violation of ``uq_work_orders_ticket_id_active``."""


# ---------------------------------------------------------------- ports
class AssignmentTx(TicketTx, Protocol):
    """The kernel transaction plus the work-order statements of P5-01 (§20.1 extension rule)."""

    async def set_severity(self, ticket_id: UUID, severity: Severity) -> None: ...

    async def crew(self, crew_id: int) -> Crew | None: ...

    async def crew_members(self, crew_id: int) -> list[UUID]: ...

    async def is_crew_member(self, crew_id: int, user_id: UUID) -> bool: ...

    async def work_order(self, work_order_id: UUID, *, for_update: bool) -> WorkOrder | None: ...

    async def active_work_order(self, ticket_id: UUID) -> WorkOrder | None:
        """The ticket's ``ACTIVE`` work order, ``FOR UPDATE`` (lock the ticket first)."""
        ...

    async def cancel_work_order(self, work_order_id: UUID) -> None: ...

    async def insert_work_order(
        self, ticket_id: UUID, crew_id: int, assigned_by: UUID
    ) -> WorkOrder:
        """New ``ACTIVE`` work order; :class:`ActiveWorkOrderConflict` on the unique index."""
        ...

    async def distance_m(self, ticket_id: UUID, point: LatLng) -> float:
        """Geodesic ``ST_Distance`` (metres, unrounded) from the ticket to ``point``."""
        ...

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
        """``COMPLETION`` media row; ``False`` when the key is already stored."""
        ...

    async def complete_work_order(self, work_order_id: UUID) -> WorkOrder: ...


class WorkOrderReader(Protocol):
    async def mine(self, user_id: UUID, at: LatLng | None, *, limit: int) -> list[WorkOrderItem]:
        """``ACTIVE`` work orders of every crew of ``user_id``: by distance from ``at``, else by
        ``assigned_at`` (``distance_m`` unrounded or ``None``)."""
        ...


class CrewReader(Protocol):
    async def list_crews(self) -> list[Crew]:
        """Every crew ordered by ``id``."""
        ...


Clock = Callable[[], datetime]


def utc_now() -> datetime:
    return datetime.now(UTC)


def geofence_detail(distance_m: float) -> str:
    return (
        f"The completion photo was taken {distance_m:.1f} m from the ticket location "
        f"(limit {GEOFENCE_M} m)."
    )


# ---------------------------------------------------------------- use cases
class WorkOrderService:
    """``GET /work-orders/mine``, ``POST /work-orders/{id}/status``, ``…/completion``."""

    def __init__(
        self,
        uow: UnitOfWork[AssignmentTx],
        reader: WorkOrderReader,
        notifier: CivicNotifier,
        clock: Clock = utc_now,
    ) -> None:
        self._uow = uow
        self._reader = reader
        self._notifier = notifier
        self._clock = clock

    async def mine(
        self, caller: Caller, lat: float | None, lng: float | None
    ) -> list[WorkOrderItem]:
        if (lat is None) != (lng is None):
            missing = "lat" if lat is None else "lng"
            raise InvalidInputError(missing, "Send both lat and lng, or neither.")
        at = None if lat is None or lng is None else LatLng(lat=lat, lng=lng)
        items = await self._reader.mine(caller.sub, at, limit=MINE_LIMIT)
        return [
            WorkOrderItem(
                work_order=i.work_order,
                ticket_status=i.ticket_status,
                category_id=i.category_id,
                severity=i.severity,
                location=i.location,
                landmark_text=i.landmark_text,
                distance_m=None if i.distance_m is None else round(i.distance_m, 1),
            )
            for i in items
        ]

    async def change_status(
        self, caller: Caller, work_order_id: UUID, action: Action
    ) -> WorkOrderView:
        if action not in (Action.START_TRAVEL, Action.START_WORK):
            raise InvalidInputError("action", "Use START_TRAVEL or START_WORK.")
        actor = Actor(caller.sub, caller.role)
        async with self._uow.begin() as tx:
            ticket, work_order = await _lock_for_crew(tx, caller, work_order_id)
            if work_order.status is not WorkOrderStatus.ACTIVE:
                raise InvalidTransition(ticket.status)
            moved = await tx.move(ticket, plan(action, ticket.status, caller.role), actor, None)
        return WorkOrderView(work_order, moved.status)

    async def complete(
        self, caller: Caller, work_order_id: UUID, photo: CompletionPhoto
    ) -> WorkOrderView:
        actor = Actor(caller.sub, caller.role)
        outbox = PushOutbox()
        async with self._uow.begin() as tx:
            ticket, work_order = await _lock_for_crew(tx, caller, work_order_id)
            if (
                work_order.status is not WorkOrderStatus.ACTIVE
                or ticket.status is not TicketStatus.IN_PROGRESS
            ):
                raise InvalidTransition(ticket.status)
            transition = plan(Action.COMPLETE, ticket.status, caller.role)
            self._check_photo(caller, photo)
            distance = await tx.distance_m(ticket.id, photo.location)
            if distance > GEOFENCE_M:  # unrounded; rounded only for the answer
                shown = round(distance, 1)
                raise InvalidInputError(
                    "capture_location",
                    geofence_detail(shown),
                    code=OUTSIDE_GEOFENCE,
                    extensions={"distance_m": shown},
                )
            stored = await tx.insert_completion_photo(
                ticket_id=ticket.id,
                work_order_id=work_order.id,
                media_key=photo.media_key,
                location=photo.location,
                captured_at=photo.captured_at,
                uploaded_by=caller.sub,
            )
            if not stored:
                raise InvalidInputError("media_key", "This photo was already submitted.")
            completed = await tx.complete_work_order(work_order.id)
            moved = await tx.move(ticket, transition, actor, None)
            outbox.add(
                *pushes_for_move(
                    ticket.id, moved.status, await tx.subscribers(ticket.id), caller.sub
                )
            )
        await outbox.flush(self._notifier)
        return WorkOrderView(completed, moved.status)

    def _check_photo(self, caller: Caller, photo: CompletionPhoto) -> None:
        if not is_media_key(photo.media_key):
            raise InvalidInputError("media_key", "Use the media_key returned by the upload URL.")
        if not key_owned_by(photo.media_key, caller.sub):
            raise ForbiddenError(MEDIA_KEY_NOT_OWNED, "This photo was not uploaded by you.")
        now = self._clock()
        if photo.captured_at - now > timedelta(seconds=FUTURE_SKEW_S):
            raise InvalidInputError("captured_at", "captured_at is in the future.")
        if now - photo.captured_at > timedelta(seconds=PHOTO_MAX_AGE_S):
            raise InvalidInputError(
                "captured_at",
                f"The photo is older than {PHOTO_MAX_AGE_S // 60} minutes. Take a new one.",
                code=PHOTO_TOO_OLD,
            )


async def _lock_for_crew(
    tx: AssignmentTx, caller: Caller, work_order_id: UUID
) -> tuple[LockedTicket, WorkOrder]:
    """Crew check on an unlocked read, then the ticket ``FOR UPDATE``, then the work order."""
    denied = ForbiddenError(NOT_ASSIGNED_CREW, "Your crew is not assigned to this work order.")
    if caller.role != WORKER:
        raise denied
    seen = await tx.work_order(work_order_id, for_update=False)
    if seen is None or not await tx.is_crew_member(seen.crew_id, caller.sub):
        raise denied
    ticket = await tx.lock(seen.ticket_id)
    work_order = await tx.work_order(work_order_id, for_update=True)
    if ticket is None or work_order is None:  # pragma: no cover - FK + no deletes
        raise denied
    return ticket, work_order


__all__ = [
    "FUTURE_SKEW_S",
    "GEOFENCE_M",
    "MINE_LIMIT",
    "PHOTO_MAX_AGE_S",
    "ActiveWorkOrderConflict",
    "AssignmentTx",
    "Clock",
    "CompletionPhoto",
    "Crew",
    "CrewReader",
    "Severity",
    "WorkOrder",
    "WorkOrderItem",
    "WorkOrderReader",
    "WorkOrderService",
    "WorkOrderStatus",
    "WorkOrderView",
    "geofence_detail",
    "utc_now",
]
