"""Citizen feedback and dispute decisions (architecture.md §20.4, FR-11, FR-12). Pure Python.

Check order (§20.4, the first failure answers). Body *ranges* are checked here, not in the DTOs,
so that ``404`` / ``403`` come first:

* **Confirm:** lock → not visible to the caller (no ``ticket_subscribers`` row) → ``404
  TICKET_NOT_FOUND`` → not the reporter → ``403 NOT_TICKET_REPORTER`` → ratings 1-5, comment
  ≤ 500 (``422``) → not RESOLVED → ``409 TICKET_INVALID_TRANSITION`` → resolving work order →
  ``ratings`` row (already there → ``409 TICKET_INVALID_TRANSITION``) → ``move`` → COMMIT →
  ``TICKET_UPDATED`` to the upvoters.
* **Dispute:** the same ``404`` / ``403`` → reason 1-500 (``422``) → key format (``422``) and
  owner (``403 MEDIA_KEY_NOT_OWNED``) → a dispute on the resolving work order → ``409
  DISPUTE_EXISTS`` (before the status) → not RESOLVED → ``409 TICKET_INVALID_TRANSITION`` →
  ``DISPUTE`` media row (key used → ``422 media_key``) → ``disputes`` row ``OPEN`` → ``move``.
  No push: managers see the console badge (§20.6, D-M3-31).
* **Decision:** lock the dispute (unknown → ``404 NOT_FOUND``) → reason 1-500 (``422``) → lock
  the ticket → dispute not ``OPEN`` → ``409 DISPUTE_ALREADY_DECIDED`` → ticket not
  DISPUTED_ESCALATED → ``409 TICKET_INVALID_TRANSITION`` → decide → ``move`` → audit → COMMIT →
  ``DISPUTE_DECIDED`` to the reporter, ``TICKET_UPDATED`` to the upvoters.

Lock order of the decision: the dispute row, then the ticket (no other path locks a dispute).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Final, Protocol
from uuid import UUID

from civic.domain.access import (
    CITIZEN,
    DISPUTE_ALREADY_DECIDED,
    DISPUTE_EXISTS,
    MEDIA_KEY_NOT_OWNED,
    NOT_FOUND,
    NOT_TICKET_REPORTER,
    TICKET_NOT_FOUND,
    Caller,
    ConflictError,
    ForbiddenError,
    InvalidInputError,
    NotFoundError,
)
from civic.domain.dedup import CivicNotifier
from civic.domain.geo import LatLng
from civic.domain.media import is_media_key, key_owned_by
from civic.domain.media_rules import MediaSigner
from civic.domain.notifications import pushes_for_move
from civic.domain.ticket_reads import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    CursorKey,
    Photo,
    TicketDetail,
    TicketReadService,
    decode_cursor,
    encode_cursor,
)
from civic.domain.ticket_state_machine import Action, InvalidTransition, plan
from civic.domain.tickets import MediaType, TicketSource, TicketStatus
from civic.domain.workflow import Actor, LockedTicket, PushOutbox, Subscriber, TicketTx, UnitOfWork

RATING_MIN, RATING_MAX = 1, 5
TEXT_MAX = 500

# Audit actions (civic.audit_log.action, §20.2).
DISPUTE_ACCEPTED: Final = "DISPUTE_ACCEPTED"
DISPUTE_REJECTED: Final = "DISPUTE_REJECTED"
TARGET_DISPUTE: Final = "dispute"


class DisputeStatus(StrEnum):
    OPEN = "OPEN"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"


class Decision(StrEnum):
    """The manager's choice in ``POST /disputes/{id}/decision``."""

    ACCEPT = "ACCEPT"
    REJECT = "REJECT"


@dataclass(frozen=True, slots=True)
class _Outcome:
    status: DisputeStatus
    action: Action
    audit: str


_OUTCOMES: Final = {
    Decision.ACCEPT: _Outcome(DisputeStatus.ACCEPTED, Action.ACCEPT_DISPUTE, DISPUTE_ACCEPTED),
    Decision.REJECT: _Outcome(DisputeStatus.REJECTED, Action.REJECT_DISPUTE, DISPUTE_REJECTED),
}


# ---------------------------------------------------------------- read models
@dataclass(frozen=True, slots=True)
class Dispute:
    """``DisputeOut``. Never carries ``raised_by`` or ``decided_by`` (user ids)."""

    id: UUID
    ticket_id: UUID
    work_order_id: UUID
    status: DisputeStatus
    reason: str
    created_at: datetime
    decided_at: datetime | None
    decision_reason: str | None


@dataclass(frozen=True, slots=True)
class DisputeTicket:
    id: UUID
    category_id: int
    status: TicketStatus
    severity: str
    location: LatLng
    landmark_text: str | None
    zone_id: int | None
    upvote_count: int


@dataclass(frozen=True, slots=True)
class DisputeRow:
    """One row of the dispute page query (no photos yet)."""

    dispute: Dispute
    crew_id: int
    ticket: DisputeTicket
    photo_media_id: UUID


@dataclass(frozen=True, slots=True)
class DisputePhotoRow:
    id: UUID
    ticket_id: UUID
    work_order_id: UUID | None
    media_type: MediaType
    storage_key: str
    captured_at: datetime | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class DisputePhotos:
    before: list[Photo]
    after: list[Photo]
    dispute: Photo | None


@dataclass(frozen=True, slots=True)
class DisputeItem:
    dispute: Dispute
    crew_id: int
    ticket: DisputeTicket
    photos: DisputePhotos


@dataclass(frozen=True, slots=True)
class DisputePage:
    items: list[DisputeItem]
    next_cursor: str | None


# ---------------------------------------------------------------- ports
class FeedbackTx(TicketTx, Protocol):
    """The kernel transaction plus the feedback statements (§20.1 extension rule)."""

    async def resolving_work_order(self, ticket_id: UUID) -> UUID | None:
        """The ticket's latest ``COMPLETED`` work order (§20.2)."""
        ...

    async def insert_rating(
        self,
        *,
        work_order_id: UUID,
        rated_by: UUID,
        speed_rating: int,
        quality_rating: int,
        comment: str | None,
    ) -> bool:
        """``False`` when the work order already has a rating."""
        ...

    async def dispute_exists(self, work_order_id: UUID) -> bool: ...

    async def insert_dispute_photo(
        self, *, ticket_id: UUID, work_order_id: UUID, media_key: str, uploaded_by: UUID
    ) -> UUID | None:
        """``DISPUTE`` media row (no location / time); ``None`` when the key is already stored."""
        ...

    async def insert_dispute(
        self,
        *,
        ticket_id: UUID,
        work_order_id: UUID,
        photo_media_id: UUID,
        raised_by: UUID,
        reason: str,
    ) -> Dispute | None:
        """``OPEN`` dispute; ``None`` when the work order already has one (race)."""
        ...

    async def lock_dispute(self, dispute_id: UUID) -> Dispute | None:
        """The dispute ``FOR UPDATE``; ``None`` for an unknown id."""
        ...

    async def decide_dispute(
        self, dispute_id: UUID, status: DisputeStatus, decided_by: UUID, reason: str
    ) -> Dispute: ...


class DisputeReader(Protocol):
    async def page(
        self, status: DisputeStatus, *, limit: int, after: CursorKey | None
    ) -> list[DisputeRow]:
        """Up to ``limit`` disputes with ``status``, newest first (one query)."""
        ...

    async def photos(
        self,
        *,
        ticket_ids: list[UUID],
        work_order_ids: list[UUID],
        photo_ids: list[UUID],
    ) -> list[DisputePhotoRow]:
        """``INITIAL`` photos of the tickets, ``COMPLETION`` photos of the work orders and the
        photos with the given ids, in one query, by ``created_at``."""
        ...


# ---------------------------------------------------------------- input checks
def check_rating(field: str, value: int) -> int:
    if isinstance(value, bool) or not RATING_MIN <= value <= RATING_MAX:
        raise InvalidInputError(field, f"Give a rating from {RATING_MIN} to {RATING_MAX}.")
    return value


def clean_comment(value: str | None) -> str | None:
    """Trimmed; empty → ``None``; longer than 500 → ``422`` (``comment``)."""
    if value is None:
        return None
    value = value.strip()
    if len(value) > TEXT_MAX:
        raise InvalidInputError("comment", f"Keep the comment under {TEXT_MAX + 1} characters.")
    return value or None


def clean_reason(value: str) -> str:
    """Trimmed, 1-500 characters (else ``422``, ``reason``)."""
    value = value.strip()
    if not 1 <= len(value) <= TEXT_MAX:
        raise InvalidInputError("reason", f"Write a reason of 1 to {TEXT_MAX} characters.")
    return value


def _check_key(caller: Caller, media_key: str) -> None:
    if not is_media_key(media_key):
        raise InvalidInputError("media_key", "Use the media_key returned by the upload URL.")
    if not key_owned_by(media_key, caller.sub):
        raise ForbiddenError(MEDIA_KEY_NOT_OWNED, "This photo was not uploaded by you.")


def _actor(caller: Caller) -> Actor:
    return Actor(caller.sub, caller.role)


# ---------------------------------------------------------------- use cases
class FeedbackService:
    def __init__(
        self,
        uow: UnitOfWork[FeedbackTx],
        reads: TicketReadService,
        disputes: DisputeReader,
        signer: MediaSigner,
        notifier: CivicNotifier,
    ) -> None:
        self._uow = uow
        self._reads = reads
        self._disputes = disputes
        self._signer = signer
        self._notifier = notifier

    async def confirm(
        self,
        caller: Caller,
        ticket_id: UUID,
        *,
        speed_rating: int,
        quality_rating: int,
        comment: str | None,
    ) -> TicketDetail:
        outbox = PushOutbox()
        async with self._uow.begin() as tx:
            ticket, subscribers = await _reporter_lock(tx, caller, ticket_id)
            speed = check_rating("speed_rating", speed_rating)
            quality = check_rating("quality_rating", quality_rating)
            comment = clean_comment(comment)
            transition = plan(Action.CONFIRM, ticket.status, caller.role)
            work_order_id = await tx.resolving_work_order(ticket.id)
            if work_order_id is None:  # pragma: no cover - RESOLVED always has one (COMPLETE)
                raise InvalidTransition(ticket.status)
            rated = await tx.insert_rating(
                work_order_id=work_order_id,
                rated_by=caller.sub,
                speed_rating=speed,
                quality_rating=quality,
                comment=comment,
            )
            if not rated:
                raise InvalidTransition(ticket.status)
            moved = await tx.move(ticket, transition, _actor(caller), None)
            outbox.add(*pushes_for_move(ticket.id, moved.status, subscribers, caller.sub))
        await outbox.flush(self._notifier)
        return await self._reads.detail(caller, ticket_id)

    async def dispute(
        self, caller: Caller, ticket_id: UUID, *, reason: str, media_key: str
    ) -> Dispute:
        async with self._uow.begin() as tx:
            ticket, _ = await _reporter_lock(tx, caller, ticket_id)
            reason = clean_reason(reason)
            _check_key(caller, media_key)
            work_order_id = await tx.resolving_work_order(ticket.id)
            if work_order_id is not None and await tx.dispute_exists(work_order_id):
                raise _dispute_exists()
            transition = plan(Action.DISPUTE, ticket.status, caller.role)
            if work_order_id is None:  # pragma: no cover - RESOLVED always has one (COMPLETE)
                raise InvalidTransition(ticket.status)
            photo_id = await tx.insert_dispute_photo(
                ticket_id=ticket.id,
                work_order_id=work_order_id,
                media_key=media_key,
                uploaded_by=caller.sub,
            )
            if photo_id is None:
                raise InvalidInputError("media_key", "This photo was already submitted.")
            dispute = await tx.insert_dispute(
                ticket_id=ticket.id,
                work_order_id=work_order_id,
                photo_media_id=photo_id,
                raised_by=caller.sub,
                reason=reason,
            )
            if dispute is None:
                raise _dispute_exists()
            await tx.move(ticket, transition, _actor(caller), None)
        return dispute

    async def decide(
        self, caller: Caller, dispute_id: UUID, decision: Decision, reason: str
    ) -> Dispute:
        outcome = _OUTCOMES[Decision(decision)]
        outbox = PushOutbox()
        async with self._uow.begin() as tx:
            dispute = await tx.lock_dispute(dispute_id)
            if dispute is None:
                raise NotFoundError(NOT_FOUND, "No dispute with this id.")
            reason = clean_reason(reason)
            ticket = await tx.lock(dispute.ticket_id)
            if ticket is None:  # pragma: no cover - FK, tickets are never deleted
                raise NotFoundError(NOT_FOUND, "No dispute with this id.")
            if dispute.status is not DisputeStatus.OPEN:
                raise ConflictError(
                    DISPUTE_ALREADY_DECIDED, "This dispute has already been decided."
                )
            transition = plan(outcome.action, ticket.status, caller.role)
            decided = await tx.decide_dispute(dispute.id, outcome.status, caller.sub, reason)
            moved = await tx.move(ticket, transition, _actor(caller), reason)
            await tx.audit(
                _actor(caller),
                outcome.audit,
                TARGET_DISPUTE,
                str(dispute.id),
                {"ticket_id": str(ticket.id), "work_order_id": str(dispute.work_order_id)},
            )
            outbox.add(
                *pushes_for_move(
                    ticket.id,
                    moved.status,
                    await tx.subscribers(ticket.id),
                    caller.sub,
                    decision=outcome.status.value,
                )
            )
        await outbox.flush(self._notifier)
        return decided

    async def list_disputes(
        self,
        status: DisputeStatus = DisputeStatus.OPEN,
        *,
        limit: int = DEFAULT_LIMIT,
        cursor: str | None = None,
    ) -> DisputePage:
        if not 1 <= limit <= MAX_LIMIT:
            raise InvalidInputError("limit", f"limit must be between 1 and {MAX_LIMIT}.")
        after = decode_cursor(cursor) if cursor else None
        rows = await self._disputes.page(status, limit=limit + 1, after=after)
        more = len(rows) > limit
        rows = rows[:limit]
        next_cursor = (
            encode_cursor(CursorKey(rows[-1].dispute.created_at, rows[-1].dispute.id))
            if more
            else None
        )
        if not rows:
            return DisputePage(items=[], next_cursor=None)
        photos = await self._disputes.photos(
            ticket_ids=_unique(r.ticket.id for r in rows),
            work_order_ids=_unique(r.dispute.work_order_id for r in rows),
            photo_ids=_unique(r.photo_media_id for r in rows),
        )
        return DisputePage(items=[self._item(row, photos) for row in rows], next_cursor=next_cursor)

    def _item(self, row: DisputeRow, photos: list[DisputePhotoRow]) -> DisputeItem:
        before = [
            self._sign(p)
            for p in photos
            if p.media_type is MediaType.INITIAL and p.ticket_id == row.ticket.id
        ]
        after = [
            self._sign(p)
            for p in photos
            if p.media_type is MediaType.COMPLETION and p.work_order_id == row.dispute.work_order_id
        ]
        own = next((p for p in photos if p.id == row.photo_media_id), None)
        return DisputeItem(
            dispute=row.dispute,
            crew_id=row.crew_id,
            ticket=row.ticket,
            photos=DisputePhotos(
                before=before, after=after, dispute=None if own is None else self._sign(own)
            ),
        )

    def _sign(self, row: DisputePhotoRow) -> Photo:
        signed = self._signer.download_url(row.storage_key)
        return Photo(
            id=row.id,
            media_type=row.media_type.value,
            url=signed.url,
            expires_at=signed.expires_at,
            captured_at=row.captured_at,
            created_at=row.created_at,
        )


async def _reporter_lock(
    tx: FeedbackTx, caller: Caller, ticket_id: UUID
) -> tuple[LockedTicket, list[Subscriber]]:
    """Lock the ticket, then the §17 visibility (``404``) and the reporter check (``403``)."""
    ticket = await tx.lock(ticket_id) if caller.role == CITIZEN else None
    subscribers = [] if ticket is None else await tx.subscribers(ticket.id)
    relation = next((s.source for s in subscribers if s.user_id == caller.sub), None)
    if ticket is None or relation is None:
        raise NotFoundError(TICKET_NOT_FOUND, "No ticket with this id is visible to you.")
    if relation is not TicketSource.REPORTER:
        raise ForbiddenError(NOT_TICKET_REPORTER, "Only the reporter can do this.")
    return ticket, subscribers


def _dispute_exists() -> ConflictError:
    return ConflictError(DISPUTE_EXISTS, "This repair has already been disputed.")


def _unique(values: Iterable[UUID]) -> list[UUID]:
    return list(dict.fromkeys(values))


__all__ = [
    "DISPUTE_ACCEPTED",
    "DISPUTE_REJECTED",
    "RATING_MAX",
    "RATING_MIN",
    "TARGET_DISPUTE",
    "TEXT_MAX",
    "Decision",
    "Dispute",
    "DisputeItem",
    "DisputePage",
    "DisputePhotoRow",
    "DisputePhotos",
    "DisputeReader",
    "DisputeRow",
    "DisputeStatus",
    "DisputeTicket",
    "FeedbackService",
    "FeedbackTx",
    "check_rating",
    "clean_comment",
    "clean_reason",
]
