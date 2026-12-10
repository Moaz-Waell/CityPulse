"""Staff workflow use cases: triage, reject, assign / reassign (architecture.md §20.2-§20.3).

Pure Python; ports only. Every status change goes through ``TicketTx.move``; pushes are
collected in a :class:`~civic.domain.workflow.PushOutbox` and published after ``COMMIT``.

Assign check order (first failure answers): role → crew unknown or inactive (``422
CREW_INACTIVE``) → unknown ticket (``404 TICKET_NOT_FOUND``) → SUBMITTED / TRIAGED / REOPENED:
assign · ASSIGNED with another crew's ``ACTIVE`` work order: reassign (old ``CANCELLED`` first,
then the new ``ACTIVE`` one; state and history unchanged) · ASSIGNED with the same crew, EN_ROUTE,
IN_PROGRESS: ``409 ACTIVE_WORK_ORDER_EXISTS`` · else ``409 TICKET_INVALID_TRANSITION``.
"""

from __future__ import annotations

from uuid import UUID

from civic.domain.access import (
    ACTIVE_WORK_ORDER_EXISTS,
    AUTH_ROLE_FORBIDDEN,
    CREW_INACTIVE,
    TICKET_NOT_FOUND,
    Caller,
    ConflictError,
    ForbiddenError,
    InvalidInputError,
    NotFoundError,
)
from civic.domain.dedup import CivicNotifier
from civic.domain.notifications import pushes_for_move, work_order_pushes
from civic.domain.ticket_reads import TicketDetail, TicketReadService
from civic.domain.ticket_state_machine import TRANSITIONS, Action, InvalidTransition, plan
from civic.domain.tickets import TicketStatus
from civic.domain.work_orders import (
    ActiveWorkOrderConflict,
    AssignmentTx,
    Severity,
    WorkOrder,
    WorkOrderView,
)
from civic.domain.workflow import Actor, LockedTicket, PushOutbox, UnitOfWork

# Audit actions (civic.audit_log.action).
TICKET_TRIAGED = "TICKET_TRIAGED"
TICKET_REJECTED = "TICKET_REJECTED"
TICKET_ASSIGNED = "TICKET_ASSIGNED"
TICKET_REASSIGNED = "TICKET_REASSIGNED"
TARGET_TICKET = "ticket"

_BUSY = frozenset({TicketStatus.EN_ROUTE, TicketStatus.IN_PROGRESS})


def _not_found() -> NotFoundError:
    return NotFoundError(TICKET_NOT_FOUND, "No ticket with this id.")


def _active_exists() -> ConflictError:
    return ConflictError(
        ACTIVE_WORK_ORDER_EXISTS, "This ticket already has an active work order for this crew."
    )


class AssignmentService:
    def __init__(
        self, uow: UnitOfWork[AssignmentTx], reads: TicketReadService, notifier: CivicNotifier
    ) -> None:
        self._uow = uow
        self._reads = reads
        self._notifier = notifier

    # ------------------------------------------------------------ triage / reject
    async def triage(
        self, caller: Caller, ticket_id: UUID, severity: Severity, note: str | None
    ) -> TicketDetail:
        async with self._uow.begin() as tx:
            ticket = await self._lock(tx, ticket_id)
            transition = plan(Action.TRIAGE, ticket.status, caller.role)
            await tx.move(ticket, transition, _actor(caller), note)
            await tx.set_severity(ticket.id, severity)
            await tx.audit(
                _actor(caller),
                TICKET_TRIAGED,
                TARGET_TICKET,
                str(ticket.id),
                {"severity": severity.value},
            )
        return await self._reads.detail(caller, ticket_id)

    async def reject(self, caller: Caller, ticket_id: UUID, reason: str) -> TicketDetail:
        outbox = PushOutbox()
        async with self._uow.begin() as tx:
            ticket = await self._lock(tx, ticket_id)
            transition = plan(Action.REJECT, ticket.status, caller.role)
            moved = await tx.move(ticket, transition, _actor(caller), reason)
            await tx.audit(
                _actor(caller),
                TICKET_REJECTED,
                TARGET_TICKET,
                str(ticket.id),
                {"from_status": ticket.status.value},
            )
            outbox.add(
                *pushes_for_move(
                    ticket.id, moved.status, await tx.subscribers(ticket.id), caller.sub
                )
            )
        await outbox.flush(self._notifier)
        return await self._reads.detail(caller, ticket_id)

    # ------------------------------------------------------------ assign / reassign
    async def assign(self, caller: Caller, ticket_id: UUID, crew_id: int) -> WorkOrderView:
        if caller.role not in TRANSITIONS[Action.ASSIGN].roles:
            raise ForbiddenError(AUTH_ROLE_FORBIDDEN, "Your role cannot assign crews.")
        outbox = PushOutbox()
        async with self._uow.begin() as tx:
            crew = await tx.crew(crew_id)
            if crew is None or not crew.is_active:
                raise InvalidInputError(
                    "crew_id", "This crew does not exist or is not active.", code=CREW_INACTIVE
                )
            ticket = await self._lock(tx, ticket_id)
            current = await tx.active_work_order(ticket.id)
            if ticket.status in TRANSITIONS[Action.ASSIGN].from_statuses:
                transition = plan(Action.ASSIGN, ticket.status, caller.role)
                work_order = await _insert(tx, ticket.id, crew_id, caller.sub)
                moved = await tx.move(ticket, transition, _actor(caller), None)
                await tx.audit(
                    _actor(caller),
                    TICKET_ASSIGNED,
                    TARGET_TICKET,
                    str(ticket.id),
                    {"crew_id": crew_id, "work_order_id": str(work_order.id)},
                )
                outbox.add(
                    *work_order_pushes(
                        ticket.id,
                        work_order_id=work_order.id,
                        crew_members=await tx.crew_members(crew_id),
                        actor_user_id=caller.sub,
                    )
                )
                status = moved.status
            elif ticket.status is TicketStatus.ASSIGNED and current is not None:
                if current.crew_id == crew_id:
                    raise _active_exists()
                await tx.cancel_work_order(current.id)  # before the INSERT (partial unique)
                work_order = await _insert(tx, ticket.id, crew_id, caller.sub)
                await tx.audit(
                    _actor(caller),
                    TICKET_REASSIGNED,
                    TARGET_TICKET,
                    str(ticket.id),
                    {"from_crew_id": current.crew_id, "to_crew_id": crew_id},
                )
                outbox.add(
                    *work_order_pushes(
                        ticket.id,
                        work_order_id=work_order.id,
                        crew_members=await tx.crew_members(crew_id),
                        actor_user_id=caller.sub,
                        cancelled_work_order_id=current.id,
                        old_crew_members=await tx.crew_members(current.crew_id),
                    )
                )
                status = ticket.status
            elif ticket.status in _BUSY:
                raise _active_exists()
            else:
                raise InvalidTransition(ticket.status)
        await outbox.flush(self._notifier)
        return WorkOrderView(work_order, status)

    @staticmethod
    async def _lock(tx: AssignmentTx, ticket_id: UUID) -> LockedTicket:
        ticket = await tx.lock(ticket_id)
        if ticket is None:
            raise _not_found()
        return ticket


def _actor(caller: Caller) -> Actor:
    return Actor(caller.sub, caller.role)


async def _insert(tx: AssignmentTx, ticket_id: UUID, crew_id: int, by: UUID) -> WorkOrder:
    try:
        return await tx.insert_work_order(ticket_id, crew_id, by)
    except ActiveWorkOrderConflict:
        raise _active_exists() from None


__all__ = [
    "TICKET_ASSIGNED",
    "TICKET_REASSIGNED",
    "TICKET_REJECTED",
    "TICKET_TRIAGED",
    "AssignmentService",
]
