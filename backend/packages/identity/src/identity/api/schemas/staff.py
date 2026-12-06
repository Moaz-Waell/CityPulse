"""DTOs of the staff endpoints (Profile controller, SAD Table 4.3 ``/staff``, MANAGER only).

Staff items carry ``phone_number``: a manager needs it to contact the staff member. No other
identity response does.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

StaffRoleName = Literal["WORKER", "DISPATCHER", "MANAGER"]


class StaffMemberView(BaseModel):
    id: UUID
    full_name: str
    phone_number: str = Field(description="E.164.")
    role: StaffRoleName
    is_active: bool
    created_at: datetime


class StaffListResponse(BaseModel):
    items: list[StaffMemberView]
    next_cursor: str | None = Field(description="Pass as ?cursor= for the next page; null at end.")


class StaffCreateRequest(BaseModel):
    full_name: str = Field(min_length=1, max_length=200, description="2-100 characters, trimmed.")
    phone_number: str = Field(
        min_length=1, max_length=32, description="01xxxxxxxxx or +201xxxxxxxxx."
    )
    role: StaffRoleName


class StaffUpdateRequest(BaseModel):
    role: StaffRoleName | None = None
    is_active: bool | None = None


class StaffUserResponse(BaseModel):
    user: StaffMemberView
