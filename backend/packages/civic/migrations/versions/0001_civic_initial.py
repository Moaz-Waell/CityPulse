"""schema civic initial tables + analytics materialized views (SAD Table 3.16, architecture.md §4.2)

Revision ID: 0001_civic_initial
Revises:
Create Date: 2026-12-05

The schema, PostGIS and the default privileges (civic_svc = DML on tables, USAGE on sequences)
come from infra/postgres/init; this revision creates none of them. The two FR-14 materialized
views are owned by civic_svc, because only the owner may REFRESH them and the worker's civic
module logs in as civic_svc.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op
from alembic.util import CommandError
from sqlalchemy.dialects import postgresql as pg
from sqlalchemy.types import UserDefinedType

revision: str = "0001_civic_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "civic"
TIMESTAMPTZ = sa.DateTime(timezone=True)
NOW = sa.text("now()")
TRUE = sa.text("true")
UUID_DEFAULT = sa.text("gen_random_uuid()")
MV_OWNER = "civic_svc"


def _enum(name: str, *values: str) -> pg.ENUM:
    return pg.ENUM(*values, name=name, schema=SCHEMA, create_type=False)


ticket_status = _enum(
    "ticket_status",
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
)
ticket_severity = _enum("ticket_severity", "LOW", "MEDIUM", "HIGH")
subscriber_source = _enum("subscriber_source", "REPORTER", "UPVOTE")
media_type = _enum("media_type", "INITIAL", "COMPLETION", "DISPUTE")
work_order_status = _enum("work_order_status", "ACTIVE", "COMPLETED", "CANCELLED")
dispute_status = _enum("dispute_status", "OPEN", "ACCEPTED", "REJECTED")
ENUMS = (
    ticket_status,
    ticket_severity,
    subscriber_source,
    media_type,
    work_order_status,
    dispute_status,
)

TABLES = (  # creation order; dropped in reverse
    "departments",
    "categories",
    "zones",
    "crews",
    "crew_members",
    "tickets",
    "work_orders",
    "ticket_subscribers",
    "ticket_status_history",
    "ticket_media",
    "ratings",
    "disputes",
    "audit_log",
)

# The 8 "open" states (architecture.md §3.E). Cell = ~200 m grid (0.002 degrees).
MV_DEFECT_HEATMAP = """
CREATE MATERIALIZED VIEW civic.mv_defect_heatmap AS
SELECT t.category_id,
       ST_SnapToGrid(t.location::geometry, 0.002)::geometry(Point, 4326) AS cell,
       count(*)::integer AS open_count
FROM civic.tickets AS t
WHERE t.status IN ('SUBMITTED', 'TRIAGED', 'ASSIGNED', 'EN_ROUTE', 'IN_PROGRESS',
                   'RESOLVED', 'DISPUTED_ESCALATED', 'REOPENED')
GROUP BY t.category_id, ST_SnapToGrid(t.location::geometry, 0.002)::geometry(Point, 4326)
WITH DATA
"""

# One row per work order that reached RESOLVED. The history has no work_order_id, so a work order
# owns the ticket's first RESOLVED transition between its own assignment and the ticket's next
# assignment (a REOPENED ticket gets a new work order, which owns the next RESOLVED).
MV_RESPONSE_TIMES = """
CREATE MATERIALIZED VIEW civic.mv_response_times AS
WITH wo AS (
    SELECT w.id, w.ticket_id, w.crew_id, w.assigned_at,
           lead(w.assigned_at) OVER (PARTITION BY w.ticket_id
                                     ORDER BY w.assigned_at, w.id) AS next_assigned_at
    FROM civic.work_orders AS w
)
SELECT wo.id AS work_order_id,
       wo.ticket_id,
       t.category_id,
       wo.crew_id,
       wo.assigned_at,
       r.resolved_at,
       round(EXTRACT(EPOCH FROM r.resolved_at - wo.assigned_at) / 60, 2) AS minutes_to_resolve
FROM wo
JOIN civic.tickets AS t ON t.id = wo.ticket_id
JOIN LATERAL (
    SELECT min(h.changed_at) AS resolved_at
    FROM civic.ticket_status_history AS h
    WHERE h.ticket_id = wo.ticket_id
      AND h.to_status = 'RESOLVED'
      AND h.changed_at >= wo.assigned_at
      AND (wo.next_assigned_at IS NULL OR h.changed_at < wo.next_assigned_at)
) AS r ON r.resolved_at IS NOT NULL
WITH DATA
"""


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


def _fk(table: str, column: str, target: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column], [f"{SCHEMA}.{target}.id"], name=f"fk_{table}_{column}_{target}"
    )


def _index(table: str, *columns: str, **kw: Any) -> None:
    op.create_index(f"ix_{table}_{'_'.join(columns)}", table, list(columns), schema=SCHEMA, **kw)


def _create_config_tables() -> None:
    op.create_table(
        "departments",
        sa.Column("id", sa.SmallInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=TRUE, nullable=False),
        sa.Column("created_at", TIMESTAMPTZ, server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_departments"),
        sa.UniqueConstraint("code", name="uq_departments_code"),
        schema=SCHEMA,
    )

    op.create_table(
        "categories",
        sa.Column("id", sa.SmallInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("department_id", sa.SmallInteger(), nullable=False),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("sla_hours", sa.Integer(), nullable=False),
        sa.Column("sort_order", sa.SmallInteger(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=TRUE, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_categories"),
        _fk("categories", "department_id", "departments"),
        sa.UniqueConstraint("code", name="uq_categories_code"),
        schema=SCHEMA,
    )
    _index("categories", "department_id")

    op.create_table(
        "zones",
        sa.Column("id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("boundary", Geography("Polygon"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=TRUE, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_zones"),
        schema=SCHEMA,
    )
    _index("zones", "boundary", postgresql_using="gist")

    op.create_table(
        "crews",
        sa.Column("id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("zone_id", sa.Integer(), nullable=False),
        sa.Column("department_id", sa.SmallInteger(), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=TRUE, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_crews"),
        _fk("crews", "zone_id", "zones"),
        _fk("crews", "department_id", "departments"),
        schema=SCHEMA,
    )
    _index("crews", "zone_id")
    _index("crews", "department_id")

    op.create_table(
        "crew_members",
        sa.Column("crew_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("display_name", sa.String(120), nullable=False),
        sa.Column("is_lead", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("joined_at", TIMESTAMPTZ, server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("crew_id", "user_id", name="pk_crew_members"),
        _fk("crew_members", "crew_id", "crews"),
        schema=SCHEMA,
    )


def _create_ticket_tables() -> None:
    op.create_table(
        "tickets",
        sa.Column("id", sa.Uuid(), server_default=UUID_DEFAULT, nullable=False),
        sa.Column("intake_receipt_id", sa.Uuid(), nullable=False),
        sa.Column("reporter_id", sa.Uuid(), nullable=False),
        sa.Column("category_id", sa.SmallInteger(), nullable=False),
        sa.Column("zone_id", sa.Integer()),
        sa.Column("severity", ticket_severity, server_default=sa.text("'MEDIUM'"), nullable=False),
        sa.Column("status", ticket_status, nullable=False),
        sa.Column("location", Geography("Point"), nullable=False),
        sa.Column("landmark_text", sa.String(200)),
        sa.Column("upvote_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("created_at", TIMESTAMPTZ, server_default=NOW, nullable=False),
        sa.Column("updated_at", TIMESTAMPTZ, server_default=NOW, nullable=False),
        sa.Column("resolved_at", TIMESTAMPTZ),
        sa.Column("closed_at", TIMESTAMPTZ),
        sa.PrimaryKeyConstraint("id", name="pk_tickets"),
        _fk("tickets", "category_id", "categories"),
        _fk("tickets", "zone_id", "zones"),
        sa.UniqueConstraint("intake_receipt_id", name="uq_tickets_intake_receipt_id"),
        schema=SCHEMA,
    )
    _index("tickets", "location", postgresql_using="gist")
    _index("tickets", "category_id", "status")
    _index("tickets", "reporter_id")
    _index("tickets", "zone_id")

    op.create_table(
        "work_orders",
        sa.Column("id", sa.Uuid(), server_default=UUID_DEFAULT, nullable=False),
        sa.Column("ticket_id", sa.Uuid(), nullable=False),
        sa.Column("crew_id", sa.Integer(), nullable=False),
        sa.Column("assigned_by", sa.Uuid(), nullable=False),
        sa.Column("status", work_order_status, nullable=False),
        sa.Column("assigned_at", TIMESTAMPTZ, server_default=NOW, nullable=False),
        sa.Column("completed_at", TIMESTAMPTZ),
        sa.PrimaryKeyConstraint("id", name="pk_work_orders"),
        _fk("work_orders", "ticket_id", "tickets"),
        _fk("work_orders", "crew_id", "crews"),
        schema=SCHEMA,
    )
    _index("work_orders", "ticket_id")
    _index("work_orders", "crew_id", "status")
    op.create_index(
        "uq_work_orders_ticket_id_active",
        "work_orders",
        ["ticket_id"],
        unique=True,
        schema=SCHEMA,
        postgresql_where=sa.text("status = 'ACTIVE'"),
    )

    op.create_table(
        "ticket_subscribers",
        sa.Column("ticket_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("source", subscriber_source, nullable=False),
        sa.Column("created_at", TIMESTAMPTZ, server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("ticket_id", "user_id", name="pk_ticket_subscribers"),
        _fk("ticket_subscribers", "ticket_id", "tickets"),
        schema=SCHEMA,
    )

    op.create_table(
        "ticket_status_history",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("ticket_id", sa.Uuid(), nullable=False),
        sa.Column("from_status", ticket_status),
        sa.Column("to_status", ticket_status, nullable=False),
        sa.Column("actor_id", sa.Uuid()),
        sa.Column("actor_role", sa.String(20), nullable=False),
        sa.Column("reason", sa.Text()),
        sa.Column("changed_at", TIMESTAMPTZ, server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_ticket_status_history"),
        _fk("ticket_status_history", "ticket_id", "tickets"),
        schema=SCHEMA,
    )
    _index("ticket_status_history", "ticket_id", "changed_at")

    op.create_table(
        "ticket_media",
        sa.Column("id", sa.Uuid(), server_default=UUID_DEFAULT, nullable=False),
        sa.Column("ticket_id", sa.Uuid(), nullable=False),
        sa.Column("work_order_id", sa.Uuid()),
        sa.Column("media_type", media_type, nullable=False),
        sa.Column("storage_key", sa.Text(), nullable=False),
        sa.Column("capture_location", Geography("Point")),
        sa.Column("captured_at", TIMESTAMPTZ),
        sa.Column("uploaded_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", TIMESTAMPTZ, server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_ticket_media"),
        _fk("ticket_media", "ticket_id", "tickets"),
        _fk("ticket_media", "work_order_id", "work_orders"),
        sa.UniqueConstraint("storage_key", name="uq_ticket_media_storage_key"),
        schema=SCHEMA,
    )
    _index("ticket_media", "ticket_id")
    _index("ticket_media", "work_order_id")

    op.create_table(
        "ratings",
        sa.Column("id", sa.Uuid(), server_default=UUID_DEFAULT, nullable=False),
        sa.Column("work_order_id", sa.Uuid(), nullable=False),
        sa.Column("rated_by", sa.Uuid(), nullable=False),
        sa.Column("speed_rating", sa.SmallInteger(), nullable=False),
        sa.Column("quality_rating", sa.SmallInteger(), nullable=False),
        sa.Column("comment", sa.Text()),
        sa.Column("created_at", TIMESTAMPTZ, server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_ratings"),
        _fk("ratings", "work_order_id", "work_orders"),
        sa.UniqueConstraint("work_order_id", name="uq_ratings_work_order_id"),
        sa.CheckConstraint("speed_rating BETWEEN 1 AND 5", name="ck_ratings_speed_rating_1_5"),
        sa.CheckConstraint("quality_rating BETWEEN 1 AND 5", name="ck_ratings_quality_rating_1_5"),
        schema=SCHEMA,
    )

    op.create_table(
        "disputes",
        sa.Column("id", sa.Uuid(), server_default=UUID_DEFAULT, nullable=False),
        sa.Column("work_order_id", sa.Uuid(), nullable=False),
        sa.Column("photo_media_id", sa.Uuid(), nullable=False),
        sa.Column("raised_by", sa.Uuid(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", dispute_status, nullable=False),
        sa.Column("decided_by", sa.Uuid()),
        sa.Column("decision_reason", sa.Text()),
        sa.Column("created_at", TIMESTAMPTZ, server_default=NOW, nullable=False),
        sa.Column("decided_at", TIMESTAMPTZ),
        sa.PrimaryKeyConstraint("id", name="pk_disputes"),
        _fk("disputes", "work_order_id", "work_orders"),
        _fk("disputes", "photo_media_id", "ticket_media"),
        sa.UniqueConstraint("work_order_id", name="uq_disputes_work_order_id"),
        schema=SCHEMA,
    )
    _index("disputes", "photo_media_id")

    op.create_table(
        "audit_log",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("actor_id", sa.Uuid()),
        sa.Column("action", sa.String(60), nullable=False),
        sa.Column("target_type", sa.String(40), nullable=False),
        sa.Column("target_id", sa.Text()),
        sa.Column("details", pg.JSONB()),
        sa.Column("created_at", TIMESTAMPTZ, server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_audit_log"),
        schema=SCHEMA,
    )


def _create_materialized_views() -> None:
    # Plain-column unique indexes (no WHERE, no expression): needed by REFRESH ... CONCURRENTLY.
    op.execute(MV_DEFECT_HEATMAP)
    op.execute(
        "CREATE UNIQUE INDEX uq_mv_defect_heatmap_category_id_cell "
        "ON civic.mv_defect_heatmap (category_id, cell)"
    )
    op.execute(MV_RESPONSE_TIMES)
    op.execute(
        "CREATE UNIQUE INDEX uq_mv_response_times_work_order_id "
        "ON civic.mv_response_times (work_order_id)"
    )
    for view in ("mv_defect_heatmap", "mv_response_times"):
        op.execute(f"ALTER MATERIALIZED VIEW civic.{view} OWNER TO {MV_OWNER}")


def upgrade() -> None:
    _require_postgis()
    for enum in ENUMS:
        enum.create(op.get_bind(), checkfirst=False)
    _create_config_tables()
    _create_ticket_tables()
    _create_materialized_views()


def downgrade() -> None:
    # The schema stays: it belongs to infra/postgres/init and carries the default privileges.
    op.execute("DROP MATERIALIZED VIEW civic.mv_response_times")
    op.execute("DROP MATERIALIZED VIEW civic.mv_defect_heatmap")
    for table in reversed(TABLES):
        op.drop_table(table, schema=SCHEMA)
    for enum in reversed(ENUMS):
        enum.drop(op.get_bind(), checkfirst=False)
