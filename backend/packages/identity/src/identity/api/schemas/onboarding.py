"""DTOs of the Onboarding controller (SAD Table 4.3: ``/otp/request``, ``/signup``)."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from identity.api.schemas.session import UserSummary

PHONE_FIELD = Field(
    min_length=1,
    max_length=32,
    description="Egyptian mobile number; 01xxxxxxxxx or +201xxxxxxxxx (normalised to E.164).",
    examples=["+201000000099"],
)


class OtpRequest(BaseModel):
    phone_number: str = PHONE_FIELD
    purpose: Literal["SIGNUP", "RESET"] = Field(
        description="SIGNUP for a new account, RESET for a forgotten (or first staff) password."
    )


class OtpRequestResponse(BaseModel):
    otp_id: UUID
    expires_in: int = Field(description="Seconds the code is valid.", examples=[300])
    resend_after: int = Field(description="Seconds before a new code may be asked.", examples=[60])


OTP_CODE_FIELD = Field(pattern=r"^[0-9]{6}$", description="The 6-digit code from the SMS.")


class SignupRequest(BaseModel):
    otp_id: UUID
    code: str = OTP_CODE_FIELD
    full_name: str = Field(min_length=1, max_length=200, description="2-100 characters, trimmed.")
    phone_number: str = PHONE_FIELD
    password: str = Field(
        min_length=1,
        max_length=256,
        description="8-128 characters with at least one letter and one digit.",
    )


class SignupResponse(BaseModel):
    user: UserSummary
    access_token: str = Field(description="RS256 JWT, valid 900 s.")
    refresh_token: str = Field(description="Opaque, 30 days, single use (rotated on refresh).")
