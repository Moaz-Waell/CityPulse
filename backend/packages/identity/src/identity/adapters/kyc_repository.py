"""PostgreSQL side of the e-KYC API (``kyc_records``, ``users.kyc_status``, ``audit_log``).

``submit`` is one transaction: the conditional ``UPDATE users … WHERE kyc_status IN
('UNVERIFIED','REJECTED')`` makes two concurrent submits of one user impossible (the loser updates
no row), the PENDING row and the audit row follow, and the stream publish runs **before** the
commit, so a failed publish leaves nothing behind. The worker treats a record it cannot find yet
as "retry later" (publish-before-commit race).
"""

from __future__ import annotations

import ipaddress
from collections.abc import Awaitable, Callable
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from identity.adapters.models import AuditLog as AuditLogRow
from identity.adapters.models import KycRecord
from identity.adapters.models import User as UserRow
from identity.domain.kyc import KycRecordStatus
from identity.domain.kyc_ports import KycStatusRow, NewKycRecord, SubmitOutcome
from identity.domain.users import KycStatus

PK_CONSTRAINT = "pk_kyc_records"
_STARTABLE = (KycStatus.UNVERIFIED.value, KycStatus.REJECTED.value)


def constraint_name(exc: IntegrityError) -> str | None:
    orig = getattr(exc, "orig", None)
    name = getattr(orig, "constraint_name", None)  # asyncpg via SQLAlchemy's adapter
    if name is None:
        name = getattr(getattr(orig, "__cause__", None), "constraint_name", None)
    return str(name) if name else None


def _audit_ip(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        return None


class SqlKycRepository:
    """Implements ``identity.domain.kyc_ports.KycRepository``."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def status(self, user_id: UUID) -> KycStatusRow | None:
        async with self._sessions() as session:
            user = (
                await session.execute(
                    select(UserRow.kyc_status, UserRow.updated_at).where(UserRow.id == user_id)
                )
            ).one_or_none()
            if user is None:
                return None
            reason = (
                await session.execute(
                    select(KycRecord.rejection_reason)
                    .where(KycRecord.user_id == user_id)
                    .order_by(KycRecord.submitted_at.desc())
                    .limit(1)
                )
            ).scalar_one_or_none()
        return KycStatusRow(
            status=KycStatus(user.kyc_status),
            updated_at=user.updated_at,
            latest_rejection_reason=reason,
        )

    async def owner_of(self, kyc_record_id: UUID) -> UUID | None:
        async with self._sessions() as session:
            return (
                await session.execute(
                    select(KycRecord.user_id).where(KycRecord.id == kyc_record_id)
                )
            ).scalar_one_or_none()

    async def submit(
        self,
        record: NewKycRecord,
        *,
        ip_address: str | None,
        publish: Callable[[], Awaitable[None]],
    ) -> SubmitOutcome:
        try:
            async with self._sessions.begin() as session:
                moved = await session.execute(
                    update(UserRow)
                    .where(UserRow.id == record.user_id, UserRow.kyc_status.in_(_STARTABLE))
                    .values(kyc_status=KycStatus.PENDING.value, updated_at=record.submitted_at)
                    .returning(UserRow.id)
                )
                if moved.scalar_one_or_none() is None:
                    return SubmitOutcome.STATUS_CONFLICT  # nothing changed; commit is a no-op
                session.add(
                    KycRecord(
                        id=record.id,
                        user_id=record.user_id,
                        status=KycRecordStatus.PENDING.value,
                        id_front_key=record.id_front_key,
                        id_back_key=record.id_back_key,
                        selfie_key=record.selfie_key,
                        submitted_at=record.submitted_at,
                    )
                )
                session.add(
                    AuditLogRow(
                        actor_id=record.user_id,
                        action="KYC_SUBMITTED",
                        target_type="kyc_record",
                        target_id=str(record.id),
                        ip_address=_audit_ip(ip_address),
                        details=None,
                    )
                )
                await session.flush()  # surface a PK clash before anything is published
                await publish()  # raises → the context manager rolls back
        except IntegrityError as exc:
            if constraint_name(exc) == PK_CONSTRAINT:
                return SubmitOutcome.RECORD_ID_TAKEN
            raise
        return SubmitOutcome.SUBMITTED
