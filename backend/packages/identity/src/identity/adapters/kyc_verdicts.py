"""PostgreSQL side of the ``kyc.verify`` consumer (worker identity module, ``identity_svc`` login).

:meth:`SqlKycVerdicts.finish` writes one verdict in **one** transaction: the record (only while it
is still ``PENDING``, so a redelivered job cannot write a second verdict), ``users.kyc_status`` and
an ``audit_log`` row without PII. A unique violation on the partial index
``uq_kyc_records_national_id_hmac_verified`` (two accounts verifying the same ID at once) comes back
as :attr:`FinishOutcome.DUPLICATE` after the rollback.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from sqlalchemy import exists, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from identity.adapters.kyc_repository import constraint_name
from identity.adapters.models import AuditLog as AuditLogRow
from identity.adapters.models import KycRecord
from identity.adapters.models import User as UserRow
from identity.domain.kyc import KycRecordStatus, KycVerdict

HMAC_UNIQUE_INDEX = "uq_kyc_records_national_id_hmac_verified"


@dataclass(frozen=True, slots=True)
class StoredAttempt:
    id: UUID
    user_id: UUID
    status: KycRecordStatus
    id_front_key: str
    id_back_key: str
    selfie_key: str
    submitted_at: datetime


class FinishOutcome(StrEnum):
    WRITTEN = "WRITTEN"
    #: The record was no longer PENDING (a redelivery): nothing written.
    ALREADY_FINAL = "ALREADY_FINAL"
    #: The HMAC unique index fired: rolled back, nothing written.
    DUPLICATE = "DUPLICATE"


class SqlKycVerdicts:
    def __init__(self, engine: AsyncEngine) -> None:
        self._sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def get(self, kyc_record_id: UUID) -> StoredAttempt | None:
        async with self._sessions() as session:
            row = await session.get(KycRecord, kyc_record_id)
            if row is None:
                return None
            return StoredAttempt(
                id=row.id,
                user_id=row.user_id,
                status=KycRecordStatus(row.status),
                id_front_key=row.id_front_key,
                id_back_key=row.id_back_key,
                selfie_key=row.selfie_key,
                submitted_at=row.submitted_at,
            )

    async def hmac_verified_elsewhere(self, national_id_hmac: bytes, user_id: UUID) -> bool:
        """True if **another** user has a VERIFIED record with this HMAC (D4-5)."""
        async with self._sessions() as session:
            query = select(
                exists().where(
                    KycRecord.national_id_hmac == national_id_hmac,
                    KycRecord.status == KycRecordStatus.VERIFIED.value,
                    KycRecord.user_id != user_id,
                )
            )
            return bool((await session.execute(query)).scalar())

    async def finish(
        self, attempt: StoredAttempt, verdict: KycVerdict, *, now: datetime
    ) -> FinishOutcome:
        verified = verdict.status is KycRecordStatus.VERIFIED
        score = (
            None if verdict.face_match_score is None else Decimal(f"{verdict.face_match_score:.3f}")
        )
        try:
            async with self._sessions.begin() as session:
                done = await session.execute(
                    update(KycRecord)
                    .where(
                        KycRecord.id == attempt.id,
                        KycRecord.status == KycRecordStatus.PENDING.value,
                    )
                    .values(
                        status=verdict.status.value,
                        national_id_encrypted=verdict.national_id_encrypted,
                        national_id_hmac=verdict.national_id_hmac if verified else None,
                        ocr_fields_encrypted=verdict.ocr_fields_encrypted,
                        face_match_score=score,
                        liveness_passed=verdict.liveness_passed,
                        rejection_reason=verdict.rejection.value if verdict.rejection else None,
                        verified_at=now if verified else None,
                    )
                    .returning(KycRecord.id)
                )
                if done.scalar_one_or_none() is None:
                    return FinishOutcome.ALREADY_FINAL
                await session.execute(
                    update(UserRow)
                    .where(UserRow.id == attempt.user_id)
                    .values(kyc_status=verdict.status.value, updated_at=now)
                )
                session.add(
                    AuditLogRow(
                        actor_id=None,  # the worker, not a user
                        action="KYC_VERIFIED" if verified else "KYC_REJECTED",
                        target_type="kyc_record",
                        target_id=str(attempt.id),
                        ip_address=None,
                        details=(
                            {"rejection_code": verdict.rejection.value}
                            if verdict.rejection
                            else None
                        ),
                    )
                )
                await session.flush()
        except IntegrityError as exc:
            if constraint_name(exc) == HMAC_UNIQUE_INDEX:
                return FinishOutcome.DUPLICATE
            raise
        return FinishOutcome.WRITTEN


__all__ = ["HMAC_UNIQUE_INDEX", "FinishOutcome", "SqlKycVerdicts", "StoredAttempt"]
