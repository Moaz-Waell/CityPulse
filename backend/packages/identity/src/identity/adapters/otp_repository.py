"""PostgreSQL persistence of ``otp_attempts`` (architecture.md §4.1, §15).

* :meth:`SqlOtpRepository.for_phone` opens one transaction and takes a transaction-scoped
  advisory lock keyed on the phone, so two concurrent requests for the same phone cannot both pass
  the 60 s / hourly limits. The transaction commits when the block exits normally (after the SMS
  job was published) and rolls back on any error.
* ``reserve_attempt`` and ``consume`` are conditional single-statement UPDATEs: parallel tries
  cannot exceed the attempt limit and a code cannot be consumed twice.
* All timestamps come from the caller (the domain clock); ``created_at`` is written explicitly.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from identity.adapters.models import OtpAttempt
from identity.domain.otp import HOURLY_WINDOW, OtpRecord, OtpUsage

# Namespace for pg_advisory_xact_lock(int, int): keeps OTP locks apart from any other use.
_LOCK_NAMESPACE = 0x0729


def _to_record(row: OtpAttempt) -> OtpRecord:
    return OtpRecord(
        id=row.id,
        phone_number=row.phone_number,
        purpose=row.purpose,
        code_hash=row.code_hash,
        attempt_count=row.attempt_count,
        expires_at=row.expires_at,
        consumed_at=row.consumed_at,
        created_at=row.created_at,
    )


class _PhoneSession:
    """Implements ``identity.domain.otp.OtpPhoneSession`` inside an open transaction."""

    def __init__(self, session: AsyncSession, phone_number: str) -> None:
        self._session = session
        self._phone = phone_number

    async def usage(self, purpose: str, now: datetime) -> OtpUsage:
        last_same = await self._session.scalar(
            select(func.max(OtpAttempt.created_at)).where(
                OtpAttempt.phone_number == self._phone, OtpAttempt.purpose == purpose
            )
        )
        hour = (
            await self._session.execute(
                select(func.count(), func.min(OtpAttempt.created_at)).where(
                    OtpAttempt.phone_number == self._phone,
                    OtpAttempt.created_at > now - HOURLY_WINDOW,
                )
            )
        ).one()
        return OtpUsage(
            last_same_purpose_at=last_same,
            sent_last_hour=int(hour[0]),
            oldest_last_hour_at=hour[1],
        )

    async def add(
        self,
        *,
        otp_id: UUID,
        purpose: str,
        code_hash: str,
        created_at: datetime,
        expires_at: datetime,
    ) -> None:
        self._session.add(
            OtpAttempt(
                id=otp_id,
                phone_number=self._phone,
                purpose=purpose,
                code_hash=code_hash,
                attempt_count=0,
                expires_at=expires_at,
                created_at=created_at,
            )
        )
        await self._session.flush()


class SqlOtpRepository:
    """Implements ``identity.domain.otp.OtpRepository``."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    @asynccontextmanager
    async def for_phone(self, phone_number: str) -> AsyncIterator[_PhoneSession]:
        async with self._sessions.begin() as session:
            await session.execute(
                text("SELECT pg_advisory_xact_lock(:ns, hashtext(:phone))"),
                {"ns": _LOCK_NAMESPACE, "phone": phone_number},
            )
            yield _PhoneSession(session, phone_number)

    async def get(self, otp_id: UUID) -> OtpRecord | None:
        async with self._sessions() as session:
            row = await session.get(OtpAttempt, otp_id)
            return _to_record(row) if row else None

    async def reserve_attempt(self, otp_id: UUID, max_attempts: int) -> int | None:
        async with self._sessions.begin() as session:
            count = await session.scalar(
                update(OtpAttempt)
                .where(
                    OtpAttempt.id == otp_id,
                    OtpAttempt.attempt_count < max_attempts,
                    OtpAttempt.consumed_at.is_(None),
                )
                .values(attempt_count=OtpAttempt.attempt_count + 1)
                .returning(OtpAttempt.attempt_count)
            )
        return int(count) if count is not None else None

    async def consume(self, otp_id: UUID, now: datetime) -> bool:
        async with self._sessions.begin() as session:
            found = await session.scalar(
                update(OtpAttempt)
                .where(OtpAttempt.id == otp_id, OtpAttempt.consumed_at.is_(None))
                .values(consumed_at=now)
                .returning(OtpAttempt.id)
            )
        return found is not None
