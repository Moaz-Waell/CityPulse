"""Timer ``civic.auto_close`` (SAD Table 1.3 rule 3, architecture.md §20.5).

Every ``CIVIC_AUTO_CLOSE_INTERVAL_S`` (and once at start): up to :data:`BATCH` tickets that are
RESOLVED for longer than ``CIVIC_AUTO_CLOSE_AFTER_S`` (oldest first), each closed in its own short
transaction through the kernel (``lock`` → still RESOLVED? → ``move(AUTO_CLOSE)`` as SYSTEM, history
``actor_id NULL``) → COMMIT → ``TICKET_UPDATED`` to every subscriber. A ticket confirmed or
disputed between the selection and the lock is skipped. One log line per run: ``count`` and
``duration_ms`` (never a user id).
"""

from __future__ import annotations

import logging
import time
from typing import Final, Protocol
from uuid import UUID

from civic.domain.dedup import CivicNotifier
from civic.domain.notifications import pushes_for_move
from civic.domain.ticket_state_machine import SYSTEM, Action, InvalidTransition, plan
from civic.domain.tickets import TicketStatus
from civic.domain.workflow import Actor, PushOutbox, TicketTx, UnitOfWork

TIMER_NAME: Final = "civic.auto_close"
#: Tickets closed per run at most (§20.5); the rest wait for the next run.
BATCH: Final = 200

logger = logging.getLogger("worker.civic")


class DueTickets(Protocol):
    async def due(self, *, after_s: float, limit: int) -> list[UUID]:
        """Ids of RESOLVED tickets with ``resolved_at`` older than ``after_s`` seconds."""
        ...


class AutoCloser:
    def __init__(
        self,
        due: DueTickets,
        uow: UnitOfWork[TicketTx],
        notifier: CivicNotifier,
        *,
        after_s: float,
    ) -> None:
        self._due = due
        self._uow = uow
        self._notifier = notifier
        self._after_s = after_s

    async def due_ids(self) -> list[UUID]:
        return await self._due.due(after_s=self._after_s, limit=BATCH)

    async def close_one(self, ticket_id: UUID) -> bool:
        """Close one ticket; ``False`` when it is no longer RESOLVED (skipped)."""
        outbox = PushOutbox()
        async with self._uow.begin() as tx:
            ticket = await tx.lock(ticket_id)
            if ticket is None or ticket.status is not TicketStatus.RESOLVED:
                return False
            transition = plan(Action.AUTO_CLOSE, ticket.status, SYSTEM)
            moved = await tx.move(ticket, transition, Actor(None, SYSTEM), None)
            outbox.add(
                *pushes_for_move(ticket.id, moved.status, await tx.subscribers(ticket.id), None)
            )
        await outbox.flush(self._notifier)
        return True

    async def run_once(self) -> int:
        """One timer run; returns the number of tickets closed. A database error propagates
        (the timer runner logs it; the remaining tickets are taken next run)."""
        started = time.perf_counter()
        closed = 0
        for ticket_id in await self.due_ids():
            try:
                closed += await self.close_one(ticket_id)
            except InvalidTransition:  # changed between lock and move: skip
                continue
        logger.info(
            f"{TIMER_NAME} run",
            extra={
                "timer": TIMER_NAME,
                "count": closed,
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            },
        )
        return closed


__all__ = ["BATCH", "TIMER_NAME", "AutoCloser", "DueTickets"]
