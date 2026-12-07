"""Media DTOs: ``POST /media/upload-urls`` (SAD Table 4.4, architecture.md §17)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from civic.domain.media import MAX_BYTES
from civic.domain.media_rules import MAX_COUNT, MIN_COUNT, UploadUrl
from civic.domain.tickets import MediaType


class UploadUrlsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    media_type: MediaType
    count: Annotated[int, Field(ge=MIN_COUNT, le=MAX_COUNT)]
    ticket_id: UUID | None = Field(default=None, description="Required for DISPUTE and COMPLETION.")


class UploadItem(BaseModel):
    key: str = Field(examples=["uploads/1f0c…/9a7e….jpg"])
    url: str = Field(description="Presigned PUT URL (15 min). Send no Authorization header.")
    method: Literal["PUT"]
    headers: dict[str, str] = Field(description="Send exactly these headers with the PUT.")
    max_bytes: int = Field(examples=[MAX_BYTES])
    expires_at: datetime

    @classmethod
    def of(cls, u: UploadUrl) -> UploadItem:
        return cls(
            key=u.key,
            url=u.url,
            method="PUT",
            headers=u.headers,
            max_bytes=u.max_bytes,
            expires_at=u.expires_at,
        )


class UploadUrlsResponse(BaseModel):
    items: list[UploadItem]
