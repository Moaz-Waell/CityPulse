"""SQLAlchemy 2.x models of schema ``civic`` (architecture.md §4.2, SAD Table 3.16, Figure 14).

Tables are created by Alembic (``packages/civic/migrations``), never by ``create_all``;
``alembic check`` in the tests keeps this module and the migrations identical. The two analytics
materialized views (``mv_defect_heatmap``, ``mv_response_times``) live only in the migration:
SQLAlchemy has no table object for them, and readers query them with SQL.

User columns (``reporter_id``, ``user_id``, ``uploaded_by``, ``assigned_by``, ``actor_id``,
``rated_by``, ``raised_by``, ``decided_by``) are logical references to ``identity_db.users.id``
(the JWT ``sub``): plain UUIDs, never foreign keys.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    MetaData,
    SmallInteger,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ENUM, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import UserDefinedType

SCHEMA = "civic"

NAMING_CONVENTION = {
    "pk": "pk_%(table_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ix": "ix_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
}

# The 8 "open" states of the 30 m dedup rule and of the heatmap (architecture.md §3.E).
OPEN_TICKET_STATUSES = (
    "SUBMITTED",
    "TRIAGED",
    "ASSIGNED",
    "EN_ROUTE",
    "IN_PROGRESS",
    "RESOLVED",
    "DISPUTED_ESCALATED",
    "REOPENED",
)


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


ticket_status = ENUM(
    "SUBMITTED",
    "TRIAGED",
    "ASSIGNED",
    "EN_ROUTE",
    "IN_PROGRESS",
    "RESOLVED",
    "CLOSED_VERIFIED",
    "CLOSED_AUTO",
    "DISPUTED_ESCALATED",
    "REOPENED",
    "CLOSED_BY_MANAGER",
    "REJECTED",
    name="ticket_status",
    schema=SCHEMA,
)
ticket_severity = ENUM("LOW", "MEDIUM", "HIGH", name="ticket_severity", schema=SCHEMA)
subscriber_source = ENUM("REPORTER", "UPVOTE", name="subscriber_source", schema=SCHEMA)
media_type = ENUM("INITIAL", "COMPLETION", "DISPUTE", name="media_type", schema=SCHEMA)
work_order_status = ENUM(
    "ACTIVE", "COMPLETED", "CANCELLED", name="work_order_status", schema=SCHEMA
)
dispute_status = ENUM("OPEN", "ACCEPTED", "REJECTED", name="dispute_status", schema=SCHEMA)

TRUE = text("true")


# ---------------------------------------------------------------- configuration (ADR-009, D4-2)
class Department(Base):
    """Adding a department = one INSERT (QA 5.5)."""

    __tablename__ = "departments"

    id: Mapped[int] = mapped_column(SmallInteger, Identity(always=True), primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    is_active: Mapped[bool] = mapped_column(server_default=TRUE)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Category(Base):
    """Report category; cached in Redis ``civic:categories`` for 60 s (D5-2)."""

    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(SmallInteger, Identity(always=True), primary_key=True)
    department_id: Mapped[int] = mapped_column(SmallInteger, ForeignKey(Department.id), index=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    sla_hours: Mapped[int] = mapped_column(Integer)
    sort_order: Mapped[int] = mapped_column(SmallInteger)
    is_active: Mapped[bool] = mapped_column(server_default=TRUE)


class Zone(Base):
    """City zone; a new ticket's ``zone_id`` comes from ``ST_Within(location, boundary)``."""

    __tablename__ = "zones"
    __table_args__ = (Index("ix_zones_boundary", "boundary", postgresql_using="gist"),)

    id: Mapped[int] = mapped_column(Integer, Identity(always=True), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    boundary: Mapped[str] = mapped_column(Geography("Polygon", 4326))
    is_active: Mapped[bool] = mapped_column(server_default=TRUE)


class Crew(Base):
    __tablename__ = "crews"

    id: Mapped[int] = mapped_column(Integer, Identity(always=True), primary_key=True)
    zone_id: Mapped[int] = mapped_column(ForeignKey(Zone.id), index=True)
    department_id: Mapped[int] = mapped_column(SmallInteger, ForeignKey(Department.id), index=True)
    name: Mapped[str] = mapped_column(String(80))
    is_active: Mapped[bool] = mapped_column(server_default=TRUE)


class CrewMember(Base):
    """A WORKER user in a crew (``user_id`` = logical reference)."""

    __tablename__ = "crew_members"

    crew_id: Mapped[int] = mapped_column(ForeignKey(Crew.id), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(primary_key=True)
    display_name: Mapped[str] = mapped_column(String(120))  # snapshot of the user's name
    is_lead: Mapped[bool] = mapped_column(server_default=text("false"))
    joined_at: Mapped[datetime] = mapped_column(server_default=func.now())


# ---------------------------------------------------------------- tickets and their children
class Ticket(Base):
    """One civic issue. The unique ``intake_receipt_id`` makes intake redelivery harmless."""

    __tablename__ = "tickets"
    __table_args__ = (
        Index("ix_tickets_location", "location", postgresql_using="gist"),
        Index("ix_tickets_category_id_status", "category_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    intake_receipt_id: Mapped[UUID] = mapped_column(unique=True)
    reporter_id: Mapped[UUID] = mapped_column(index=True)
    category_id: Mapped[int] = mapped_column(SmallInteger, ForeignKey(Category.id))
    zone_id: Mapped[int | None] = mapped_column(ForeignKey(Zone.id), index=True)
    # Set by triage (LOW|MEDIUM|HIGH, SAD Table 4.4); intake has no severity, so MEDIUM until then.
    severity: Mapped[str] = mapped_column(ticket_severity, server_default=text("'MEDIUM'"))
    status: Mapped[str] = mapped_column(ticket_status)
    location: Mapped[str] = mapped_column(Geography("Point", 4326))
    landmark_text: Mapped[str | None] = mapped_column(String(200))
    upvote_count: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())
    resolved_at: Mapped[datetime | None]
    closed_at: Mapped[datetime | None]


class WorkOrder(Base):
    """One crew assignment; many per ticket over time, at most one ACTIVE."""

    __tablename__ = "work_orders"
    __table_args__ = (
        Index(
            "uq_work_orders_ticket_id_active",
            "ticket_id",
            unique=True,
            postgresql_where=text("status = 'ACTIVE'"),
        ),
        Index("ix_work_orders_crew_id_status", "crew_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    ticket_id: Mapped[UUID] = mapped_column(ForeignKey(Ticket.id), index=True)
    crew_id: Mapped[int] = mapped_column(ForeignKey(Crew.id))
    assigned_by: Mapped[UUID]
    status: Mapped[str] = mapped_column(work_order_status)
    assigned_at: Mapped[datetime] = mapped_column(server_default=func.now())
    completed_at: Mapped[datetime | None]


class TicketSubscriber(Base):
    """Reporter + every upvoter; the PK blocks double upvotes."""

    __tablename__ = "ticket_subscribers"

    ticket_id: Mapped[UUID] = mapped_column(ForeignKey(Ticket.id), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(subscriber_source)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class TicketStatusHistory(Base):
    """Insert-only; ``actor_id`` NULL = system timer. Source of ``mv_response_times``."""

    __tablename__ = "ticket_status_history"
    __table_args__ = (
        Index("ix_ticket_status_history_ticket_id_changed_at", "ticket_id", "changed_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    ticket_id: Mapped[UUID] = mapped_column(ForeignKey(Ticket.id))
    from_status: Mapped[str | None] = mapped_column(ticket_status)
    to_status: Mapped[str] = mapped_column(ticket_status)
    actor_id: Mapped[UUID | None]
    actor_role: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str | None]
    changed_at: Mapped[datetime] = mapped_column(server_default=func.now())


class TicketMedia(Base):
    """INITIAL (1-3 per ticket), COMPLETION and DISPUTE photo keys."""

    __tablename__ = "ticket_media"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    ticket_id: Mapped[UUID] = mapped_column(ForeignKey(Ticket.id), index=True)
    work_order_id: Mapped[UUID | None] = mapped_column(ForeignKey(WorkOrder.id), index=True)
    media_type: Mapped[str] = mapped_column(media_type)
    storage_key: Mapped[str] = mapped_column(unique=True)
    capture_location: Mapped[str | None] = mapped_column(Geography("Point", 4326))
    captured_at: Mapped[datetime | None]
    uploaded_by: Mapped[UUID]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Rating(Base):
    """One per work order; both ratings 1-5."""

    __tablename__ = "ratings"
    __table_args__ = (
        CheckConstraint("speed_rating BETWEEN 1 AND 5", name="speed_rating_1_5"),
        CheckConstraint("quality_rating BETWEEN 1 AND 5", name="quality_rating_1_5"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    work_order_id: Mapped[UUID] = mapped_column(ForeignKey(WorkOrder.id), unique=True)
    rated_by: Mapped[UUID]
    speed_rating: Mapped[int] = mapped_column(SmallInteger)
    quality_rating: Mapped[int] = mapped_column(SmallInteger)
    comment: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Dispute(Base):
    """One per work order; accept -> REOPENED, reject -> CLOSED_BY_MANAGER."""

    __tablename__ = "disputes"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    work_order_id: Mapped[UUID] = mapped_column(ForeignKey(WorkOrder.id), unique=True)
    photo_media_id: Mapped[UUID] = mapped_column(ForeignKey(TicketMedia.id), index=True)
    raised_by: Mapped[UUID]
    reason: Mapped[str]
    status: Mapped[str] = mapped_column(dispute_status)
    decided_by: Mapped[UUID | None]
    decision_reason: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    decided_at: Mapped[datetime | None]


class AuditLog(Base):
    """Manager + dispatcher actions on tickets. Insert-only."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    actor_id: Mapped[UUID | None]
    action: Mapped[str] = mapped_column(String(60))
    target_type: Mapped[str] = mapped_column(String(40))
    target_id: Mapped[str | None]
    details: Mapped[dict[str, Any] | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
