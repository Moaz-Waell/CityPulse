"""DTOs of the Profile controller (SAD Table 4.3 ``GET /me``)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from identity.api.schemas.session import KycStatusName, RoleName


class MeResponse(BaseModel):
    id: UUID
    full_name: str
    role: RoleName
    kyc_status: KycStatusName
    address: dict[str, Any] | None = Field(
        default=None, description="Home address; null until the citizen sets it (P2-01)."
    )
