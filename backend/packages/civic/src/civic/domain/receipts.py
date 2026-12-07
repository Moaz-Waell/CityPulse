"""Intake receipts: the Redis-only result of ``POST /tickets`` (architecture.md §3.E, §17).

``QUEUED`` → ``ACCEPTED`` | ``MERGED`` | ``FAILED``; 24 h TTL, refreshed on every change.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

#: Lifetime of ``civic:receipt:{id}`` and ``civic:idem:{sub}:{key}`` in seconds (24 h).
RECEIPT_TTL_S = 86_400


class ReceiptStatus(StrEnum):
    QUEUED = "QUEUED"
    ACCEPTED = "ACCEPTED"
    MERGED = "MERGED"
    FAILED = "FAILED"


# Failure codes a receipt can end with (architecture.md §17, worker order of checks).
MEDIA_MISSING = "MEDIA_MISSING"
CATEGORY_INACTIVE = "CATEGORY_INACTIVE"
UPVOTE_TARGET_CLOSED = "UPVOTE_TARGET_CLOSED"
INTAKE_FAILED = "INTAKE_FAILED"

FAILURE_CODES: frozenset[str] = frozenset(
    {MEDIA_MISSING, CATEGORY_INACTIVE, UPVOTE_TARGET_CLOSED, INTAKE_FAILED}
)


@dataclass(frozen=True, slots=True)
class Receipt:
    """One receipt as stored in ``civic:receipt:{receipt_id}``.

    ``reporter_id`` is ``None`` only for a receipt that expired and was re-created by the worker
    (``mark_*`` does not know the reporter); ``created_at`` is then the re-creation time.
    """

    receipt_id: UUID
    status: ReceiptStatus
    reporter_id: UUID | None
    ticket_id: UUID | None
    failure_code: str | None
    created_at: datetime | None
    updated_at: datetime | None
