"""Ports of the e-KYC use cases (``typing.Protocol``), implemented in ``identity.adapters``.

``KycJobs`` is the one method of P2-01's ``Jobs`` port the e-KYC use cases need (task P2-01 R7);
``RedisJobPublisher`` satisfies it structurally.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from identity.domain.jobs import KycKeys, Liveness
from identity.domain.users import KycStatus


@dataclass(frozen=True, slots=True)
class UploadTicket:
    """One presigned ``PUT`` (the URL is a secret in transit: kept out of ``repr``)."""

    url: str = field(repr=False)
    key: str
    method: str
    headers: Mapping[str, str]
    expires_at: datetime


class UploadSigner(Protocol):
    """Signs a 15-minute ``PUT`` into the ``kyc-private`` bucket, locally (ADR-005)."""

    def presign_put(self, key: str) -> UploadTicket: ...


class KycJobs(Protocol):
    """Publishes ``kyc.submitted`` v1 on ``kyc.verify`` (SAD Table 4.8); returns the entry id."""

    async def submit_kyc(
        self,
        *,
        kyc_record_id: UUID,
        user_id: UUID,
        keys: KycKeys,
        liveness: Liveness,
        submitted_at: datetime,
    ) -> str: ...


@dataclass(frozen=True, slots=True)
class KycStatusRow:
    """``users.kyc_status`` + ``users.updated_at`` + the latest record's rejection reason."""

    status: KycStatus
    updated_at: datetime
    latest_rejection_reason: str | None


@dataclass(frozen=True, slots=True)
class NewKycRecord:
    id: UUID
    user_id: UUID
    id_front_key: str
    id_back_key: str
    selfie_key: str
    submitted_at: datetime


class SubmitOutcome(StrEnum):
    SUBMITTED = "SUBMITTED"
    #: ``users.kyc_status`` was not UNVERIFIED/REJECTED (or the user is gone): nothing written.
    STATUS_CONFLICT = "STATUS_CONFLICT"
    #: The primary key already exists (a race with another insert): nothing written.
    RECORD_ID_TAKEN = "RECORD_ID_TAKEN"


class KycRepository(Protocol):
    async def status(self, user_id: UUID) -> KycStatusRow | None:
        """``None`` if the user does not exist."""
        ...

    async def owner_of(self, kyc_record_id: UUID) -> UUID | None:
        """``user_id`` of an existing record, ``None`` if the id is unused."""
        ...

    async def submit(
        self,
        record: NewKycRecord,
        *,
        ip_address: str | None,
        publish: Callable[[], Awaitable[None]],
    ) -> SubmitOutcome:
        """In **one** transaction: ``users.kyc_status`` UNVERIFIED|REJECTED → PENDING (conditional
        update), insert the PENDING record, audit ``KYC_SUBMITTED``, then ``await publish()``,
        then commit. Any exception from ``publish`` rolls everything back and propagates."""
        ...
