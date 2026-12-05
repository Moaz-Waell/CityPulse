"""schema emergency initial tables (SAD Table 3.17, architecture.md §4.3)

Revision ID: 0001_emergency_initial
Revises:
Create Date: 2026-12-05

The schema, PostGIS and the default privileges (emergency_svc = SELECT only, emergency_archive =
read/write) come from infra/postgres/init; this revision creates none of them.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op
from alembic.util import CommandError
from sqlalchemy.dialects import postgresql as pg
from sqlalchemy.types import UserDefinedType

revision: str = "0001_emergency_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "emergency"
TIMESTAMPTZ = sa.DateTime(timezone=True)

emergency_branch = pg.ENUM(
    "POLICE",
    "AMBULANCE",
    "FIRE",
    "UNCLASSIFIED",
    name="emergency_branch",
    schema=SCHEMA,
    create_type=False,
)
emergency_priority = pg.ENUM(
    "P1", "P2", "P3", name="emergency_priority", schema=SCHEMA, create_type=False
)
emergency_status = pg.ENUM(
    "RECEIVED",
    "ACKNOWLEDGED",
    "DISPATCHED",
    "ON_SCENE",
    "CLOSED",
    "CANCELLED",
    "FALSE_ALARM",
    name="emergency_status",
    schema=SCHEMA,
    create_type=False,
)
call_status = pg.ENUM(
    "QUEUED",
    "RINGING",
    "IN_PROGRESS",
    "COMPLETED",
    "FAILED",
    "NO_ANSWER",
    name="call_status",
    schema=SCHEMA,
    create_type=False,
)
kyc_status = pg.ENUM(
    "UNVERIFIED",
    "PENDING",
    "VERIFIED",
    "REJECTED",
    name="kyc_status",
    schema=SCHEMA,
    create_type=False,
)
ENUMS = (emergency_branch, emergency_priority, emergency_status, call_status, kyc_status)


class Geography(UserDefinedType[str]):
    """PostGIS type, declared here so the revision does not depend on the models."""

    cache_ok = True

    def __init__(self, geometry_type: str) -> None:
        self.geometry_type = geometry_type

    def get_col_spec(self, **_: Any) -> str:
        return f"geography({self.geometry_type},4326)"


def _require_postgis() -> None:
    installed = op.get_bind().scalar(
        sa.text("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'postgis')")
    )
    if not installed:
        raise CommandError(
            "PostGIS is not installed in this database. It is created by "
            "infra/postgres/init/01-extensions.sql on the first start of an empty pgdata volume, "
            "not by migrations. Recreate the volume (make reset) or install it as the admin login."
        )


def upgrade() -> None:
    _require_postgis()
    for enum in ENUMS:
        enum.create(op.get_bind(), checkfirst=False)

    op.create_table(
        "emergencies",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("reporter_id", sa.Uuid(), nullable=False),
        sa.Column("reporter_phone", sa.Text()),
        sa.Column("reporter_kyc_status", kyc_status, nullable=False),
        sa.Column("branch", emergency_branch, nullable=False),
        sa.Column("sub_type", sa.String(40)),
        sa.Column("priority", emergency_priority, nullable=False),
        sa.Column("status", emergency_status, nullable=False),
        sa.Column("initial_location", Geography("Point"), nullable=False),
        sa.Column("audio_key", sa.Text()),
        sa.Column("handled_by", sa.Uuid()),
        sa.Column("last_event_seq", sa.Integer(), nullable=False),
        sa.Column("created_at", TIMESTAMPTZ, nullable=False),
        sa.Column("acknowledged_at", TIMESTAMPTZ),
        sa.Column("dispatched_at", TIMESTAMPTZ),
        sa.Column("on_scene_at", TIMESTAMPTZ),
        sa.Column("closed_at", TIMESTAMPTZ),
        sa.PrimaryKeyConstraint("id", name="pk_emergencies"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_emergencies_initial_location",
        "emergencies",
        ["initial_location"],
        schema=SCHEMA,
        postgresql_using="gist",
    )
    op.create_index(
        "ix_emergencies_status_created_at", "emergencies", ["status", "created_at"], schema=SCHEMA
    )

    op.create_table(
        "emergency_status_history",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("emergency_id", sa.Uuid(), nullable=False),
        sa.Column("source_event_id", sa.Text(), nullable=False),
        sa.Column("from_status", emergency_status),
        sa.Column("to_status", emergency_status, nullable=False),
        sa.Column("actor_id", sa.Uuid()),
        sa.Column("changed_at", TIMESTAMPTZ, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_emergency_status_history"),
        sa.ForeignKeyConstraint(
            ["emergency_id"],
            [f"{SCHEMA}.emergencies.id"],
            name="fk_emergency_status_history_emergency_id_emergencies",
        ),
        sa.UniqueConstraint("source_event_id", name="uq_emergency_status_history_source_event_id"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_emergency_status_history_emergency_id",
        "emergency_status_history",
        ["emergency_id"],
        schema=SCHEMA,
    )

    op.create_table(
        "emergency_tracks",
        sa.Column("emergency_id", sa.Uuid(), nullable=False),
        sa.Column("trail", Geography("LineString"), nullable=False),
        sa.Column("point_count", sa.Integer(), nullable=False),
        sa.Column("started_at", TIMESTAMPTZ, nullable=False),
        sa.Column("ended_at", TIMESTAMPTZ, nullable=False),
        sa.PrimaryKeyConstraint("emergency_id", name="pk_emergency_tracks"),
        sa.ForeignKeyConstraint(
            ["emergency_id"],
            [f"{SCHEMA}.emergencies.id"],
            name="fk_emergency_tracks_emergency_id_emergencies",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_emergency_tracks_trail",
        "emergency_tracks",
        ["trail"],
        schema=SCHEMA,
        postgresql_using="gist",
    )

    op.create_table(
        "emergency_calls",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("emergency_id", sa.Uuid(), nullable=False),
        sa.Column("dispatcher_id", sa.Uuid(), nullable=False),
        sa.Column("twilio_call_sid", sa.Text()),
        sa.Column("status", call_status, nullable=False),
        sa.Column("last_event_seq", sa.Integer(), nullable=False),
        sa.Column("requested_at", TIMESTAMPTZ, nullable=False),
        sa.Column("answered_at", TIMESTAMPTZ),
        sa.Column("ended_at", TIMESTAMPTZ),
        sa.Column("duration_sec", sa.Integer()),
        sa.PrimaryKeyConstraint("id", name="pk_emergency_calls"),
        sa.ForeignKeyConstraint(
            ["emergency_id"],
            [f"{SCHEMA}.emergencies.id"],
            name="fk_emergency_calls_emergency_id_emergencies",
        ),
        sa.UniqueConstraint("twilio_call_sid", name="uq_emergency_calls_twilio_call_sid"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_emergency_calls_emergency_id", "emergency_calls", ["emergency_id"], schema=SCHEMA
    )

    op.create_table(
        "audit_log",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("actor_id", sa.Uuid()),
        sa.Column("action", sa.String(60), nullable=False),
        sa.Column("target_type", sa.String(40), nullable=False),
        sa.Column("target_id", sa.Text()),
        sa.Column("details", pg.JSONB()),
        sa.Column("created_at", TIMESTAMPTZ, server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_audit_log"),
        schema=SCHEMA,
    )


def downgrade() -> None:
    # The schema stays: it belongs to infra/postgres/init and carries the default privileges.
    for table in (
        "audit_log",
        "emergency_calls",
        "emergency_tracks",
        "emergency_status_history",
        "emergencies",
    ):
        op.drop_table(table, schema=SCHEMA)
    for enum in reversed(ENUMS):
        enum.drop(op.get_bind(), checkfirst=False)
