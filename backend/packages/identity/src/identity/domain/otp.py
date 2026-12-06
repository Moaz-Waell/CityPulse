"""One-time codes for sign-up and password reset (architecture.md §15, D-M3-25, D6-8).

Request (``POST /otp/request``):

* 6 random digits (``secrets``), stored only as an Argon2id hash, valid 300 s.
* Limits, checked under a per-phone lock in the same transaction as the insert: 60 s between
  codes for the same phone + purpose, 5 codes per phone per hour → :class:`OtpLimitError`.
* ``SIGNUP`` for a registered phone → :class:`PhoneAlreadyRegisteredError`.
* ``RESET`` for an unknown phone stores a normal row (hash of a random code that is never sent)
  and applies the same limits, but publishes nothing. Status codes are therefore identical for
  known and unknown phones; the later reset fails with ``OTP_INVALID`` (no user).
* The SMS job is published **before** the row commits: Redis down → rollback → 503.

Verify (``POST /signup``, ``POST /auth/password-reset``), first failure wins:

1. unknown id, consumed, wrong purpose or phone mismatch → :class:`OtpInvalidError`
2. ``attempt_count >= 5`` → :class:`OtpAttemptsExceededError`
3. expired → :class:`OtpExpiredError`
4. each try atomically reserves one of the 5 attempts before the Argon2 verify (parallel guesses
   cannot exceed 5); a wrong code → ``OtpInvalidError``, or ``OtpAttemptsExceededError`` when
   that try used the 5th attempt. A correct code consumes the OTP (conditional on not consumed).
"""

from __future__ import annotations

import secrets
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Final, Protocol
from uuid import UUID, uuid4

from identity.domain.jobs import OTP_RESET, OTP_SIGNUP, Jobs
from identity.domain.ports import Clock, PasswordHasher, UserRepository
from identity.domain.users import PhoneAlreadyRegisteredError

CODE_DIGITS: Final = 6
OTP_TTL: Final = timedelta(seconds=300)
RESEND_AFTER: Final = timedelta(seconds=60)
HOURLY_WINDOW: Final = timedelta(hours=1)
MAX_CODES_PER_HOUR: Final = 5
MAX_ATTEMPTS: Final = 5


class OtpPurpose(StrEnum):
    SIGNUP = "SIGNUP"
    RESET = "RESET"


_TEMPLATES: Final = {OtpPurpose.SIGNUP: OTP_SIGNUP, OtpPurpose.RESET: OTP_RESET}


def new_code() -> str:
    return f"{secrets.randbelow(10**CODE_DIGITS):0{CODE_DIGITS}d}"


@dataclass(frozen=True, slots=True)
class OtpRecord:
    id: UUID
    phone_number: str = field(repr=False)
    purpose: str
    code_hash: str = field(repr=False)
    attempt_count: int
    expires_at: datetime
    consumed_at: datetime | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class OtpUsage:
    """Codes already issued to one phone: for the 60 s and hourly limits."""

    last_same_purpose_at: datetime | None
    sent_last_hour: int
    oldest_last_hour_at: datetime | None


class OtpPhoneSession(Protocol):
    """One transaction holding a per-phone lock. Commits on normal exit, rolls back on error."""

    async def usage(self, purpose: str, now: datetime) -> OtpUsage: ...

    async def add(
        self,
        *,
        otp_id: UUID,
        purpose: str,
        code_hash: str,
        created_at: datetime,
        expires_at: datetime,
    ) -> None: ...


class OtpRepository(Protocol):
    def for_phone(self, phone_number: str) -> AbstractAsyncContextManager[OtpPhoneSession]: ...

    async def get(self, otp_id: UUID) -> OtpRecord | None: ...

    async def reserve_attempt(self, otp_id: UUID, max_attempts: int) -> int | None:
        """``attempt_count += 1`` if below ``max_attempts`` and not consumed; the new count, or
        ``None`` when nothing was updated."""
        ...

    async def consume(self, otp_id: UUID, now: datetime) -> bool:
        """Set ``consumed_at`` if still unconsumed; ``False`` if someone else did first."""
        ...


# ---------------------------------------------------------------------------------- errors
class OtpError(Exception):
    """Base of the OTP use-case errors (mapped to problem+json by the API layer)."""


class OtpLimitError(OtpError):
    def __init__(self, retry_after_s: int) -> None:
        super().__init__("too many codes for this phone number")
        self.retry_after_s = max(1, retry_after_s)


class OtpInvalidError(OtpError):
    pass


class OtpExpiredError(OtpError):
    pass


class OtpAttemptsExceededError(OtpError):
    pass


@dataclass(frozen=True, slots=True)
class OtpIssued:
    otp_id: UUID
    expires_in: int
    resend_after: int


class OtpService:
    def __init__(
        self,
        *,
        otps: OtpRepository,
        users: UserRepository,
        hasher: PasswordHasher,
        jobs: Jobs,
        clock: Clock,
    ) -> None:
        self._otps = otps
        self._users = users
        self._hasher = hasher
        self._jobs = jobs
        self._clock = clock

    # ------------------------------------------------------------------ request
    async def request(self, phone_number: str, purpose: OtpPurpose) -> OtpIssued:
        """``phone_number`` is already normalised (E.164)."""
        registered = await self._users.get_by_phone(phone_number) is not None
        if purpose is OtpPurpose.SIGNUP and registered:
            raise PhoneAlreadyRegisteredError
        send = purpose is OtpPurpose.SIGNUP or registered

        code = new_code()
        code_hash = await self._hasher.hash(code if send else new_code())
        otp_id = uuid4()
        async with self._otps.for_phone(phone_number) as tx:
            now = self._clock.now()
            self._check_limits(await tx.usage(purpose.value, now), now)
            await tx.add(
                otp_id=otp_id,
                purpose=purpose.value,
                code_hash=code_hash,
                created_at=now,
                expires_at=now + OTP_TTL,
            )
            if send:
                # Inside the transaction: if Redis is down the row rolls back (no 60 s lock-out).
                await self._jobs.send_sms(
                    phone_number=phone_number,
                    template=_TEMPLATES[purpose],
                    params={"code": code, "expires_in_min": int(OTP_TTL.total_seconds() // 60)},
                    dedupe_key=str(otp_id),
                )
        return OtpIssued(
            otp_id=otp_id,
            expires_in=int(OTP_TTL.total_seconds()),
            resend_after=int(RESEND_AFTER.total_seconds()),
        )

    @staticmethod
    def _check_limits(usage: OtpUsage, now: datetime) -> None:
        if usage.last_same_purpose_at is not None:
            wait = usage.last_same_purpose_at + RESEND_AFTER - now
            if wait > timedelta(0):
                raise OtpLimitError(_ceil_seconds(wait))
        if usage.sent_last_hour >= MAX_CODES_PER_HOUR:
            oldest = usage.oldest_last_hour_at or now
            raise OtpLimitError(_ceil_seconds(oldest + HOURLY_WINDOW - now))

    # ------------------------------------------------------------------ verify
    async def verify(
        self, otp_id: UUID, code: str, purpose: OtpPurpose, phone_number: str | None = None
    ) -> OtpRecord:
        """Check and consume. ``phone_number`` (E.164) must match when given (sign-up)."""
        record = await self._otps.get(otp_id)
        if (
            record is None
            or record.consumed_at is not None
            or record.purpose != purpose.value
            or (phone_number is not None and record.phone_number != phone_number)
        ):
            raise OtpInvalidError
        if record.attempt_count >= MAX_ATTEMPTS:
            raise OtpAttemptsExceededError
        now = self._clock.now()
        if now >= record.expires_at:
            raise OtpExpiredError

        used = await self._otps.reserve_attempt(otp_id, MAX_ATTEMPTS)
        if used is None:  # a parallel try took the last attempt, or consumed the code
            latest = await self._otps.get(otp_id)
            if latest is None or latest.consumed_at is not None:
                raise OtpInvalidError
            raise OtpAttemptsExceededError
        if not await self._hasher.verify(record.code_hash, code):
            if used >= MAX_ATTEMPTS:
                raise OtpAttemptsExceededError
            raise OtpInvalidError
        if not await self._otps.consume(otp_id, now):
            raise OtpInvalidError
        return record


def _ceil_seconds(delta: timedelta) -> int:
    seconds = delta.total_seconds()
    whole = int(seconds)
    return whole + (1 if seconds > whole else 0)
