"""e-KYC rules and use cases (FR-02; SAD Table 4.3, 4.11; architecture.md §3.D, §15).

Pure Python. The worker's ``kyc.verify`` consumer reuses the record life, the rejection codes, the
key layout and the liveness window from here, so the API and the worker cannot drift apart.

Record life (§15): ``POST /kyc/upload-urls`` creates **no row**, it only returns a new id and three
presigned PUT URLs under ``kyc-private/{sub}/{kyc_record_id}/``. ``POST /kyc`` inserts the PENDING
row, sets ``users.kyc_status = PENDING``, audits ``KYC_SUBMITTED`` and publishes the job, all in one
transaction that commits only after the publish succeeded.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Final
from uuid import UUID, uuid4

from identity.domain.jobs import KycKeys
from identity.domain.jobs import Liveness as LivenessClaims
from identity.domain.kyc_ports import (
    KycJobs,
    KycRepository,
    KycStatusRow,
    NewKycRecord,
    SubmitOutcome,
    UploadSigner,
    UploadTicket,
)
from identity.domain.ports import Clock
from identity.domain.users import KycStatus


class KycRecordStatus(StrEnum):
    """``kyc_records.status`` (SAD Table 3.15)."""

    PENDING = "PENDING"
    VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"


class KycRejection(StrEnum):
    """``kyc_records.rejection_reason`` = ``rejection_code`` (SAD Table 4.11), in check order."""

    UPLOAD_MISSING = "UPLOAD_MISSING"
    LIVENESS_FAILED = "LIVENESS_FAILED"
    ID_UNREADABLE = "ID_UNREADABLE"
    FACE_MISMATCH = "FACE_MISMATCH"
    DUPLICATE_IDENTITY = "DUPLICATE_IDENTITY"


#: The three objects of one attempt, in the order the app captures them.
DOCUMENTS: Final = ("id_front", "id_back", "selfie")
LIVENESS_CHALLENGE: Final = "BLINK"
#: §15: ``completed_at`` may be at most 30 s after and at most 10 min before the submission.
LIVENESS_MAX_FUTURE: Final = timedelta(seconds=30)
LIVENESS_MAX_AGE: Final = timedelta(minutes=10)
#: Face match (ADR-014 §6): distance ≤ 0.6 passes; score = max(0, 1 - distance).
FACE_DISTANCE_THRESHOLD: Final = 0.6
#: A selfie closer than this to the ID photo is a copy of it, not a live capture (default of
#: the worker setting ``KYC_SELFIE_COPY_DISTANCE``; same person live is 0.46-0.54, P0-03).
SELFIE_COPY_DISTANCE: Final = 0.2


def object_keys(user_id: UUID, kyc_record_id: UUID) -> KycKeys:
    """``{sub}/{kyc_record_id}/id_front.jpg`` etc. (SAD Table 3.19). Always rebuilt on the server,
    never taken from the client."""
    prefix = f"{user_id}/{kyc_record_id}"
    return KycKeys(
        id_front=f"{prefix}/id_front.jpg",
        id_back=f"{prefix}/id_back.jpg",
        selfie=f"{prefix}/selfie.jpg",
    )


def liveness_window_ok(completed_at: datetime, submitted_at: datetime) -> bool:
    """§15 liveness timestamp rule, measured against the submission time (not the verify time,
    so a slow queue or a redelivery never turns into ``LIVENESS_FAILED``)."""
    if completed_at.utcoffset() is None or submitted_at.utcoffset() is None:
        return False
    return submitted_at - LIVENESS_MAX_AGE <= completed_at <= submitted_at + LIVENESS_MAX_FUTURE


def face_match_score(distance: float) -> float:
    """``kyc_records.face_match_score`` (NUMERIC(4,3))."""
    return round(max(0.0, 1.0 - distance), 3)


def push_dedupe_key(kyc_record_id: UUID, status: KycRecordStatus) -> str:
    return f"kyc:{kyc_record_id}:{status.value}"


#: notify.push templates (architecture.md §15) and the app screen they open.
PUSH_VERIFIED: Final = "KYC_VERIFIED"
PUSH_REJECTED: Final = "KYC_REJECTED"
PUSH_DEEP_LINK: Final = "citypulse://onboarding/kyc"


@dataclass(frozen=True, slots=True)
class KycVerdict:
    """What the ``kyc.verify`` consumer writes for one attempt. PII fields are ciphertext only."""

    status: KycRecordStatus
    rejection: KycRejection | None
    national_id_encrypted: bytes | None = field(default=None, repr=False)
    national_id_hmac: bytes | None = field(default=None, repr=False)
    ocr_fields_encrypted: bytes | None = field(default=None, repr=False)
    face_match_score: float | None = None
    liveness_passed: bool | None = None

    def __post_init__(self) -> None:
        if (self.status is KycRecordStatus.REJECTED) != (self.rejection is not None):
            raise ValueError("a REJECTED verdict needs a rejection code, and only it")
        if self.status is KycRecordStatus.PENDING:
            raise ValueError("a verdict is VERIFIED or REJECTED")
        if self.national_id_hmac is not None and self.status is not KycRecordStatus.VERIFIED:
            raise ValueError("national_id_hmac is stored on VERIFIED records only")


# ---------------------------------------------------------------- errors
class KycError(Exception):
    """Base of the e-KYC use-case errors; the controller maps each to its SAD code."""


class KycUserNotFoundError(KycError):
    pass


class KycAlreadyVerifiedError(KycError):
    """409 ``KYC_ALREADY_VERIFIED``."""


class KycInProgressError(KycError):
    """409 ``KYC_IN_PROGRESS``."""


class KycKeyNotOwnedError(KycError):
    """403 ``KYC_KEY_NOT_OWNED``: the id belongs to another user."""


class KycRecordIdUsedError(KycError):
    """422 ``VALIDATION_FAILED`` (``kyc_record_id`` / ``ALREADY_USED``): the caller's own old id."""


class KycQueueUnavailableError(KycError):
    """503: the job could not be published; nothing was written, the app may retry."""


# ---------------------------------------------------------------- use cases
@dataclass(frozen=True, slots=True)
class UploadUrls:
    kyc_record_id: UUID
    uploads: Mapping[str, UploadTicket]


@dataclass(frozen=True, slots=True)
class Liveness:
    challenge: str
    completed_at: datetime


@dataclass(frozen=True, slots=True)
class KycStatusView:
    status: KycStatus
    rejection_code: str | None
    updated_at: datetime


def _iso(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


class KycService:
    def __init__(
        self,
        *,
        repository: KycRepository,
        signer: UploadSigner,
        jobs: KycJobs,
        clock: Clock,
        new_id: Callable[[], UUID] = uuid4,
    ) -> None:
        self._repo = repository
        self._signer = signer
        self._jobs = jobs
        self._clock = clock
        self._new_id = new_id

    async def _current(self, user_id: UUID) -> KycStatusRow:
        row = await self._repo.status(user_id)
        if row is None:
            raise KycUserNotFoundError
        return row

    @staticmethod
    def _raise_for_status(status: KycStatus) -> None:
        if status is KycStatus.VERIFIED:
            raise KycAlreadyVerifiedError
        if status is KycStatus.PENDING:
            raise KycInProgressError

    async def upload_urls(self, user_id: UUID) -> UploadUrls:
        """New attempt id + three presigned PUTs. Writes nothing (§15)."""
        self._raise_for_status((await self._current(user_id)).status)
        record_id = self._new_id()
        keys = object_keys(user_id, record_id)
        return UploadUrls(
            kyc_record_id=record_id,
            uploads={
                "id_front": self._signer.presign_put(keys["id_front"]),
                "id_back": self._signer.presign_put(keys["id_back"]),
                "selfie": self._signer.presign_put(keys["selfie"]),
            },
        )

    async def _id_conflict(self, user_id: UUID, kyc_record_id: UUID) -> KycError | None:
        owner = await self._repo.owner_of(kyc_record_id)
        if owner is None:
            return None
        return KycRecordIdUsedError() if owner == user_id else KycKeyNotOwnedError()

    async def submit(
        self, user_id: UUID, kyc_record_id: UUID, liveness: Liveness, *, ip_address: str | None
    ) -> KycStatus:
        """Record the attempt as PENDING and queue ``kyc.verify``; returns ``PENDING``."""
        if (conflict := await self._id_conflict(user_id, kyc_record_id)) is not None:
            raise conflict
        self._raise_for_status((await self._current(user_id)).status)
        submitted_at = self._clock.now()
        keys = object_keys(user_id, kyc_record_id)
        record = NewKycRecord(
            id=kyc_record_id,
            user_id=user_id,
            id_front_key=keys["id_front"],
            id_back_key=keys["id_back"],
            selfie_key=keys["selfie"],
            submitted_at=submitted_at,
        )

        async def publish() -> None:
            try:
                await self._jobs.submit_kyc(
                    kyc_record_id=kyc_record_id,
                    user_id=user_id,
                    keys=keys,
                    liveness=LivenessClaims(
                        challenge=liveness.challenge,
                        completed_at=_iso(liveness.completed_at),
                    ),
                    submitted_at=submitted_at,
                )
            except Exception as exc:  # JobPublishError or any broker failure: roll back, retry
                raise KycQueueUnavailableError from exc

        outcome = await self._repo.submit(record, ip_address=ip_address, publish=publish)
        if outcome is SubmitOutcome.RECORD_ID_TAKEN:
            raise (await self._id_conflict(user_id, kyc_record_id)) or KycInProgressError()
        if outcome is SubmitOutcome.STATUS_CONFLICT:
            self._raise_for_status((await self._current(user_id)).status)
            raise KycInProgressError  # status changed back meanwhile: treat as a race
        return KycStatus.PENDING

    async def status(self, user_id: UUID) -> KycStatusView:
        row = await self._current(user_id)
        rejection = row.latest_rejection_reason if row.status is KycStatus.REJECTED else None
        return KycStatusView(status=row.status, rejection_code=rejection, updated_at=row.updated_at)
