"""Decision rules of the ``civic.intake`` worker (architecture.md §17 "Worker", FR-03/04/05).

Pure Python. :func:`decide` maps a parsed message, the upvote target (if any) and the closest
open ticket within 30 m (if looked up) to one :class:`Decision`. The worker runs it inside the
locked transaction, with rows read in that transaction.

The ports the worker needs besides ``civic.domain.ports`` (owned by P3-01) live here:
:class:`MediaInspector`, :class:`CivicNotifier`, and the intake transaction
(:class:`IntakeRepository` / :class:`IntakeTransaction`).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from civic.domain.geo import NearbyRow, advisory_lock_key, lock_cells
from civic.domain.intake import IntakeMessage
from civic.domain.receipts import UPVOTE_TARGET_CLOSED
from civic.domain.tickets import OPEN_STATUSES

_OPEN = frozenset(s.value for s in OPEN_STATUSES)


class DecisionKind(StrEnum):
    NEW_TICKET = "NEW_TICKET"
    MERGE = "MERGE"
    FAIL = "FAIL"


@dataclass(frozen=True, slots=True)
class Decision:
    kind: DecisionKind
    #: MERGE: the ticket to merge into.
    ticket_id: UUID | None = None
    #: NEW_TICKET: the category of the new ticket (the target's, for a closed-target upvote).
    category_id: int | None = None
    #: FAIL: the receipt failure code.
    failure_code: str | None = None

    @classmethod
    def new_ticket(cls, category_id: int) -> Decision:
        return cls(DecisionKind.NEW_TICKET, category_id=category_id)

    @classmethod
    def merge(cls, ticket_id: UUID) -> Decision:
        return cls(DecisionKind.MERGE, ticket_id=ticket_id)

    @classmethod
    def fail(cls, failure_code: str) -> Decision:
        return cls(DecisionKind.FAIL, failure_code=failure_code)


@dataclass(frozen=True, slots=True)
class UpvoteTarget:
    """The ticket an upvote names, as read from ``civic.tickets``."""

    ticket_id: UUID
    category_id: int
    status: str

    @property
    def is_open(self) -> bool:
        return self.status in _OPEN


def intake_category(message: IntakeMessage, target: UpvoteTarget | None) -> int | None:
    """Category the message is checked and locked under: the report's, or the upvote target's.
    ``None`` for an upvote of an unknown ticket (it ends as ``UPVOTE_TARGET_CLOSED``)."""
    if message.category_id is not None:
        return message.category_id
    return None if target is None else target.category_id


def needs_nearby(message: IntakeMessage, target: UpvoteTarget | None) -> bool:
    """True when :func:`decide` needs the 30 m lookup: a report, or an upvote of a closed
    target that carries photos (it becomes a report of the target's category)."""
    if message.is_report:
        return True
    return target is not None and not target.is_open and bool(message.media_keys)


def decide(
    message: IntakeMessage, target: UpvoteTarget | None, nearby: NearbyRow | None
) -> Decision:
    """§17: first terminal result wins.

    * Upvote, target open → MERGE target (self- and repeat upvotes too: the subscriber insert
      ``ON CONFLICT DO NOTHING`` keeps ``upvote_count`` unchanged).
    * Upvote, target closed + photos → handled as a report of the target's category.
    * Upvote, target closed without photos, or target unknown → FAIL ``UPVOTE_TARGET_CLOSED``
      (an unknown target has no category to report under, with or without photos).
    * Report → MERGE the open match within 30 m, else NEW_TICKET.
    """
    category_id = message.category_id
    if message.is_upvote:
        if target is None:
            return Decision.fail(UPVOTE_TARGET_CLOSED)
        if target.is_open:
            return Decision.merge(target.ticket_id)
        if not message.media_keys:
            return Decision.fail(UPVOTE_TARGET_CLOSED)
        category_id = target.category_id
    if nearby is not None:
        return Decision.merge(nearby.ticket_id)
    if category_id is None:  # unreachable: IntakeMessage requires one of the two
        raise ValueError("report without a category")
    return Decision.new_ticket(category_id)


def intake_lock_keys(category_id: int, lat: float, lng: float) -> list[int]:
    """``pg_advisory_xact_lock`` keys for the 3 x 3 cells around the point, in the kernel's
    sorted cell order (every transaction takes them in the same order: no deadlocks)."""
    return [advisory_lock_key(category_id, cell) for cell in lock_cells(lat, lng)]


# ---------------------------------------------------------------- ports
class MediaInspector(Protocol):
    async def all_ready(self, keys: Sequence[str]) -> bool:
        """True if every key's object exists, is ≤ 1 MiB and ``image/jpeg``. Retries missing
        objects before giving up; raises on a storage error that a retry may fix."""
        ...


class CivicNotifier(Protocol):
    async def push(
        self,
        *,
        user_id: UUID,
        template: str,
        params: Mapping[str, str],
        deep_link: str,
        dedupe_key: str,
    ) -> None: ...


@dataclass(frozen=True, slots=True)
class NewTicket:
    receipt_id: UUID
    reporter_id: UUID
    category_id: int
    lat: float
    lng: float
    landmark_text: str | None
    media_keys: tuple[str, ...]


class IntakeTransaction(Protocol):
    """One READ COMMITTED transaction that already holds the advisory locks."""

    async def ticket_for_receipt(self, receipt_id: UUID) -> UUID | None: ...

    async def lock_target(self, ticket_id: UUID) -> UpvoteTarget | None:
        """``SELECT … FOR UPDATE`` of the upvote target."""
        ...

    async def find_open_nearby(
        self, *, lat: float, lng: float, category_id: int
    ) -> NearbyRow | None: ...

    async def merge(self, ticket_id: UUID, *, user_id: UUID, media_keys: Sequence[str]) -> bool:
        """Merge into an *open* ticket. False (and nothing written) if it is no longer open."""
        ...

    async def insert_ticket(self, ticket: NewTicket) -> UUID | None:
        """New ticket + reporter + history + photos. None (and nothing written) if a ticket
        with this receipt id already exists."""
        ...


@dataclass(frozen=True, slots=True)
class LinkedMedia:
    """A ticket that already holds one of a message's photos."""

    ticket_id: UUID
    #: The receipt that created that ticket (equal to the message's → it created the ticket).
    intake_receipt_id: UUID


class IntakeRepository(Protocol):
    async def ticket_for_receipt(self, receipt_id: UUID) -> UUID | None: ...
    async def ticket_with_media(self, media_keys: Sequence[str]) -> LinkedMedia | None:
        """The ticket any of these photo keys is linked to (``storage_key`` is unique)."""
        ...

    async def is_subscribed(self, ticket_id: UUID, user_id: UUID) -> bool: ...
    async def category_active(self, category_id: int) -> bool: ...
    async def upvote_target(self, ticket_id: UUID) -> UpvoteTarget | None: ...
    def transaction(
        self, lock_keys: Sequence[int]
    ) -> AbstractAsyncContextManager[IntakeTransaction]: ...


__all__ = [
    "CivicNotifier",
    "Decision",
    "DecisionKind",
    "IntakeRepository",
    "IntakeTransaction",
    "LinkedMedia",
    "MediaInspector",
    "NewTicket",
    "UpvoteTarget",
    "decide",
    "intake_category",
    "intake_lock_keys",
    "needs_nearby",
]
