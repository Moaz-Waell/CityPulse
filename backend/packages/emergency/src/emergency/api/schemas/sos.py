"""``SOS Intake`` DTOs (§19.4)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from emergency.domain.alerts import AlertStatus, Branch, Priority
from emergency.domain.intake import SosReceipt, SosRequest, UploadUrl


class LocationIn(BaseModel):
    """An SOS is never refused for being outside Egypt or for a mock location (§19.4)."""

    lat: float = Field(ge=-90, le=90, examples=[30.0444])
    lng: float = Field(ge=-180, le=180, examples=[31.2357])
    accuracy_m: float = Field(ge=0, le=10_000, examples=[8])


class SosIn(BaseModel):
    """``POST /sos`` body. Unknown fields are ignored (and stay out of the idempotency hash)."""

    model_config = ConfigDict(extra="ignore")

    branch: Branch
    sub_type: str | None = Field(
        default=None,
        max_length=40,
        description="Must belong to `branch`; `null` for UNCLASSIFIED (§19.2).",
        examples=["HEART_BREATHING"],
    )
    location: LocationIn
    client_time: AwareDatetime = Field(description="Device time, ISO 8601 with offset.")

    def to_domain(self) -> SosRequest:
        return SosRequest(
            branch=self.branch,
            sub_type=self.sub_type,
            lat=self.location.lat,
            lng=self.location.lng,
            accuracy_m=self.location.accuracy_m,
            client_time=self.client_time,
        )


class SosReceiptOut(BaseModel):
    emergency_id: UUID
    status: AlertStatus
    priority: Priority
    track_url: str = Field(examples=["/ws/emergency/0b6e…/track"])

    @classmethod
    def of(cls, receipt: SosReceipt) -> SosReceiptOut:
        return cls(
            emergency_id=UUID(receipt.emergency_id),
            status=receipt.status,
            priority=receipt.priority,
            track_url=receipt.track_url,
        )


class AudioUploadOut(BaseModel):
    """Presigned ``PUT`` (15 min). Send exactly `headers`, without an `Authorization` header."""

    key: str = Field(examples=["sos/0b6e…/audio.m4a"])
    url: str
    method: str = Field(examples=["PUT"])
    headers: dict[str, str] = Field(examples=[{"Content-Type": "audio/mp4"}])
    expires_at: datetime

    @classmethod
    def of(cls, upload: UploadUrl) -> AudioUploadOut:
        return cls(
            key=upload.key,
            url=upload.url,
            method=upload.method,
            headers=upload.headers,
            expires_at=upload.expires_at,
        )


class AudioAttachIn(BaseModel):
    key: str = Field(max_length=200, examples=["sos/0b6e…/audio.m4a"])
