"""In-memory fakes of the P5-01 ports (``AssignmentTx``, ``UnitOfWork``, readers, notifier).

The fake unit of work keeps one ``FakeDb``; a block works on a deep copy that replaces the
committed state only when the block ends normally (so a raised error rolls everything back).
"""

from __future__ import annotations

import copy
from collections.abc import AsyncIterator, Mapping
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from civic.domain.access import CITIZEN, DISPATCHER, MANAGER, WORKER, Caller
from civic.domain.geo import LatLng
from civic.domain.ticket_reads import TicketDetail, TicketRow
from civic.domain.ticket_state_machine import InvalidTransition, Transition
from civic.domain.tickets import TicketSource, TicketStatus
from civic.domain.work_orders import (
    ActiveWorkOrderConflict,
    Crew,
    Severity,
    WorkOrder,
    WorkOrderItem,
    WorkOrderStatus,
)
from civic.domain.workflow import Actor, LockedTicket, Subscriber

NOW = datetime(2026, 12, 9, 10, 0, tzinfo=UTC)
PIN = LatLng(30.0444, 31.2357)


@dataclass
class FakeDb:
    tickets: dict[UUID, LockedTicket] = field(default_factory=dict)
    severity: dict[UUID, str] = field(default_factory=dict)
    subscribers: dict[UUID, list[Subscriber]] = field(default_factory=dict)
    crews: dict[int, Crew] = field(default_factory=dict)
    members: dict[int, list[UUID]] = field(default_factory=dict)
    work_orders: dict[UUID, WorkOrder] = field(default_factory=dict)
    history: list[tuple[UUID, str, str, UUID | None, str, str | None]] = field(default_factory=list)
    audit: list[tuple[UUID | None, str, str, str, dict[str, Any] | None]] = field(
        default_factory=list
    )
    media: dict[str, tuple[UUID, UUID, LatLng, datetime, UUID]] = field(default_factory=dict)
    #: distance (m) the fake "PostGIS" answers for any point
    distance: float = 0.0
    #: make the next insert_work_order hit the unique index (race)
    race_on_insert: bool = False


class FakeTx:
    def __init__(self, db: FakeDb) -> None:
        self.db = db
        self.calls: list[str] = []

    # kernel
    async def lock(self, ticket_id: UUID) -> LockedTicket | None:
        self.calls.append("lock")
        return self.db.tickets.get(ticket_id)

    async def move(
        self, ticket: LockedTicket, transition: Transition, actor: Actor, reason: str | None
    ) -> LockedTicket:
        current = self.db.tickets[ticket.id]
        if current.status is not transition.from_status:
            raise InvalidTransition(current.status)
        moved = replace(current, status=transition.to_status)
        self.db.tickets[ticket.id] = moved
        self.db.history.append(
            (
                ticket.id,
                transition.from_status.value,
                transition.to_status.value,
                actor.user_id,
                actor.role,
                reason,
            )
        )
        return moved

    async def subscribers(self, ticket_id: UUID) -> list[Subscriber]:
        return list(self.db.subscribers.get(ticket_id, []))

    async def audit(
        self,
        actor: Actor,
        action: str,
        target_type: str,
        target_id: str,
        details: Mapping[str, Any] | None,
    ) -> None:
        self.db.audit.append(
            (
                actor.user_id,
                action,
                target_type,
                target_id,
                None if details is None else dict(details),
            )
        )

    # assignment
    async def set_severity(self, ticket_id: UUID, severity: Severity) -> None:
        self.db.severity[ticket_id] = severity.value

    async def crew(self, crew_id: int) -> Crew | None:
        return self.db.crews.get(crew_id)

    async def crew_members(self, crew_id: int) -> list[UUID]:
        return list(self.db.members.get(crew_id, []))

    async def is_crew_member(self, crew_id: int, user_id: UUID) -> bool:
        return user_id in self.db.members.get(crew_id, [])

    async def work_order(self, work_order_id: UUID, *, for_update: bool) -> WorkOrder | None:
        self.calls.append("work_order_lock" if for_update else "work_order_read")
        return self.db.work_orders.get(work_order_id)

    async def active_work_order(self, ticket_id: UUID) -> WorkOrder | None:
        for w in self.db.work_orders.values():
            if w.ticket_id == ticket_id and w.status is WorkOrderStatus.ACTIVE:
                return w
        return None

    async def cancel_work_order(self, work_order_id: UUID) -> None:
        self.calls.append("cancel")
        w = self.db.work_orders[work_order_id]
        self.db.work_orders[work_order_id] = replace(w, status=WorkOrderStatus.CANCELLED)

    async def insert_work_order(
        self, ticket_id: UUID, crew_id: int, assigned_by: UUID
    ) -> WorkOrder:
        self.calls.append("insert")
        if self.db.race_on_insert or await self.active_work_order(ticket_id) is not None:
            raise ActiveWorkOrderConflict
        w = WorkOrder(uuid4(), ticket_id, crew_id, WorkOrderStatus.ACTIVE, NOW, None)
        self.db.work_orders[w.id] = w
        return w

    async def distance_m(self, ticket_id: UUID, point: LatLng) -> float:
        return self.db.distance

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
        if media_key in self.db.media:
            return False
        self.db.media[media_key] = (ticket_id, work_order_id, location, captured_at, uploaded_by)
        return True

    async def complete_work_order(self, work_order_id: UUID) -> WorkOrder:
        w = replace(
            self.db.work_orders[work_order_id], status=WorkOrderStatus.COMPLETED, completed_at=NOW
        )
        self.db.work_orders[work_order_id] = w
        return w


class FakeUow:
    def __init__(self, db: FakeDb | None = None) -> None:
        self.db = db or FakeDb()
        self.commits = 0
        self.rollbacks = 0
        self.last: FakeTx | None = None

    def begin(self) -> AbstractAsyncContextManager[FakeTx]:
        return self._tx()

    @asynccontextmanager
    async def _tx(self) -> AsyncIterator[FakeTx]:
        work = copy.deepcopy(self.db)
        tx = FakeTx(work)
        self.last = tx
        try:
            yield tx
        except BaseException:
            self.rollbacks += 1
            raise
        self.db.__dict__.update(work.__dict__)
        self.commits += 1


class RecordingNotifier:
    def __init__(self, fail: bool = False) -> None:
        self.sent: list[dict[str, Any]] = []
        self.fail = fail

    async def push(
        self,
        *,
        user_id: UUID,
        template: str,
        params: Mapping[str, str],
        deep_link: str,
        dedupe_key: str,
    ) -> None:
        if self.fail:
            raise ConnectionError("redis down")
        self.sent.append(
            {
                "user_id": user_id,
                "template": template,
                "params": dict(params),
                "deep_link": deep_link,
                "dedupe_key": dedupe_key,
            }
        )

    def who(self) -> list[tuple[str, UUID]]:
        return [(s["template"], s["user_id"]) for s in self.sent]


class FakeReads:
    """``TicketReadService.detail`` stand-in that reads the fake db (after commit)."""

    def __init__(self, uow: FakeUow) -> None:
        self.uow = uow
        self.calls: list[UUID] = []

    async def detail(self, caller: Caller, ticket_id: UUID) -> TicketDetail:
        self.calls.append(ticket_id)
        t = self.uow.db.tickets[ticket_id]
        row = TicketRow(
            id=t.id,
            category_id=t.category_id,
            status=t.status.value,
            severity=self.uow.db.severity.get(t.id, "MEDIUM"),
            location=t.location,
            landmark_text=None,
            upvote_count=0,
            zone_id=t.zone_id,
            created_at=NOW,
            updated_at=NOW,
            resolved_at=None,
            closed_at=None,
            source=None,
        )
        return TicketDetail(ticket=row, history=[], photos=[])


class FakeMine:
    def __init__(self, items: list[WorkOrderItem] | None = None) -> None:
        self.items = items or []
        self.calls: list[tuple[UUID, LatLng | None, int]] = []

    async def mine(self, user_id: UUID, at: LatLng | None, *, limit: int) -> list[WorkOrderItem]:
        self.calls.append((user_id, at, limit))
        return self.items


def caller(role: str = MANAGER, sub: UUID | None = None) -> Caller:
    return Caller(sub=sub or uuid4(), role=role, kyc_status="VERIFIED")


def add_ticket(
    db: FakeDb,
    status: TicketStatus = TicketStatus.SUBMITTED,
    *,
    reporter: UUID | None = None,
    upvoters: tuple[UUID, ...] = (),
) -> LockedTicket:
    reporter = reporter or uuid4()
    t = LockedTicket(uuid4(), status, reporter, 1, 1, PIN, None)
    db.tickets[t.id] = t
    db.subscribers[t.id] = [Subscriber(reporter, TicketSource.REPORTER)] + [
        Subscriber(u, TicketSource.UPVOTE) for u in upvoters
    ]
    return t


def add_crew(db: FakeDb, crew_id: int, *members: UUID, active: bool = True) -> None:
    db.crews[crew_id] = Crew(crew_id, f"Crew {crew_id}", 1, 1, active)
    db.members[crew_id] = list(members)


def add_work_order(
    db: FakeDb, ticket: LockedTicket, crew_id: int, status: WorkOrderStatus = WorkOrderStatus.ACTIVE
) -> WorkOrder:
    w = WorkOrder(uuid4(), ticket.id, crew_id, status, NOW, None)
    db.work_orders[w.id] = w
    return w


__all__ = [
    "CITIZEN",
    "DISPATCHER",
    "MANAGER",
    "NOW",
    "PIN",
    "WORKER",
    "FakeDb",
    "FakeMine",
    "FakeReads",
    "FakeTx",
    "FakeUow",
    "RecordingNotifier",
    "add_crew",
    "add_ticket",
    "add_work_order",
    "caller",
]
