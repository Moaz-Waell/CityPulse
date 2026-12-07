"""DTOs of the e-KYC routes (SAD Table 4.3, tag Onboarding)."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

KycStatusLiteral = Literal["UNVERIFIED", "PENDING", "VERIFIED", "REJECTED"]
RejectionCode = Literal[
    "UPLOAD_MISSING", "LIVENESS_FAILED", "ID_UNREADABLE", "FACE_MISMATCH", "DUPLICATE_IDENTITY"
]


class PresignedUploadOut(BaseModel):
    url: str = Field(description="Presigned PUT URL, valid 15 minutes. Send no Authorization.")
    key: str = Field(description="Object key in kyc-private: {user_id}/{kyc_record_id}/<doc>.jpg")
    method: Literal["PUT"]
    headers: dict[str, str] = Field(description="Send exactly these headers with the PUT")
    expires_at: AwareDatetime


class KycUploads(BaseModel):
    id_front: PresignedUploadOut
    id_back: PresignedUploadOut
    selfie: PresignedUploadOut


class KycUploadUrlsResponse(BaseModel):
    kyc_record_id: UUID
    uploads: KycUploads


class LivenessIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    challenge: Literal["BLINK"]
    completed_at: AwareDatetime = Field(description="UTC time the blink challenge was completed")


class KycSubmitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kyc_record_id: UUID = Field(description="The id returned by POST /kyc/upload-urls")
    liveness: LivenessIn


class KycSubmitResponse(BaseModel):
    kyc_record_id: UUID
    status: Literal["PENDING"]


class KycStatusResponse(BaseModel):
    status: KycStatusLiteral
    rejection_code: RejectionCode | None = Field(
        default=None, description="Only when status is REJECTED (SAD Table 4.11)"
    )
    updated_at: AwareDatetime
