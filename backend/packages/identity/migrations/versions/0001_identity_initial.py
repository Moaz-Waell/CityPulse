"""identity_db initial schema (SAD Table 3.15, architecture.md §4.1)

Revision ID: 0001_identity_initial
Revises:
Create Date: 2026-12-05

Grants come from the default privileges in infra/postgres/init/00-dbs-roles.sh.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision: str = "0001_identity_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

user_role = pg.ENUM(
    "CITIZEN", "DISPATCHER", "WORKER", "MANAGER", name="user_role", create_type=False
)
kyc_status = pg.ENUM(
    "UNVERIFIED", "PENDING", "VERIFIED", "REJECTED", name="kyc_status", create_type=False
)
kyc_record_status = pg.ENUM(
    "PENDING", "VERIFIED", "REJECTED", name="kyc_record_status", create_type=False
)
device_platform = pg.ENUM("ANDROID", "IOS", name="device_platform", create_type=False)
otp_purpose = pg.ENUM("SIGNUP", "LOGIN", "RESET", name="otp_purpose", create_type=False)
ENUMS = (user_role, kyc_status, kyc_record_status, device_platform, otp_purpose)

TIMESTAMPTZ = sa.DateTime(timezone=True)


def _uuid_pk() -> sa.Column[object]:
    return sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False)


def _now(name: str) -> sa.Column[object]:
    return sa.Column(name, TIMESTAMPTZ, server_default=sa.text("now()"), nullable=False)


def upgrade() -> None:
    for enum in ENUMS:
        enum.create(op.get_bind(), checkfirst=False)

    op.create_table(
        "users",
        _uuid_pk(),
        sa.Column("phone_number", sa.Text(), nullable=False),
        sa.Column("full_name", sa.String(120), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("role", user_role, nullable=False),
        sa.Column("kyc_status", kyc_status, nullable=False),
        sa.Column("phone_verified_at", TIMESTAMPTZ),
        sa.Column("home_lat", sa.Numeric(9, 6)),
        sa.Column("home_lng", sa.Numeric(9, 6)),
        sa.Column("address_details", pg.JSONB()),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        _now("created_at"),
        _now("updated_at"),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.UniqueConstraint("phone_number", name="uq_users_phone_number"),
    )

    op.create_table(
        "kyc_records",
        _uuid_pk(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("status", kyc_record_status, nullable=False),
        sa.Column("national_id_encrypted", sa.LargeBinary()),
        sa.Column("national_id_hmac", sa.LargeBinary()),
        sa.Column("ocr_fields_encrypted", sa.LargeBinary()),
        sa.Column("id_front_key", sa.Text(), nullable=False),
        sa.Column("id_back_key", sa.Text(), nullable=False),
        sa.Column("selfie_key", sa.Text(), nullable=False),
        sa.Column("face_match_score", sa.Numeric(4, 3)),
        sa.Column("liveness_passed", sa.Boolean()),
        sa.Column("rejection_reason", sa.Text()),
        sa.Column("submitted_at", TIMESTAMPTZ, nullable=False),
        sa.Column("verified_at", TIMESTAMPTZ),
        sa.PrimaryKeyConstraint("id", name="pk_kyc_records"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_kyc_records_user_id_users"),
    )
    op.create_index("ix_kyc_records_user_id", "kyc_records", ["user_id"])
    # D4-5: one National ID verifies one account; one VERIFIED attempt per user.
    op.create_index(
        "uq_kyc_records_national_id_hmac_verified",
        "kyc_records",
        ["national_id_hmac"],
        unique=True,
        postgresql_where=sa.text("status = 'VERIFIED'"),
    )
    op.create_index(
        "uq_kyc_records_user_id_verified",
        "kyc_records",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("status = 'VERIFIED'"),
    )

    op.create_table(
        "device_tokens",
        _uuid_pk(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("fcm_token", sa.Text(), nullable=False),
        sa.Column("platform", device_platform, nullable=False),
        _now("updated_at"),
        sa.PrimaryKeyConstraint("id", name="pk_device_tokens"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_device_tokens_user_id_users"),
        sa.UniqueConstraint("fcm_token", name="uq_device_tokens_fcm_token"),
    )
    op.create_index("ix_device_tokens_user_id", "device_tokens", ["user_id"])

    op.create_table(
        "refresh_tokens",
        _uuid_pk(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column("expires_at", TIMESTAMPTZ, nullable=False),
        sa.Column("revoked_at", TIMESTAMPTZ),
        _now("created_at"),
        sa.PrimaryKeyConstraint("id", name="pk_refresh_tokens"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_refresh_tokens_user_id_users"),
        sa.UniqueConstraint("token_hash", name="uq_refresh_tokens_token_hash"),
    )
    op.create_index("ix_refresh_tokens_user_id", "refresh_tokens", ["user_id"])

    op.create_table(
        "otp_attempts",
        _uuid_pk(),
        sa.Column("phone_number", sa.Text(), nullable=False),
        sa.Column("purpose", otp_purpose, nullable=False),
        sa.Column("code_hash", sa.Text(), nullable=False),
        sa.Column("attempt_count", sa.SmallInteger(), nullable=False),
        sa.Column("expires_at", TIMESTAMPTZ, nullable=False),
        sa.Column("consumed_at", TIMESTAMPTZ),
        _now("created_at"),
        sa.PrimaryKeyConstraint("id", name="pk_otp_attempts"),
    )

    op.create_table(
        "audit_log",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("actor_id", sa.Uuid()),
        sa.Column("action", sa.String(60), nullable=False),
        sa.Column("target_type", sa.String(40), nullable=False),
        sa.Column("target_id", sa.Text()),
        sa.Column("ip_address", pg.INET()),
        sa.Column("details", pg.JSONB()),
        _now("created_at"),
        sa.PrimaryKeyConstraint("id", name="pk_audit_log"),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], name="fk_audit_log_actor_id_users"),
    )
    op.create_index("ix_audit_log_actor_id", "audit_log", ["actor_id"])


def downgrade() -> None:
    for table in (
        "audit_log",
        "otp_attempts",
        "refresh_tokens",
        "device_tokens",
        "kyc_records",
        "users",
    ):
        op.drop_table(table)
    for enum in reversed(ENUMS):
        enum.drop(op.get_bind(), checkfirst=False)
