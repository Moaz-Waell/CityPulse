"""DTOs of the Profile controller (SAD Table 4.3 ``GET /me``)."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from identity.api.schemas.address import AddressView
from identity.api.schemas.session import KycStatusName, RoleName


class MeResponse(BaseModel):
    id: UUID
    full_name: str
    role: RoleName
    kyc_status: KycStatusName
    address: AddressView | None = Field(
        default=None, description="Home address; null until the citizen sets it."
    )


class DeviceRequest(BaseModel):
    fcm_token: str = Field(min_length=1, max_length=4096, description="FCM registration token.")
    platform: Literal["ANDROID", "IOS"]
