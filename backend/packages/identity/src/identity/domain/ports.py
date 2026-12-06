"""Ports of the Identity session use cases (``typing.Protocol``), implemented in ``adapters``."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any, Protocol
from uuid import UUID

from identity.domain.users import NewUser, User


class UserRepository(Protocol):
    async def get_by_phone(self, phone_number: str) -> User | None: ...

    async def get_by_id(self, user_id: UUID) -> User | None: ...


class AccountRepository(UserRepository, Protocol):
    """User writes for sign-up and password reset (P2-01)."""

    async def create(self, user: NewUser) -> UUID:
        """Insert; raises ``PhoneAlreadyRegisteredError`` on a duplicate phone."""
        ...

    async def set_password_hash(self, user_id: UUID, password_hash: str) -> bool:
        """``False`` if the user does not exist."""
        ...


class RotationStatus(StrEnum):
    ROTATED = "ROTATED"  # old token revoked + new one stored, in one transaction
    REVOKED = "REVOKED"  # the presented token was already revoked: reuse
    EXPIRED = "EXPIRED"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True, slots=True)
class Rotation:
    status: RotationStatus
    user_id: UUID | None = None


class RefreshTokenRepository(Protocol):
    """Refresh tokens are stored as SHA-256 hex only (``refresh_tokens.token_hash``)."""

    async def add(self, user_id: UUID, token_hash: str, expires_at: datetime) -> None: ...

    async def rotate(
        self, old_hash: str, new_hash: str, new_expires_at: datetime, now: datetime
    ) -> Rotation:
        """Atomically revoke ``old_hash`` (if active) and store ``new_hash`` for the same user."""
        ...

    async def revoke(self, user_id: UUID, token_hash: str, now: datetime) -> None:
        """Revoke one token of ``user_id``; no-op if unknown, foreign or already revoked."""
        ...

    async def revoke_all(self, user_id: UUID, now: datetime) -> int:
        """Revoke every active token of the user; returns how many were revoked."""
        ...


class TokenIssuer(Protocol):
    """Signs RS256 access tokens; publishes the public keys (current + previous)."""

    @property
    def access_token_ttl_seconds(self) -> int: ...

    def issue_access_token(self, user: User, now: datetime) -> str: ...

    def public_jwks(self) -> Sequence[Mapping[str, str]]: ...


class PasswordHasher(Protocol):
    async def hash(self, password: str) -> str: ...

    async def verify(self, password_hash: str, password: str) -> bool: ...

    async def verify_dummy(self, password: str) -> None:
        """Verify against a fixed dummy hash: same cost when the phone is unknown (no timing
        oracle for user enumeration)."""
        ...


class AuditLog(Protocol):
    """Insert-only ``audit_log``. ``details`` must hold no password, token or full phone."""

    async def record(
        self,
        action: str,
        *,
        actor_id: UUID | None,
        target_type: str,
        target_id: str | None,
        ip_address: str | None,
        details: Mapping[str, Any],
    ) -> None: ...


class Clock(Protocol):
    def now(self) -> datetime:
        """Timezone-aware UTC."""
        ...
