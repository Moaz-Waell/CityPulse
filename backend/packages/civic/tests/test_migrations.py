"""Migrations of schema ``civic``: round trip, constraints, 30 m rule, analytics views (P1-02 R6).

The ``server`` / ``db`` / ``seeded`` fixtures (conftest.py) start PostGIS with the real
infra/postgres/init scripts. They are typed ``Any`` here because pytest's importlib mode does not
let a test module import ``conftest``.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any, NoReturn
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from alembic.util import CommandError
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

PACKAGE = Path(__file__).resolve().parents[1]
DB = "citypulse_db"
SCHEMA = "civic"
ADMIN = "postgres"
TABLES = {
    "departments",
    "categories",
    "zones",
    "crews",
    "crew_members",
    "tickets",
    "ticket_subscribers",
    "ticket_media",
    "work_orders",
    "ticket_status_history",
    "ratings",
    "disputes",
    "audit_log",
}
VIEWS = {"mv_defect_heatmap", "mv_response_times"}
ENUMS = {
    "ticket_status": [  # SAD Table 1.3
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
    ],
    "ticket_severity": ["LOW", "MEDIUM", "HIGH"],
    "subscriber_source": ["REPORTER", "UPVOTE"],
    "media_type": ["INITIAL", "COMPLETION", "DISPUTE"],
    "work_order_status": ["ACTIVE", "COMPLETED", "CANCELLED"],
    "dispute_status": ["OPEN", "ACCEPTED", "REJECTED"],
}

# The 30 m query of architecture.md §3.A, verbatim (unqualified table: run as civic_svc).
NEARBY_30M = """
SELECT id, status, upvote_count
FROM civic.tickets
WHERE category_id = :category_id
  AND status IN ('SUBMITTED','TRIAGED','ASSIGNED','EN_ROUTE','IN_PROGRESS',
                 'RESOLVED','DISPUTED_ESCALATED','REOPENED')
  AND ST_DWithin(
        location,
        ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography,
        30
      )
ORDER BY ST_Distance(location, ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography)
LIMIT 1
"""

LNG, LAT = 31.2357, 30.0444  # Tahrir Square, inside zone 1 (Downtown)


def _ticket(
    ticket_id: str,
    *,
    status: str = "SUBMITTED",
    category_id: int = 1,
    location: str = f"SRID=4326;POINT({LNG} {LAT})",
    receipt: str | None = None,
) -> tuple[str, dict[str, Any]]:
    """Unqualified ``tickets``: civic_svc's search_path is ``civic, public``."""
    return (
        "INSERT INTO tickets (id, intake_receipt_id, reporter_id, category_id, status, location) "
        "VALUES (CAST(:id AS uuid), CAST(:receipt AS uuid), gen_random_uuid(), :category_id, "
        "CAST(:status AS ticket_status), CAST(:location AS geography))",
        {
            "id": ticket_id,
            "receipt": receipt or str(uuid4()),
            "category_id": category_id,
            "status": status,
            "location": location,
        },
    )


def _work_order(
    work_order_id: str, ticket_id: str, *, status: str = "ACTIVE", assigned_at: str = "now()"
) -> tuple[str, dict[str, Any]]:
    return (
        "INSERT INTO work_orders (id, ticket_id, crew_id, assigned_by, status, assigned_at) "  # noqa: S608 - test literals, no user input
        "VALUES (CAST(:id AS uuid), CAST(:ticket AS uuid), 1, gen_random_uuid(), "
        f"CAST(:status AS work_order_status), {assigned_at})",
        {"id": work_order_id, "ticket": ticket_id, "status": status},
    )


def _history(ticket_id: str, from_status: str | None, to_status: str, at: str) -> Any:
    return (
        "INSERT INTO ticket_status_history (ticket_id, from_status, to_status, actor_role, "  # noqa: S608 - test literals, no user input
        "changed_at) VALUES (CAST(:ticket AS uuid), CAST(:from AS ticket_status), "
        f"CAST(:to AS ticket_status), 'WORKER', {at})",
        {"ticket": ticket_id, "from": from_status, "to": to_status},
    )


def _enums(db: Any) -> dict[str, list[str]]:
    rows = db.run(
        (
            "SELECT t.typname, array_agg(e.enumlabel::text ORDER BY e.enumsortorder) "
            "FROM pg_type t JOIN pg_enum e ON e.enumtypid = t.oid "
            "JOIN pg_namespace n ON n.oid = t.typnamespace "
            "WHERE n.nspname = :schema GROUP BY t.typname",
            {"schema": SCHEMA},
        )
    )
    return {name: list(labels) for name, labels in rows}


def _tables(db: Any) -> set[str]:
    rows = db.run(("SELECT tablename FROM pg_tables WHERE schemaname = :s", {"s": SCHEMA}))
    return {name for (name,) in rows}


def _views(db: Any) -> dict[str, str]:
    rows = db.run(
        ("SELECT matviewname, matviewowner FROM pg_matviews WHERE schemaname = :s", {"s": SCHEMA})
    )
    return dict(rows)


@pytest.mark.parametrize(
    ("ci", "outcome"), [("true", pytest.fail.Exception), ("", pytest.skip.Exception)]
)
def test_missing_docker_fails_in_ci_and_skips_locally(
    monkeypatch: pytest.MonkeyPatch,
    docker_missing: Callable[[str], NoReturn],
    ci: str,
    outcome: type[BaseException],
) -> None:
    monkeypatch.setenv("CI", ci)
    with pytest.raises(outcome):
        docker_missing("test")


def test_upgrade_downgrade_upgrade(server: Any) -> None:
    server.alembic(command.upgrade, "head")
    assert _tables(server) == TABLES | {"alembic_version"}
    assert set(_views(server)) == VIEWS
    server.alembic(command.downgrade, "base")
    assert _tables(server) == {"alembic_version"}
    assert _views(server) == {}
    assert _enums(server) == {}
    server.alembic(command.upgrade, "head")
    assert _tables(server) == TABLES | {"alembic_version"}
    assert set(_views(server)) == VIEWS


def test_enum_values(db: Any) -> None:
    assert _enums(db) == ENUMS


def test_models_match_migrations(db: Any) -> None:
    db.alembic(command.check)


@pytest.mark.parametrize(
    ("change", "revert"),
    [
        (
            "ALTER TABLE civic.tickets ADD COLUMN drift TEXT",
            "ALTER TABLE civic.tickets DROP COLUMN drift",
        ),
        (
            # ticket_media: nullable and not used by a materialized view.
            "ALTER TABLE civic.ticket_media ALTER COLUMN capture_location "
            "TYPE geography(MultiPoint,4326) USING NULL",
            "ALTER TABLE civic.ticket_media ALTER COLUMN capture_location "
            "TYPE geography(Point,4326) USING NULL",
        ),
        (
            # The search_path compare_type hook must still see a changed enum label.
            "ALTER TYPE civic.dispute_status RENAME VALUE 'OPEN' TO 'OPENED'",
            "ALTER TYPE civic.dispute_status RENAME VALUE 'OPENED' TO 'OPEN'",
        ),
    ],
    ids=["extra-column", "geography-type", "enum-label"],
)
def test_check_detects_drift(db: Any, change: str, revert: str) -> None:
    db.run(change, commit=True)
    try:
        with pytest.raises(CommandError):
            db.alembic(command.check)
    finally:
        db.run(revert, commit=True)


def test_version_table_is_in_schema_civic(db: Any) -> None:
    # citypulse_db is shared with emergency: each package keeps its own history in its schema.
    rows = db.run("SELECT schemaname FROM pg_tables WHERE tablename = 'alembic_version'")
    assert [schema for (schema,) in rows] == ["civic"]
    heads = ScriptDirectory.from_config(Config(PACKAGE / "alembic.ini")).get_heads()
    assert db.run("SELECT version_num FROM civic.alembic_version") == [(h,) for h in heads]


def test_upgrade_without_postgis_fails_clearly(server: Any) -> None:
    async def admin(sql: str) -> None:
        engine = create_async_engine(
            server.url(ADMIN, "postgres"), poolclass=NullPool, isolation_level="AUTOCOMMIT"
        )
        async with engine.connect() as conn:
            await conn.execute(text(sql))
        await engine.dispose()

    asyncio.run(admin("CREATE DATABASE no_postgis TEMPLATE template0"))
    try:
        server.run("CREATE SCHEMA civic", database="no_postgis", commit=True)
        with pytest.raises(CommandError, match="PostGIS is not installed"):
            server.alembic(command.upgrade, "head", database="no_postgis")
    finally:
        asyncio.run(admin("DROP DATABASE no_postgis"))


def test_spatial_and_r3_indexes_exist(db: Any) -> None:
    rows = db.run(
        "SELECT indexname, indexdef FROM pg_indexes WHERE schemaname = 'civic' ORDER BY 1"
    )
    indexes = dict(rows)
    gist = sorted(name for name, sql in indexes.items() if "USING gist" in sql)
    assert gist == ["ix_tickets_location", "ix_zones_boundary"]
    for name in (
        "uq_tickets_intake_receipt_id",
        "uq_ticket_media_storage_key",
        "uq_ratings_work_order_id",
        "uq_disputes_work_order_id",
        "ix_tickets_category_id_status",
        "ix_tickets_reporter_id",
        "ix_work_orders_crew_id_status",
        "ix_ticket_status_history_ticket_id_changed_at",
        "uq_mv_defect_heatmap_category_id_cell",
        "uq_mv_response_times_work_order_id",
    ):
        assert name in indexes, name
    assert indexes["uq_work_orders_ticket_id_active"].endswith(
        "WHERE (status = 'ACTIVE'::civic.work_order_status)"
    )


def test_every_foreign_key_is_indexed(db: Any) -> None:
    """Each FK's columns are the leading columns of some index (PK, unique or plain)."""
    unindexed = db.run(
        """
        SELECT c.conrelid::regclass::text, c.conname
        FROM pg_constraint c
        WHERE c.contype = 'f' AND c.connamespace = 'civic'::regnamespace
          AND NOT EXISTS (
            SELECT 1 FROM pg_index i
            WHERE i.indrelid = c.conrelid
              AND (i.indkey::int2[])[0:array_length(c.conkey, 1) - 1] = c.conkey
          )
        """
    )
    assert unindexed == []


def test_user_columns_are_logical_references(db: Any) -> None:
    """No FK leaves schema civic (identity users live in another database)."""
    rows = db.run(
        "SELECT count(*) FROM pg_constraint WHERE contype = 'f' "
        "AND connamespace = 'civic'::regnamespace "
        "AND confrelid::regclass::text NOT LIKE 'civic.%'"
    )
    assert rows == [(0,)]


def test_duplicate_intake_receipt_fails(seeded: Any) -> None:
    receipt = str(uuid4())
    with pytest.raises(IntegrityError, match="uq_tickets_intake_receipt_id"):
        seeded.run(
            _ticket(str(uuid4()), receipt=receipt),
            _ticket(str(uuid4()), receipt=receipt),
            login="civic_svc",
        )


def test_second_active_work_order_fails(seeded: Any) -> None:
    ticket = str(uuid4())
    with pytest.raises(IntegrityError, match="uq_work_orders_ticket_id_active"):
        seeded.run(
            _ticket(ticket, status="ASSIGNED"),
            _work_order(str(uuid4()), ticket),
            _work_order(str(uuid4()), ticket),
            login="civic_svc",
        )


def test_inactive_work_orders_may_repeat(seeded: Any) -> None:
    ticket = str(uuid4())
    seeded.run(
        _ticket(ticket, status="ASSIGNED"),
        _work_order(str(uuid4()), ticket, status="CANCELLED"),
        _work_order(str(uuid4()), ticket, status="COMPLETED"),
        _work_order(str(uuid4()), ticket),
        login="civic_svc",
    )


@pytest.mark.parametrize(
    ("speed", "quality", "constraint"),
    [(6, 3, "ck_ratings_speed_rating_1_5"), (3, 0, "ck_ratings_quality_rating_1_5")],
)
def test_rating_out_of_range_fails(seeded: Any, speed: int, quality: int, constraint: str) -> None:
    ticket, work_order = str(uuid4()), str(uuid4())
    rating = (
        "INSERT INTO ratings (work_order_id, rated_by, speed_rating, quality_rating) "
        "VALUES (CAST(:wo AS uuid), gen_random_uuid(), :speed, :quality)",
        {"wo": work_order, "speed": speed, "quality": quality},
    )
    with pytest.raises(IntegrityError, match=constraint):
        seeded.run(
            _ticket(ticket, status="RESOLVED"),
            _work_order(work_order, ticket, status="COMPLETED"),
            rating,
            login="civic_svc",
        )


def test_nearby_30m_query(seeded: Any) -> None:
    """architecture.md §3.A: a ticket 29 m away matches, one 31 m away does not."""
    origin = f"ST_SetSRID(ST_MakePoint({LNG}, {LAT}), 4326)::geography"
    near, far = str(uuid4()), str(uuid4())

    def insert_at(ticket_id: str, metres: int, azimuth_deg: int) -> Any:
        return (
            "INSERT INTO tickets (id, intake_receipt_id, reporter_id, category_id, status, "  # noqa: S608 - test literals, no user input
            "location) VALUES (CAST(:id AS uuid), gen_random_uuid(), gen_random_uuid(), 1, "
            f"'SUBMITTED', ST_Project({origin}, {metres}, radians({azimuth_deg})))",
            {"id": ticket_id},
        )

    query = (NEARBY_30M, {"category_id": 1, "lng": LNG, "lat": LAT})
    distances = (
        f"SELECT id::text, round(ST_Distance(location, {origin})::numeric, 2) FROM tickets "  # noqa: S608 - test literals, no user input
        "WHERE id IN (CAST(:near AS uuid), CAST(:far AS uuid)) ORDER BY 2",
        {"near": near, "far": far},
    )
    both = (insert_at(near, 29, 0), insert_at(far, 31, 90))

    assert seeded.run(insert_at(far, 31, 90), query, login="civic_svc") == []
    match = seeded.run(*both, query, login="civic_svc")
    measured = seeded.run(*both, distances, login="civic_svc")

    print(f"30 m query: distances {[(i[:8], str(d)) for i, d in measured]} -> match {match}")
    assert [(str(row.id), row.status, row.upvote_count) for row in match] == [
        (near, "SUBMITTED", 0)
    ]
    assert [tuple(row) for row in measured] == [(near, Decimal("29.00")), (far, Decimal("31.00"))]


def test_views_are_owned_by_civic_svc(db: Any) -> None:
    assert _views(db) == {"mv_defect_heatmap": "civic_svc", "mv_response_times": "civic_svc"}


def test_view_columns(db: Any) -> None:
    rows = db.run(
        "SELECT c.relname, a.attname, format_type(a.atttypid, a.atttypmod) "
        "FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid "
        "WHERE c.relnamespace = 'civic'::regnamespace AND c.relkind = 'm' "
        "AND a.attnum > 0 ORDER BY c.relname, a.attnum"
    )
    columns: dict[str, list[tuple[str, str]]] = {}
    for view, column, type_ in rows:
        columns.setdefault(view, []).append((column, type_))
    assert columns == {
        "mv_defect_heatmap": [
            ("category_id", "smallint"),
            ("cell", "geometry(Point,4326)"),
            ("open_count", "integer"),
        ],
        "mv_response_times": [
            ("work_order_id", "uuid"),
            ("ticket_id", "uuid"),
            ("category_id", "smallint"),
            ("crew_id", "integer"),
            ("assigned_at", "timestamp with time zone"),
            ("resolved_at", "timestamp with time zone"),
            ("minutes_to_resolve", "numeric"),
        ],
    }


def test_heatmap_refreshes_concurrently_as_civic_svc(seeded: Any) -> None:
    near = "SRID=4326;POINT(31.2357 30.0444)"
    also_near = "SRID=4326;POINT(31.2358 30.0445)"  # same 0.002-degree cell
    rows = seeded.run(
        _ticket(str(uuid4()), location=near),
        _ticket(str(uuid4()), status="IN_PROGRESS", location=also_near),
        _ticket(str(uuid4()), status="CLOSED_VERIFIED", location=near),  # closed: not counted
        _ticket(str(uuid4()), status="REJECTED", location=near),  # closed: not counted
        _ticket(str(uuid4()), category_id=2, location=near),
        "REFRESH MATERIALIZED VIEW CONCURRENTLY mv_defect_heatmap",
        "SELECT category_id, round(ST_X(cell)::numeric, 3), round(ST_Y(cell)::numeric, 3), "
        "ST_SRID(cell), open_count FROM mv_defect_heatmap ORDER BY category_id",
        login="civic_svc",
    )
    assert [tuple(row) for row in rows] == [
        (1, Decimal("31.236"), Decimal("30.044"), 4326, 2),
        (2, Decimal("31.236"), Decimal("30.044"), 4326, 1),
    ]


def test_response_times_refresh_concurrently_with_reopened_ticket(seeded: Any) -> None:
    """RESOLVED -> disputed -> REOPENED -> reassigned -> RESOLVED gives one row per work order."""
    ticket, first, second = str(uuid4()), str(uuid4()), str(uuid4())
    t0 = "TIMESTAMPTZ '2026-12-01 08:00:00Z'"
    rows = seeded.run(
        _ticket(ticket, status="RESOLVED"),
        _history(ticket, None, "SUBMITTED", f"{t0} - interval '1 hour'"),
        _history(ticket, "SUBMITTED", "ASSIGNED", t0),
        _work_order(first, ticket, status="COMPLETED", assigned_at=t0),
        _history(ticket, "ASSIGNED", "EN_ROUTE", f"{t0} + interval '10 minutes'"),
        _history(ticket, "EN_ROUTE", "IN_PROGRESS", f"{t0} + interval '30 minutes'"),
        _history(ticket, "IN_PROGRESS", "RESOLVED", f"{t0} + interval '90 minutes'"),
        _history(ticket, "RESOLVED", "DISPUTED_ESCALATED", f"{t0} + interval '100 minutes'"),
        _history(ticket, "DISPUTED_ESCALATED", "REOPENED", f"{t0} + interval '110 minutes'"),
        _history(ticket, "REOPENED", "ASSIGNED", f"{t0} + interval '120 minutes'"),
        _work_order(second, ticket, assigned_at=f"{t0} + interval '120 minutes'"),
        _history(ticket, "IN_PROGRESS", "RESOLVED", f"{t0} + interval '165 minutes 30 seconds'"),
        "REFRESH MATERIALIZED VIEW CONCURRENTLY mv_response_times",
        (
            "SELECT work_order_id::text, ticket_id::text, category_id, crew_id, "
            "minutes_to_resolve FROM mv_response_times WHERE ticket_id = CAST(:t AS uuid) "
            "ORDER BY assigned_at",
            {"t": ticket},
        ),
        login="civic_svc",
    )
    assert [tuple(row) for row in rows] == [
        (first, ticket, 1, 1, Decimal("90.00")),
        (second, ticket, 1, 1, Decimal("45.50")),
    ]


def test_response_times_skip_unresolved_work_orders(seeded: Any) -> None:
    ticket = str(uuid4())
    rows = seeded.run(
        _ticket(ticket, status="IN_PROGRESS"),
        _work_order(str(uuid4()), ticket),
        _history(ticket, "ASSIGNED", "IN_PROGRESS", "now()"),
        "REFRESH MATERIALIZED VIEW CONCURRENTLY mv_response_times",
        (
            "SELECT count(*) FROM mv_response_times WHERE ticket_id = CAST(:t AS uuid)",
            {"t": ticket},
        ),
        login="civic_svc",
    )
    assert rows == [(0,)]
