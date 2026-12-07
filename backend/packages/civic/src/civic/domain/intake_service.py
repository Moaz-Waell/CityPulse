"""``POST /tickets``: validate a report or upvote and queue it with its receipt (FR-03, FR-05).

Rules (architecture.md §17 "POST /tickets validation"): CITIZEN + ``VERIFIED``; exactly one of
``category_id`` / ``upvote_ticket_id``; report = 1-3 ``media_keys``, upvote = 0-3, no
duplicates; ``landmark_text`` trimmed, at most 200 characters, empty → ``null``; location inside
Egypt; every key owned by the caller (``403 MEDIA_KEY_NOT_OWNED``); ``category_id`` active.
The API never looks up ``upvote_ticket_id`` (the worker does).

Idempotency (D6-10): ``body_hash`` = SHA-256 of the *normalised* body as canonical JSON. The
receipt id is created before the queue call; the queue claims the key, writes the ``QUEUED``
receipt and adds the stream entry in one atomic step, or tells us that the key was already used
(same hash → the first receipt, nothing queued; other hash → ``IDEMPOTENCY_KEY_REUSED``).
"""

from __future__ import annotations

import logging
import math
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Protocol
from uuid import UUID, uuid4

from citypulse_common.idempotency import body_hash
from civic.domain.access import (
    IDEMPOTENCY_KEY_REUSED,
    INTAKE_UNAVAILABLE,
    KYC_REQUIRED,
    MEDIA_KEY_NOT_OWNED,
    RECEIPT_NOT_FOUND,
    SERVICE_UNAVAILABLE,
    Caller,
    ForbiddenError,
    InvalidInputError,
    NotFoundError,
    UnavailableError,
)
from civic.domain.categories import CategoryService
from civic.domain.geo import LatLng, in_egypt
from civic.domain.intake import MAX_MEDIA, IntakeMessage
from civic.domain.media import is_media_key, key_owned_by
from civic.domain.receipts import Receipt

logger = logging.getLogger("civic.intake")

LANDMARK_MAX = 200
RETRY_AFTER_S = 5


def normalise_landmark(text: str | None) -> str | None:
    if text is None:
        return None
    text = text.strip()
    return text or None


@dataclass(frozen=True, slots=True)
class Submission:
    """The validated request body (field names = SAD §4.9 ``TicketSubmission``)."""

    category_id: int | None
    upvote_ticket_id: UUID | None
    location: LatLng
    landmark_text: str | None
    media_keys: tuple[str, ...]

    def normalised(self) -> Submission:
        return Submission(
            category_id=self.category_id,
            upvote_ticket_id=self.upvote_ticket_id,
            location=LatLng(float(self.location.lat), float(self.location.lng)),
            landmark_text=normalise_landmark(self.landmark_text),
            media_keys=tuple(self.media_keys),
        )

    def canonical(self) -> dict[str, Any]:
        """The hashed form: every field, ``null`` where absent, floats for coordinates."""
        return {
            "category_id": self.category_id,
            "upvote_ticket_id": None
            if self.upvote_ticket_id is None
            else str(self.upvote_ticket_id),
            "location": {"lat": float(self.location.lat), "lng": float(self.location.lng)},
            "landmark_text": self.landmark_text,
            "media_keys": list(self.media_keys),
        }


class EnqueueOutcome(StrEnum):
    NEW = "new"  # key claimed, receipt QUEUED, stream entry added
    REPLAY = "replay"  # same key + same body: the first receipt, nothing added
    REUSED = "reused"  # same key + another body


@dataclass(frozen=True, slots=True)
class EnqueueResult:
    outcome: EnqueueOutcome
    receipt_id: UUID | None


class IntakeQueueError(Exception):
    """The queue (Redis) could not be reached or failed. Never carries PII."""


class IntakeQueue(Protocol):
    async def enqueue(
        self,
        *,
        user_id: UUID,
        idempotency_key: UUID,
        body_hash: str,
        message: IntakeMessage,
    ) -> EnqueueResult:
        """Atomically claim the key, write the QUEUED receipt and add the stream entry.

        Raises :class:`IntakeQueueError` when the queue is unavailable.
        """
        ...


@dataclass(frozen=True, slots=True)
class Queued:
    receipt_id: UUID
    replayed: bool


class IntakeService:
    def __init__(
        self,
        queue: IntakeQueue,
        categories: CategoryService,
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        new_id: Callable[[], UUID] = uuid4,
    ) -> None:
        self._queue = queue
        self._categories = categories
        self._clock = clock
        self._new_id = new_id

    async def submit(self, caller: Caller, submission: Submission, idempotency_key: UUID) -> Queued:
        if not caller.is_verified_citizen:
            raise ForbiddenError(
                KYC_REQUIRED, "Verify your National ID in the app before reporting."
            )
        body = submission.normalised()
        self._validate(caller, body)
        if body.category_id is not None:
            await self._categories.require_active(body.category_id)

        receipt_id = self._new_id()
        message = IntakeMessage(
            receipt_id=receipt_id,
            reporter_id=caller.sub,
            category_id=body.category_id,
            location=body.location,
            landmark_text=body.landmark_text,
            media_keys=body.media_keys,
            upvote_ticket_id=body.upvote_ticket_id,
            submitted_at=self._clock(),
        )
        try:
            result = await self._queue.enqueue(
                user_id=caller.sub,
                idempotency_key=idempotency_key,
                body_hash=body_hash(body.canonical()),
                message=message,
            )
        except IntakeQueueError:
            logger.warning("intake queue unavailable")
            raise UnavailableError(
                INTAKE_UNAVAILABLE,
                "Reports cannot be accepted right now. Try again in a few seconds.",
                retry_after_s=RETRY_AFTER_S,
            ) from None

        kind = "report" if message.is_report else "upvote"
        if result.outcome is EnqueueOutcome.REUSED or result.receipt_id is None:
            raise InvalidInputError(
                "Idempotency-Key",
                "This Idempotency-Key was already used for a different submission.",
                code=IDEMPOTENCY_KEY_REUSED,
            )
        replayed = result.outcome is EnqueueOutcome.REPLAY
        logger.info(
            "ticket submission replayed" if replayed else "ticket submission queued",
            extra={
                "receipt_id": str(result.receipt_id),
                "kind": kind,
                "photos": len(body.media_keys),
            },
        )
        return Queued(receipt_id=result.receipt_id, replayed=replayed)

    @staticmethod
    def _validate(caller: Caller, body: Submission) -> None:
        if (body.category_id is None) == (body.upvote_ticket_id is None):
            raise InvalidInputError(
                "category_id", "Send either category_id (report) or upvote_ticket_id (upvote)."
            )
        if body.category_id is not None and body.category_id < 1:
            raise InvalidInputError("category_id", "Choose one of the active categories.")
        low = 1 if body.category_id is not None else 0
        if not low <= len(body.media_keys) <= MAX_MEDIA:
            raise InvalidInputError(
                "media_keys", f"Attach {low} to {MAX_MEDIA} photos to this submission."
            )
        if len(set(body.media_keys)) != len(body.media_keys):
            raise InvalidInputError("media_keys", "The same photo is attached twice.")
        if body.landmark_text is not None and len(body.landmark_text) > LANDMARK_MAX:
            raise InvalidInputError("landmark_text", f"Use at most {LANDMARK_MAX} characters.")
        lat, lng = body.location.lat, body.location.lng
        if not (math.isfinite(lat) and math.isfinite(lng) and in_egypt(lat, lng)):
            raise InvalidInputError("location", "The location must be inside Egypt.")
        for key in body.media_keys:
            if not is_media_key(key):
                raise InvalidInputError("media_keys", "A photo key is malformed.")
        for key in body.media_keys:
            if not key_owned_by(key, caller.sub):
                raise ForbiddenError(MEDIA_KEY_NOT_OWNED, "A photo key does not belong to you.")


# ---------------------------------------------------------------- receipts (GET /receipts/{id})
class ReceiptReader(Protocol):
    async def get(self, receipt_id: UUID) -> Receipt | None:
        """The receipt, ``None`` if unknown or expired; :class:`IntakeQueueError` if unreachable."""
        ...


class ReceiptQueryService:
    def __init__(self, receipts: ReceiptReader) -> None:
        self._receipts = receipts

    async def get(self, caller: Caller, receipt_id: UUID) -> Receipt:
        """The caller's receipt; not theirs, unknown or older than 24 h → ``RECEIPT_NOT_FOUND``."""
        try:
            receipt = await self._receipts.get(receipt_id)
        except IntakeQueueError:
            raise UnavailableError(
                SERVICE_UNAVAILABLE, "Receipts cannot be read right now. Try again shortly."
            ) from None
        if receipt is None or receipt.reporter_id != caller.sub:
            raise NotFoundError(RECEIPT_NOT_FOUND, "No receipt with this id is available to you.")
        return receipt
