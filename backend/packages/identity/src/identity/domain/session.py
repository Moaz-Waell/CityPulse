"""Session use cases: login, refresh rotation, logout, current user (ADR-008, D6-2, SAD Table 4.3).

* Access token: RS256, 900 s, signed by the :class:`~identity.domain.ports.TokenIssuer`.
* Refresh token: 256-bit random (``secrets.token_urlsafe(32)``), stored only as SHA-256, valid
  30 days, rotated on every use. Presenting an already revoked token again is **reuse**: every
  refresh token of that user is revoked (D6-2) and the caller gets ``TOKEN_REVOKED``.
* Login is uniform for an unknown phone and a wrong password (same error, an Argon2 verify on
  both paths). ``ACCOUNT_DISABLED`` is only revealed after the password was verified.
* Every refresh reloads ``role``, ``kyc_status`` and ``is_active`` from the store, so a VERIFIED
  KYC result reaches the next access token (D7-2) and a disabled account cannot refresh.
"""

from __future__ import annotations

import hashlib
import secrets
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Final
from uuid import UUID

from identity.domain.ports import (
    AuditLog,
    Clock,
    PasswordHasher,
    RefreshTokenRepository,
    RotationStatus,
    TokenIssuer,
    UserRepository,
)
from identity.domain.users import InvalidPhoneNumberError, User, mask_phone, normalize_phone

REFRESH_TOKEN_TTL: Final = timedelta(days=30)
REFRESH_TOKEN_BYTES: Final = 32  # 256 bits

# audit_log.action values written by this module.
LOGIN_SUCCEEDED: Final = "LOGIN_SUCCEEDED"
LOGIN_FAILED: Final = "LOGIN_FAILED"
REFRESH_TOKEN_REUSED: Final = "REFRESH_TOKEN_REUSED"  # noqa: S105 - audit action


class SessionError(Exception):
    """Base of the session use-case errors (mapped to problem+json by the API layer)."""


class InvalidCredentialsError(SessionError):
    """Unknown phone or wrong password (one error for both: no user enumeration)."""


class AccountDisabledError(SessionError):
    """``users.is_active`` is false."""


class RefreshTokenInvalidError(SessionError):
    """Unknown refresh token."""


class RefreshTokenExpiredError(SessionError):
    """Refresh token past ``expires_at``."""


class RefreshTokenReusedError(SessionError):
    """An already revoked refresh token was presented again; all tokens are now revoked."""


class UserNotFoundError(SessionError):
    """The token's subject no longer exists."""


def hash_refresh_token(token: str) -> str:
    """SHA-256 hex: the only form a refresh token is ever stored or compared in."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_refresh_token() -> str:
    return secrets.token_urlsafe(REFRESH_TOKEN_BYTES)


@dataclass(frozen=True, slots=True)
class TokenPair:
    access_token: str = field(repr=False)
    refresh_token: str = field(repr=False)
    expires_in: int


@dataclass(frozen=True, slots=True)
class LoginResult:
    tokens: TokenPair
    user: User


class SessionService:
    def __init__(
        self,
        *,
        users: UserRepository,
        refresh_tokens: RefreshTokenRepository,
        issuer: TokenIssuer,
        hasher: PasswordHasher,
        audit: AuditLog,
        clock: Clock,
    ) -> None:
        self._users = users
        self._refresh_tokens = refresh_tokens
        self._issuer = issuer
        self._hasher = hasher
        self._audit = audit
        self._clock = clock

    # ------------------------------------------------------------------ login
    async def login(
        self, phone_number: str, password: str, *, ip_address: str | None = None
    ) -> LoginResult:
        try:
            phone: str | None = normalize_phone(phone_number)
        except InvalidPhoneNumberError:
            phone = None
        user = await self._users.get_by_phone(phone) if phone else None

        if user is None:
            await self._hasher.verify_dummy(password)
            await self._failed(None, ip_address, "UNKNOWN_PHONE", phone)
            raise InvalidCredentialsError
        if not await self._hasher.verify(user.password_hash, password):
            await self._failed(user, ip_address, "WRONG_PASSWORD", phone)
            raise InvalidCredentialsError
        if not user.is_active:
            await self._failed(user, ip_address, "ACCOUNT_DISABLED", phone)
            raise AccountDisabledError

        tokens = await self._issue(user)
        await self._audit.record(
            LOGIN_SUCCEEDED,
            actor_id=user.id,
            target_type="user",
            target_id=str(user.id),
            ip_address=ip_address,
            details={"phone": mask_phone(user.phone_number), "role": user.role.value},
        )
        return LoginResult(tokens=tokens, user=user)

    async def _failed(
        self, user: User | None, ip_address: str | None, reason: str, phone: str | None
    ) -> None:
        await self._audit.record(
            LOGIN_FAILED,
            actor_id=user.id if user else None,
            target_type="user",
            target_id=str(user.id) if user else None,
            ip_address=ip_address,
            details={"reason": reason, "phone": mask_phone(phone) if phone else None},
        )

    # ------------------------------------------------------------------ refresh
    async def refresh(self, refresh_token: str) -> TokenPair:
        now = self._clock.now()
        new_token = new_refresh_token()
        rotation = await self._refresh_tokens.rotate(
            hash_refresh_token(refresh_token),
            hash_refresh_token(new_token),
            now + REFRESH_TOKEN_TTL,
            now,
        )
        user_id = rotation.user_id
        if rotation.status is RotationStatus.UNKNOWN or user_id is None:
            raise RefreshTokenInvalidError
        if rotation.status is RotationStatus.EXPIRED:
            raise RefreshTokenExpiredError
        if rotation.status is RotationStatus.REVOKED:
            revoked = await self._refresh_tokens.revoke_all(user_id, now)
            await self._audit.record(
                REFRESH_TOKEN_REUSED,
                actor_id=user_id,
                target_type="user",
                target_id=str(user_id),
                ip_address=None,
                details={"revoked_tokens": revoked},
            )
            raise RefreshTokenReusedError

        user = await self._users.get_by_id(user_id)
        if user is None or not user.is_active:
            await self._refresh_tokens.revoke_all(user_id, now)
            if user is None:
                raise RefreshTokenInvalidError
            raise AccountDisabledError
        access = self._issuer.issue_access_token(user, now)
        return TokenPair(access, new_token, self._issuer.access_token_ttl_seconds)

    # ------------------------------------------------------------------ logout / me / keys
    async def logout(self, user_id: UUID, refresh_token: str) -> None:
        """Revoke the caller's refresh token. Idempotent: unknown or revoked tokens are fine."""
        await self._refresh_tokens.revoke(
            user_id, hash_refresh_token(refresh_token), self._clock.now()
        )

    async def me(self, user_id: UUID) -> User:
        user = await self._users.get_by_id(user_id)
        if user is None:
            raise UserNotFoundError
        return user

    async def issue_tokens(self, user: User) -> TokenPair:
        """Start a session for ``user`` (sign-up, P2-01): same path as a successful login."""
        return await self._issue(user)

    def jwks(self) -> Sequence[Mapping[str, str]]:
        return self._issuer.public_jwks()

    async def _issue(self, user: User) -> TokenPair:
        now = self._clock.now()
        refresh = new_refresh_token()
        await self._refresh_tokens.add(
            user.id, hash_refresh_token(refresh), now + REFRESH_TOKEN_TTL
        )
        access = self._issuer.issue_access_token(user, now)
        return TokenPair(access, refresh, self._issuer.access_token_ttl_seconds)
