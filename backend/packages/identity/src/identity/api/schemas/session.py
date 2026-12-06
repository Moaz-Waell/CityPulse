"""DTOs of the Session controller (SAD Table 4.3). No response carries ``phone_number``,
``password_hash`` or a token hash."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

RoleName = Literal["CITIZEN", "DISPATCHER", "WORKER", "MANAGER"]
KycStatusName = Literal["UNVERIFIED", "PENDING", "VERIFIED", "REJECTED"]


class LoginRequest(BaseModel):
    phone_number: str = Field(
        min_length=1,
        max_length=32,
        description="Egyptian mobile number; 01xxxxxxxxx or +201xxxxxxxxx (normalised to E.164).",
        examples=["+201000000001"],
    )
    password: str = Field(min_length=1, max_length=128)


class UserSummary(BaseModel):
    """The signed-in user, as returned by login."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    role: RoleName
    kyc_status: KycStatusName


class LoginResponse(BaseModel):
    access_token: str = Field(description="RS256 JWT, valid `expires_in` seconds.")
    refresh_token: str = Field(description="Opaque, 30 days, single use (rotated on refresh).")
    expires_in: int = Field(description="Access-token lifetime in seconds (900).", examples=[900])
    user: UserSummary


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1, max_length=512)


class TokenPairResponse(BaseModel):
    access_token: str
    refresh_token: str = Field(description="The new refresh token; the presented one is revoked.")


class LogoutRequest(BaseModel):
    refresh_token: str = Field(min_length=1, max_length=512)


class Jwk(BaseModel):
    kty: Literal["RSA"]
    n: str
    e: str
    kid: str = Field(description="RFC 7638 SHA-256 thumbprint of the key.")
    alg: Literal["RS256"]
    use: Literal["sig"]


class JwksResponse(BaseModel):
    keys: list[Jwk] = Field(description="Current public key, then the previous one (if any).")


class PasswordResetRequest(BaseModel):
    otp_id: UUID
    code: str = Field(pattern=r"^[0-9]{6}$", description="The 6-digit code from the SMS.")
    new_password: str = Field(
        min_length=1,
        max_length=256,
        description="8-128 characters with at least one letter and one digit.",
    )
