"""Who is calling and how a civic use case says no (pure Python, no HTTP).

The controllers build a :class:`Caller` from the verified JWT and map :class:`CivicError`
subclasses to problem+json (403 / 404 / 422 / 503) with the error's ``code``.
"""

from __future__ import annotations

from dataclasses import dataclass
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

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail


class ForbiddenError(CivicError):
    """→ 403."""


class NotFoundError(CivicError):
    """→ 404 (also used where telling "exists but not yours" would leak)."""


class InvalidInputError(CivicError):
    """→ 422. ``field`` = bare field path (``category_id``, ``location``, ``cursor``)."""

    def __init__(self, field: str, detail: str, code: str = VALIDATION_FAILED) -> None:
        super().__init__(code, detail)
        self.field = field


class UnavailableError(CivicError):
    """→ 503, retryable; ``retry_after_s`` becomes the ``Retry-After`` header."""

    def __init__(self, code: str, detail: str, retry_after_s: int = 5) -> None:
        super().__init__(code, detail)
        self.retry_after_s = retry_after_s
