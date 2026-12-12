"""Who is calling and how a civic use case says no (pure Python, no HTTP).

The controllers build a :class:`Caller` from the verified JWT and map :class:`CivicError`
subclasses to problem+json (403 / 404 / 409 / 422 / 503) with the error's ``code`` and any
extension members (``current_status``, ``distance_m``).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

CITIZEN = "CITIZEN"
WORKER = "WORKER"
DISPATCHER = "DISPATCHER"
MANAGER = "MANAGER"
STAFF_ROLES = frozenset({DISPATCHER, MANAGER})
VERIFIED = "VERIFIED"

# Error codes (SAD Table 4.4, architecture.md §17).
AUTH_ROLE_FORBIDDEN = "AUTH_ROLE_FORBIDDEN"
KYC_REQUIRED = "KYC_REQUIRED"
NOT_TICKET_REPORTER = "NOT_TICKET_REPORTER"
NOT_ASSIGNED_CREW = "NOT_ASSIGNED_CREW"
MEDIA_KEY_NOT_OWNED = "MEDIA_KEY_NOT_OWNED"
VALIDATION_FAILED = "VALIDATION_FAILED"
IDEMPOTENCY_KEY_REUSED = "IDEMPOTENCY_KEY_REUSED"
INTAKE_UNAVAILABLE = "INTAKE_UNAVAILABLE"
SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"
RECEIPT_NOT_FOUND = "RECEIPT_NOT_FOUND"
TICKET_NOT_FOUND = "TICKET_NOT_FOUND"
# Phase 5 workflow / feedback (SAD Table 4.4, architecture.md §20.3-§20.4).
NOT_FOUND = "NOT_FOUND"
TICKET_INVALID_TRANSITION = "TICKET_INVALID_TRANSITION"
ACTIVE_WORK_ORDER_EXISTS = "ACTIVE_WORK_ORDER_EXISTS"
CREW_INACTIVE = "CREW_INACTIVE"
OUTSIDE_GEOFENCE = "OUTSIDE_GEOFENCE"
PHOTO_TOO_OLD = "PHOTO_TOO_OLD"
DISPUTE_EXISTS = "DISPUTE_EXISTS"
DISPUTE_ALREADY_DECIDED = "DISPUTE_ALREADY_DECIDED"
# Phase 6 admin config (SAD Table 4.4, architecture.md §21.1).
CODE_ALREADY_EXISTS = "CODE_ALREADY_EXISTS"
INVALID_GEOMETRY = "INVALID_GEOMETRY"


@dataclass(frozen=True, slots=True)
class Caller:
    """The signed-in user (JWT ``sub``, ``role``, ``kyc_status``); civic never needs the phone."""

    sub: UUID
    role: str
    kyc_status: str

    @property
    def is_verified_citizen(self) -> bool:
        return self.role == CITIZEN and self.kyc_status == VERIFIED


class CivicError(Exception):
    """Base of the use-case refusals. ``detail`` is shown to users: never put input in it."""

    def __init__(self, code: str, detail: str, **extensions: Any) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail
        #: Extra problem members (JSON values, never PII), e.g. ``current_status``.
        self.extensions: dict[str, Any] = extensions


class ForbiddenError(CivicError):
    """→ 403."""


class NotFoundError(CivicError):
    """→ 404 (also used where telling "exists but not yours" would leak)."""


class ConflictError(CivicError):
    """→ 409 (illegal state transition, duplicates). ``extensions`` become problem members."""


class InvalidInputError(CivicError):
    """→ 422. ``field`` = bare field path (``category_id``, ``location``, ``cursor``).

    ``extensions`` become problem members (``OUTSIDE_GEOFENCE`` carries ``distance_m``).
    """

    def __init__(
        self,
        field: str,
        detail: str,
        code: str = VALIDATION_FAILED,
        extensions: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(code, detail, **(extensions or {}))
        self.field = field


class UnavailableError(CivicError):
    """→ 503, retryable; ``retry_after_s`` becomes the ``Retry-After`` header."""

    def __init__(self, code: str, detail: str, retry_after_s: int = 5) -> None:
        super().__init__(code, detail)
        self.retry_after_s = retry_after_s
