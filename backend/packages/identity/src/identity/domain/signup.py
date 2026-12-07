"""Citizen sign-up and password reset through an OTP (SAD Table 4.3, architecture.md §15).

* Sign-up: OTP (purpose SIGNUP, same phone) → password policy → CITIZEN / UNVERIFIED user with
  ``phone_verified_at = now`` → tokens through :meth:`SessionService.issue_tokens` → audit
  ``SIGNUP`` (no phone in ``details``).
* Reset: OTP (purpose RESET) → policy → new Argon2id hash → every refresh token revoked → audit
  ``PASSWORD_RESET``. Also how staff created with an unusable hash set their first password.
  A RESET OTP issued for an unknown phone has no user → :class:`OtpInvalidError`.

The password policy is checked before the OTP so a weak password does not burn an attempt.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final
from uuid import UUID

from identity.domain.otp import OtpInvalidError, OtpPurpose, OtpService
from identity.domain.passwords import check_password_policy
from identity.domain.ports import (
    AccountRepository,
    AuditLog,
    Clock,
    PasswordHasher,
    RefreshTokenRepository,
)
from identity.domain.session import SessionService, TokenPair
from identity.domain.users import KycStatus, NewUser, Role, User, clean_full_name

SIGNUP: Final = "SIGNUP"
PASSWORD_RESET: Final = "PASSWORD_RESET"  # noqa: S105 - audit action


@dataclass(frozen=True, slots=True)
class SignupResult:
    user: User
    tokens: TokenPair


class SignupService:
    def __init__(
        self,
        *,
        otp: OtpService,
        accounts: AccountRepository,
        refresh_tokens: RefreshTokenRepository,
        sessions: SessionService,
        hasher: PasswordHasher,
        audit: AuditLog,
        clock: Clock,
    ) -> None:
        self._otp = otp
        self._accounts = accounts
        self._refresh_tokens = refresh_tokens
        self._sessions = sessions
        self._hasher = hasher
        self._audit = audit
        self._clock = clock

    async def signup(
        self,
        *,
        otp_id: UUID,
        code: str,
        full_name: str,
        phone_number: str,
        password: str,
        ip_address: str | None = None,
    ) -> SignupResult:
        """``phone_number`` is E.164. Raises ``WeakPasswordError``, ``InvalidFullNameError``,
        the OTP errors and ``PhoneAlreadyRegisteredError``."""
        name = clean_full_name(full_name)
        check_password_policy(password)
        await self._otp.verify(otp_id, code, OtpPurpose.SIGNUP, phone_number)

        password_hash = await self._hasher.hash(password)
        user_id = await self._accounts.create(
            NewUser(
                id=None,
                phone_number=phone_number,
                full_name=name,
                password_hash=password_hash,
                role=Role.CITIZEN,
                kyc_status=KycStatus.UNVERIFIED,
                phone_verified_at=self._clock.now(),
            )
        )
        user = await self._accounts.get_by_id(user_id)
        if user is None:  # pragma: no cover - just inserted
            raise RuntimeError("created user not found")
        tokens = await self._sessions.issue_tokens(user)
        await self._audit.record(
            SIGNUP,
            actor_id=user.id,
            target_type="user",
            target_id=str(user.id),
            ip_address=ip_address,
            details={"role": user.role.value},
        )
        return SignupResult(user=user, tokens=tokens)

    async def reset_password(
        self, *, otp_id: UUID, code: str, new_password: str, ip_address: str | None = None
    ) -> None:
        check_password_policy(new_password)
        record = await self._otp.verify(otp_id, code, OtpPurpose.RESET)
        user = await self._accounts.get_by_phone(record.phone_number)
        if user is None:  # OTP issued for an unknown phone (no enumeration at request time)
            raise OtpInvalidError
        await self._accounts.set_password_hash(user.id, await self._hasher.hash(new_password))
        revoked = await self._refresh_tokens.revoke_all(user.id, self._clock.now())
        await self._audit.record(
            PASSWORD_RESET,
            actor_id=user.id,
            target_type="user",
            target_id=str(user.id),
            ip_address=ip_address,
            details={"revoked_tokens": revoked},
        )
