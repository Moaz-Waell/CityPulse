"""Workflow kernel ports (architecture.md §20.1): who acts, the locked ticket, one transaction.

Pure Python. Every ticket status change in civic (API and worker) goes through
:meth:`TicketTx.move`, inside one :meth:`UnitOfWork.begin` block. Pushes are collected in a
:class:`PushOutbox` during the block and published with :meth:`PushOutbox.flush` **after** it
exits (i.e. after ``COMMIT``); a rolled-back block never reaches ``flush``.

Extension rule (§20.1): a later task that needs more statements in the same transaction
subclasses these in its own files (``class AssignmentTx(TicketTx, Protocol)``, adapter
``class SqlAssignmentTx(SqlTicketTx)``, wiring ``SqlUnitOfWork(engine, SqlAssignmentTx)``).
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol, TypeVar
from uuid import UUID

from civic.domain.dedup import CivicNotifier
from civic.domain.geo import LatLng
from civic.domain.notifications import OutgoingPush
from civic.domain.ticket_state_machine import Transition
from civic.domain.tickets import TicketSource, TicketStatus

logger = logging.getLogger("civic.workflow")


@dataclass(frozen=True, slots=True)
class Actor:
    """Who makes a change: JWT ``sub`` + ``role``, or ``SYSTEM`` (timer, ``user_id`` None)."""

    user_id: UUID | None
    role: str


@dataclass(frozen=True, slots=True)
class LockedTicket:
    """A ticket row read under ``FOR UPDATE`` (or as returned by :meth:`TicketTx.move`)."""

    id: UUID
    status: TicketStatus
    reporter_id: UUID
    category_id: int
    zone_id: int | None
    location: LatLng
    resolved_at: datetime | None


@dataclass(frozen=True, slots=True)
class Subscriber:
    """One ``ticket_subscribers`` row."""

    user_id: UUID
    source: TicketSource


class TicketTx(Protocol):
    """The statements of one workflow transaction (§20.1)."""

    async def lock(self, ticket_id: UUID) -> LockedTicket | None:
        """``SELECT … FOR UPDATE``; ``None`` for an unknown ticket."""
        ...

    async def move(
        self, ticket: LockedTicket, transition: Transition, actor: Actor, reason: str | None
    ) -> LockedTicket:
        """Guarded status ``UPDATE`` + one history row; :class:`InvalidTransition` if stale."""
        ...

    async def subscribers(self, ticket_id: UUID) -> list[Subscriber]: ...

    async def audit(
        self,
        actor: Actor,
        action: str,
        target_type: str,
        target_id: str,
        details: Mapping[str, Any] | None,
    ) -> None:
        """One ``civic.audit_log`` row. ``details`` never holds a phone, a name or a token."""
        ...


TxT_co = TypeVar("TxT_co", bound=TicketTx, covariant=True)


class UnitOfWork(Protocol[TxT_co]):
    """``async with uow.begin() as tx:`` = one transaction (COMMIT on exit, ROLLBACK on error)."""

    def begin(self) -> AbstractAsyncContextManager[TxT_co]: ...


@dataclass(slots=True)
class PushOutbox:
    """Collects pushes during a transaction; :meth:`flush` publishes them after ``COMMIT``."""

    items: list[OutgoingPush] = field(default_factory=list)

    def add(self, *pushes: OutgoingPush) -> None:
        self.items.extend(pushes)

    async def flush(self, notifier: CivicNotifier) -> None:
        """Publish every push. Never raises on a publish error: the change is already committed.

        ``Exception`` only, so ``asyncio.CancelledError`` still propagates.
        """
        items, self.items = self.items, []
        for item in items:
            try:
                await notifier.push(
                    user_id=item.user_id,
                    template=item.push.template,
                    params=item.push.params,
                    deep_link=item.push.deep_link,
                    dedupe_key=item.dedupe_key,
                )
            except Exception:
                logger.warning(
                    "push not queued",
                    extra={
                        "template": item.push.template,
                        "ticket_id": None if item.ticket_id is None else str(item.ticket_id),
                    },
                )


__all__ = [
    "Actor",
    "LockedTicket",
    "OutgoingPush",
    "PushOutbox",
    "Subscriber",
    "TicketTx",
    "UnitOfWork",
]
