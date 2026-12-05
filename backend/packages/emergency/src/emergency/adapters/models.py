"""SQLAlchemy 2.x models of schema ``emergency`` (architecture.md §4.3, SAD Table 3.17, Figure 15).

The Emergency service only reads these tables (``emergency_svc`` = SELECT, D4-6); the writer is the
worker's archive consumer (``emergency_archive``). Tables are created by Alembic
(``packages/emergency/migrations``), never by ``create_all``; ``alembic check`` in the tests keeps
this module and the migrations identical.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    MetaData,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ENUM, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import UserDefinedType

SCHEMA = "emergency"

NAMING_CONVENTION = {
    "pk": "pk_%(table_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ix": "ix_%(table_name)s_%(column_0_name)s",
}


class Geography(UserDefinedType[str]):
    """PostGIS ``geography(<type>,<srid>)``.

    Bind EWKT text (``SRID=4326;POINT(lng lat)``, longitude first). A plain SELECT returns hex EWKB;
    use ``ST_X(col::geometry)`` / ``ST_AsGeoJSON(col)`` to read coordinates.
    """

    cache_ok = True

    def __init__(self, geometry_type: str = "Point", srid: int | str = 4326) -> None:
        self.geometry_type = geometry_type
        self.srid = int(srid)  # reflection passes the type arguments as strings

    def get_col_spec(self, **_: Any) -> str:
        return f"geography({self.geometry_type},{self.srid})"


class Base(DeclarativeBase):
    metadata = MetaData(schema=SCHEMA, naming_convention=NAMING_CONVENTION)
    type_annotation_map = {  # noqa: RUF012 - SQLAlchemy declarative attribute
        str: Text,
        datetime: DateTime(timezone=True),
        dict[str, Any]: JSONB(none_as_null=True),
    }


emergency_branch = ENUM(
    "POLICE", "AMBULANCE", "FIRE", "UNCLASSIFIED", name="emergency_branch", schema=SCHEMA
)
emergency_priority = ENUM("P1", "P2", "P3", name="emergency_priority", schema=SCHEMA)
emergency_status = ENUM(
    "RECEIVED",
    "ACKNOWLEDGED",
    "DISPATCHED",
    "ON_SCENE",
    "CLOSED",
    "CANCELLED",
    "FALSE_ALARM",
    name="emergency_status",
    schema=SCHEMA,
)
call_status = ENUM(
    "QUEUED",
    "RINGING",
    "IN_PROGRESS",
    "COMPLETED",
    "FAILED",
    "NO_ANSWER",
    name="call_status",
    schema=SCHEMA,
)
# Own copy of the identity enum: the two stores share no types.
kyc_status = ENUM("UNVERIFIED", "PENDING", "VERIFIED", "REJECTED", name="kyc_status", schema=SCHEMA)


class Emergency(Base):
    """One SOS alert, upserted from the snapshot of every archive event (D4-6)."""

    __tablename__ = "emergencies"
    __table_args__ = (
        Index("ix_emergencies_initial_location", "initial_location", postgresql_using="gist"),
        Index("ix_emergencies_status_created_at", "status", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)  # = Redis alert id, never generated here
    reporter_id: Mapped[UUID]  # logical reference to identity users.id
    reporter_phone: Mapped[str | None]  # never in an API response; NULL 90 days after close
    reporter_kyc_status: Mapped[str] = mapped_column(kyc_status)  # at send time (D6-3)
    branch: Mapped[str] = mapped_column(emergency_branch)
    sub_type: Mapped[str | None] = mapped_column(String(40))
    priority: Mapped[str] = mapped_column(emergency_priority)
    status: Mapped[str] = mapped_column(emergency_status)
    initial_location: Mapped[str] = mapped_column(Geography("Point", 4326))
    audio_key: Mapped[str | None]
    handled_by: Mapped[UUID | None]  # logical reference
    last_event_seq: Mapped[int]
    created_at: Mapped[datetime]  # SOS time from the event, so no now() default
    acknowledged_at: Mapped[datetime | None]
    dispatched_at: Mapped[datetime | None]
    on_scene_at: Mapped[datetime | None]
    closed_at: Mapped[datetime | None]


class EmergencyStatusHistory(Base):
    """Insert-only; ``source_event_id`` (stream entry id) makes redelivery harmless (D4-3)."""

    __tablename__ = "emergency_status_history"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    emergency_id: Mapped[UUID] = mapped_column(ForeignKey(Emergency.id), index=True)
    source_event_id: Mapped[str] = mapped_column(unique=True)
    from_status: Mapped[str | None] = mapped_column(emergency_status)
    to_status: Mapped[str] = mapped_column(emergency_status)
    actor_id: Mapped[UUID | None]  # logical reference
    changed_at: Mapped[datetime]


class EmergencyTrack(Base):
    """Full GPS trail, written once when the alert closes."""

    __tablename__ = "emergency_tracks"
    __table_args__ = (Index("ix_emergency_tracks_trail", "trail", postgresql_using="gist"),)

    emergency_id: Mapped[UUID] = mapped_column(ForeignKey(Emergency.id), primary_key=True)
    trail: Mapped[str] = mapped_column(Geography("LineString", 4326))
    point_count: Mapped[int]
    started_at: Mapped[datetime]
    ended_at: Mapped[datetime]


class EmergencyCall(Base):
    """One FR-13 call; ``id`` is created by the Emergency service."""

    __tablename__ = "emergency_calls"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    emergency_id: Mapped[UUID] = mapped_column(ForeignKey(Emergency.id), index=True)
    dispatcher_id: Mapped[UUID]  # logical reference
    twilio_call_sid: Mapped[str | None] = mapped_column(unique=True)  # stays NULL in M3 (ADR-011)
    status: Mapped[str] = mapped_column(call_status)
    last_event_seq: Mapped[int]
    requested_at: Mapped[datetime]
    answered_at: Mapped[datetime | None]
    ended_at: Mapped[datetime | None]
    duration_sec: Mapped[int | None]


class AuditLog(Base):
    """Dispatcher actions. Insert-only."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    actor_id: Mapped[UUID | None]  # logical reference
    action: Mapped[str] = mapped_column(String(60))
    target_type: Mapped[str] = mapped_column(String(40))
    target_id: Mapped[str | None]
    details: Mapped[dict[str, Any] | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
