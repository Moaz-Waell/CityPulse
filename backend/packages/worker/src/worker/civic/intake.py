"""``civic.intake`` consumer (group ``civic-workers``): a queued report becomes a ticket or an
upvote on one (architecture.md §17 "Worker", SAD Figure 9 steps 31-42, FR-03/04/05, ASR-02).

Order of checks, first terminal result wins:

1. parse ``civic.report.submitted`` v1 → :class:`PermanentError` if malformed;
2. a ticket already holds this ``intake_receipt_id`` → ``ACCEPTED`` with it (redelivery);
3. ``HEAD`` every photo → ``FAILED MEDIA_MISSING`` (storage unreachable → raise, retried);
4. category (upvote: the target's) active, department too → else ``FAILED CATEGORY_INACTIVE``;
   an upvote of an unknown ticket has no category → ``FAILED UPVOTE_TARGET_CLOSED``;
5. one READ COMMITTED transaction: advisory locks on the 3 x 3 geohash-7 cells (sorted), step 2
   again under the locks, then target ``FOR UPDATE`` / the 30 m query, :func:`decide`, writes;
6. after COMMIT: receipt, then ``notify.push`` (``dedupe_key`` = receipt id). A Redis error here
   raises (no XACK); the redelivery takes step 2 or repeats the same no-op merge.

Terminal failures write no row and are ACKed. Dead letters (bad payload, 5 failed deliveries)
end as ``FAILED INTAKE_FAILED`` + push via ``on_dead``. One log line per message
(``civic intake done``): receipt id, outcome, ticket ref, duration, lock cell count — never a
location, a storage key or a URL.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from citypulse_common.streams import Envelope
from civic.adapters.intake_repository import SqlIntakeRepository
from civic.domain.dedup import (
    CivicNotifier,
    Decision,
    DecisionKind,
    IntakeRepository,
    MediaInspector,
    NewTicket,
    decide,
    intake_category,
    intake_lock_keys,
    needs_nearby,
)
from civic.domain.intake import GROUP, MESSAGE_TYPE, STREAM, IntakeMessage
from civic.domain.media import is_media_key
from civic.domain.notifications import push_for
from civic.domain.ports import ReceiptStore
from civic.domain.receipts import (
    CATEGORY_INACTIVE,
    INTAKE_FAILED,
    MEDIA_MISSING,
    UPVOTE_TARGET_CLOSED,
    ReceiptStatus,
)
from civic.domain.tickets import ticket_ref
from worker.runtime import Consumer, HandlerContext, PermanentError

DEFAULT_CONCURRENCY = 4

logger = logging.getLogger("worker.civic")


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class IntakeDeps:
    receipts: ReceiptStore
    media: MediaInspector
    notifier: CivicNotifier
    now: Callable[[], datetime] = field(default=_utc_now)


@dataclass(frozen=True)
class IntakeOutcome:
    status: ReceiptStatus  # ACCEPTED | MERGED | FAILED
    ticket_id: UUID | None
    failure_code: str | None

    @classmethod
    def accepted(cls, ticket_id: UUID) -> IntakeOutcome:
        return cls(ReceiptStatus.ACCEPTED, ticket_id, None)

    @classmethod
    def merged(cls, ticket_id: UUID) -> IntakeOutcome:
        return cls(ReceiptStatus.MERGED, ticket_id, None)

    @classmethod
    def failed(cls, failure_code: str) -> IntakeOutcome:
        return cls(ReceiptStatus.FAILED, None, failure_code)


class ReceiptConflictError(Exception):
    """The ticket insert hit an existing receipt id that the re-read could not see. Retried."""


def parse(envelope: Envelope) -> IntakeMessage:
    if envelope.type != MESSAGE_TYPE:
        raise PermanentError("unexpected message type")
    try:
        return IntakeMessage.from_data(envelope.data)
    except ValueError as exc:  # the kernel's messages name fields, never values
        raise PermanentError(str(exc)) from None


async def handle_intake(
    envelope: Envelope,
    ctx: HandlerContext,
    deps: IntakeDeps,
    *,
    repository: IntakeRepository | None = None,
) -> IntakeOutcome:
    """Handle one entry. ``repository`` defaults to SQL on ``ctx.engine`` (tests pass a fake)."""
    started = time.perf_counter()
    message = parse(envelope)
    repo = repository if repository is not None else SqlIntakeRepository(ctx.engine)
    outcome, lock_cells = await _resolve(message, repo, deps)
    await _settle(message, outcome, deps)
    ctx.logger.info(
        "civic intake done",
        extra={
            "receipt_id": str(message.receipt_id),
            "outcome": outcome.status.value,
            "ticket_ref": None if outcome.ticket_id is None else ticket_ref(outcome.ticket_id),
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            "lock_cells": lock_cells,
        },
    )
    return outcome


async def _resolve(
    message: IntakeMessage, repo: IntakeRepository, deps: IntakeDeps
) -> tuple[IntakeOutcome, int]:
    """Steps 2-5. Returns the outcome and the number of lock keys taken (0 if no transaction)."""
    existing = await repo.ticket_for_receipt(message.receipt_id)
    if existing is not None:
        return IntakeOutcome.accepted(existing), 0
    if message.media_keys and not await deps.media.all_ready(message.media_keys):
        return IntakeOutcome.failed(MEDIA_MISSING), 0
    target = None
    if message.upvote_ticket_id is not None:
        target = await repo.upvote_target(message.upvote_ticket_id)
    category_id = intake_category(message, target)
    if category_id is None:  # upvote of an unknown ticket, with or without photos
        return IntakeOutcome.failed(UPVOTE_TARGET_CLOSED), 0
    if not await repo.category_active(category_id):
        return IntakeOutcome.failed(CATEGORY_INACTIVE), 0

    lat, lng = message.location.lat, message.location.lng
    keys = intake_lock_keys(category_id, lat, lng)
    async with repo.transaction(keys) as tx:
        existing = await tx.ticket_for_receipt(message.receipt_id)
        if existing is not None:  # a concurrent delivery of this entry committed first
            return IntakeOutcome.accepted(existing), len(keys)
        if message.upvote_ticket_id is not None:
            target = await tx.lock_target(message.upvote_ticket_id)
        nearby = None
        if needs_nearby(message, target):
            nearby = await tx.find_open_nearby(lat=lat, lng=lng, category_id=category_id)
        decision = decide(message, target, nearby)

        if decision.kind is DecisionKind.MERGE and decision.ticket_id is not None:
            if await tx.merge(
                decision.ticket_id, user_id=message.reporter_id, media_keys=message.media_keys
            ):
                return IntakeOutcome.merged(decision.ticket_id), len(keys)
            # The match closed meanwhile (P5 closes tickets outside these locks): report anew,
            # unless there are no photos to report with.
            if not message.media_keys:
                return IntakeOutcome.failed(UPVOTE_TARGET_CLOSED), len(keys)
            decision = Decision.new_ticket(category_id)

        if decision.kind is DecisionKind.NEW_TICKET and decision.category_id is not None:
            ticket_id = await tx.insert_ticket(
                NewTicket(
                    receipt_id=message.receipt_id,
                    reporter_id=message.reporter_id,
                    category_id=decision.category_id,
                    lat=lat,
                    lng=lng,
                    landmark_text=message.landmark_text,
                    media_keys=message.media_keys,
                )
            )
            if ticket_id is None:  # intake_receipt_id conflict: treat as step 2
                ticket_id = await tx.ticket_for_receipt(message.receipt_id)
                if ticket_id is None:
                    raise ReceiptConflictError
            return IntakeOutcome.accepted(ticket_id), len(keys)

        return IntakeOutcome.failed(decision.failure_code or UPVOTE_TARGET_CLOSED), len(keys)


async def _settle(message: IntakeMessage, outcome: IntakeOutcome, deps: IntakeDeps) -> None:
    """After COMMIT: receipt, then push. Errors propagate (no XACK, redelivery is a no-op)."""
    rid = message.receipt_id
    if outcome.status is ReceiptStatus.FAILED:
        await deps.receipts.mark_failed(rid, outcome.failure_code or INTAKE_FAILED)
    elif outcome.ticket_id is not None and outcome.status is ReceiptStatus.MERGED:
        await deps.receipts.mark_merged(rid, outcome.ticket_id)
    elif outcome.ticket_id is not None:
        await deps.receipts.mark_accepted(rid, outcome.ticket_id)
    push = push_for(outcome.status, outcome.ticket_id, outcome.failure_code)
    await deps.notifier.push(
        user_id=message.reporter_id,
        template=push.template,
        params=push.params,
        deep_link=push.deep_link,
        dedupe_key=str(rid),
    )


def _uuid_or_none(value: Any) -> UUID | None:
    if not isinstance(value, str):
        return None
    try:
        return UUID(value)
    except ValueError:
        return None


async def mark_dead(
    envelope: Envelope, deps: IntakeDeps, repository: IntakeRepository | None = None
) -> None:
    """``on_dead``: receipt ``FAILED INTAKE_FAILED`` + push. Best effort, never raises.

    The reporter comes from the payload or, if that is unreadable, from the receipt hash. A
    receipt that already says ``ACCEPTED``/``MERGED`` is left alone (the ticket was committed;
    only a later step failed). With ``repository``, work the last delivery committed before it
    died is found without a schema change, first match wins:

    (a) a ticket already holds one of the message's photos → ``MERGED`` with that ticket
        (``ACCEPTED`` if that ticket's ``intake_receipt_id`` is this receipt: it created it);
    (b) an upvote whose submitter is already subscribed to the target → ``MERGED`` with it;
    (c) a ticket holds this ``intake_receipt_id`` → ``ACCEPTED``;
    otherwise ``FAILED INTAKE_FAILED``."""
    try:
        data = envelope.data if isinstance(envelope.data, dict) else {}
        receipt_id = _uuid_or_none(data.get("receipt_id"))
        if receipt_id is None:
            logger.warning("civic intake dead letter without receipt id")
            return
        receipt = await deps.receipts.get(receipt_id)
        if receipt is not None and receipt.status in (ReceiptStatus.ACCEPTED, ReceiptStatus.MERGED):
            logger.warning(
                "civic intake dead letter after commit", extra={"receipt_id": str(receipt_id)}
            )
            return
        reporter_id = _uuid_or_none(data.get("reporter_id"))
        if reporter_id is None and receipt is not None:
            reporter_id = receipt.reporter_id
        outcome = await _committed(repository, receipt_id, data, reporter_id)
        if outcome is None:
            outcome = IntakeOutcome.failed(INTAKE_FAILED)
            await deps.receipts.mark_failed(receipt_id, INTAKE_FAILED)
        elif outcome.ticket_id is not None and outcome.status is ReceiptStatus.MERGED:
            await deps.receipts.mark_merged(receipt_id, outcome.ticket_id)
        elif outcome.ticket_id is not None:
            await deps.receipts.mark_accepted(receipt_id, outcome.ticket_id)
        if reporter_id is None:
            logger.warning(
                "civic intake dead letter without reporter", extra={"receipt_id": str(receipt_id)}
            )
            return
        push = push_for(outcome.status, outcome.ticket_id, outcome.failure_code)
        await deps.notifier.push(
            user_id=reporter_id,
            template=push.template,
            params=push.params,
            deep_link=push.deep_link,
            dedupe_key=str(receipt_id),
        )
        logger.warning(
            "civic intake dead letter settled",
            extra={"receipt_id": str(receipt_id), "outcome": outcome.status.value},
        )
    except Exception as exc:
        logger.error("civic intake on_dead failed", extra={"error": type(exc).__name__})


def _media_keys(data: dict[str, Any]) -> list[str]:
    """Well-formed photo keys of a payload that may not parse as a whole."""
    value = data.get("media_keys")
    if not isinstance(value, list):
        return []
    return [k for k in value if isinstance(k, str) and is_media_key(k)]


async def _committed(
    repository: IntakeRepository | None,
    receipt_id: UUID,
    data: dict[str, Any],
    reporter_id: UUID | None,
) -> IntakeOutcome | None:
    """Steps (a)-(c) of :func:`mark_dead`. A database error counts as "nothing committed"."""
    if repository is None:
        return None
    try:
        linked = await repository.ticket_with_media(_media_keys(data))  # (a)
        if linked is not None:
            if linked.intake_receipt_id == receipt_id:
                return IntakeOutcome.accepted(linked.ticket_id)
            return IntakeOutcome.merged(linked.ticket_id)
        target = _uuid_or_none(data.get("upvote_ticket_id"))  # (b)
        if (
            target is not None
            and reporter_id is not None
            and await repository.is_subscribed(target, reporter_id)
        ):
            return IntakeOutcome.merged(target)
        created = await repository.ticket_for_receipt(receipt_id)  # (c)
        return None if created is None else IntakeOutcome.accepted(created)
    except Exception as exc:
        logger.warning(
            "civic intake dead letter lookup failed", extra={"error": type(exc).__name__}
        )
        return None


def build_intake_consumer(
    deps: IntakeDeps,
    *,
    concurrency: int = DEFAULT_CONCURRENCY,
    repository: IntakeRepository | None = None,
) -> Consumer:
    """``civic.intake`` / ``civic-workers`` with ``on_dead`` wired. Read-ahead = concurrency, so
    a killed worker costs at most that many extra deliveries. ``repository`` (production: SQL on
    the civic pool) is used by the handler and lets ``on_dead`` see an already committed ticket;
    without it the handler builds one on ``ctx.engine`` and ``on_dead`` only marks FAILED."""

    async def handle(envelope: Envelope, ctx: HandlerContext) -> None:
        await handle_intake(envelope, ctx, deps, repository=repository)

    async def on_dead(envelope: Envelope) -> None:
        await mark_dead(envelope, deps, repository)

    return Consumer(
        STREAM, GROUP, handle, concurrency=concurrency, batch=concurrency, on_dead=on_dead
    )


__all__ = [
    "DEFAULT_CONCURRENCY",
    "IntakeDeps",
    "IntakeOutcome",
    "ReceiptConflictError",
    "build_intake_consumer",
    "handle_intake",
    "mark_dead",
    "parse",
]
