"""SQLAlchemy 2.x models of ``identity_db`` (architecture.md §4.1, SAD Table 3.15, Figure 13).

The tables are created by Alembic (``packages/identity/migrations``), never by ``create_all``.
``alembic check`` in the tests keeps this module and the migrations identical.
Only the defaults declared here exist in the database; every other NOT NULL value (``role``,
``kyc_status``, ``is_active``, ``attempt_count``, ...) must be set by the writer.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    LargeBinary,
    MetaData,
    Numeric,
    SmallInteger,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ENUM, INET, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING_CONVENTION = {
    "pk": "pk_%(table_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ix": "ix_%(table_name)s_%(column_0_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map = {  # noqa: RUF012 - SQLAlchemy declarative attribute
        str: Text,
        datetime: DateTime(timezone=True),
        bytes: LargeBinary,
        dict[str, Any]: JSONB(none_as_null=True),
    }


user_role = ENUM("CITIZEN", "DISPATCHER", "WORKER", "MANAGER", name="user_role")
kyc_status = ENUM("UNVERIFIED", "PENDING", "VERIFIED", "REJECTED", name="kyc_status")
kyc_record_status = ENUM("PENDING", "VERIFIED", "REJECTED", name="kyc_record_status")
device_platform = ENUM("ANDROID", "IOS", name="device_platform")
otp_purpose = ENUM("SIGNUP", "LOGIN", "RESET", name="otp_purpose")

_NEW_UUID = text("gen_random_uuid()")


class User(Base):
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=_NEW_UUID)
    phone_number: Mapped[str] = mapped_column(unique=True)  # E.164
    full_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str]
    role: Mapped[str] = mapped_column(user_role)
    kyc_status: Mapped[str] = mapped_column(kyc_status)
    phone_verified_at: Mapped[datetime | None]
    home_lat: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    home_lng: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    address_details: Mapped[dict[str, Any] | None]
    is_active: Mapped[bool]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # No trigger: SQLAlchemy sets it on UPDATE; raw SQL writers must set it themselves.
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class KycRecord(Base):
    """One e-KYC attempt (PII). ``*_encrypted`` = AES-256-GCM, written by the worker only."""

    __tablename__ = "kyc_records"
    __table_args__ = (
        # D4-5: one National ID verifies one account; one VERIFIED attempt per user.
        Index(
            "uq_kyc_records_national_id_hmac_verified",
            "national_id_hmac",
            unique=True,
            postgresql_where=text("status = 'VERIFIED'"),
        ),
        Index(
            "uq_kyc_records_user_id_verified",
            "user_id",
            unique=True,
            postgresql_where=text("status = 'VERIFIED'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=_NEW_UUID)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[str] = mapped_column(kyc_record_status)
    national_id_encrypted: Mapped[bytes | None]
    national_id_hmac: Mapped[bytes | None]
    ocr_fields_encrypted: Mapped[bytes | None]
    id_front_key: Mapped[str]
    id_back_key: Mapped[str]
    selfie_key: Mapped[str]
    face_match_score: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))
    liveness_passed: Mapped[bool | None]
    rejection_reason: Mapped[str | None]  # SAD Table 4.11 code
    submitted_at: Mapped[datetime]
    verified_at: Mapped[datetime | None]


class DeviceToken(Base):
    __tablename__ = "device_tokens"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=_NEW_UUID)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    fcm_token: Mapped[str] = mapped_column(unique=True)
    platform: Mapped[str] = mapped_column(device_platform)
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=_NEW_UUID)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(unique=True)  # SHA-256 hex, never the token
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class OtpAttempt(Base):
    """No FK to users: the code is sent before the user row exists."""

    __tablename__ = "otp_attempts"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=_NEW_UUID)
    phone_number: Mapped[str]
    purpose: Mapped[str] = mapped_column(otp_purpose)
    code_hash: Mapped[str]
    attempt_count: Mapped[int] = mapped_column(SmallInteger)
    expires_at: Mapped[datetime]
    consumed_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AuditLog(Base):
    """Insert-only."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    actor_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    action: Mapped[str] = mapped_column(String(60))
    target_type: Mapped[str] = mapped_column(String(40))
    target_id: Mapped[str | None]
    ip_address: Mapped[str | None] = mapped_column(INET)
    details: Mapped[dict[str, Any] | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
