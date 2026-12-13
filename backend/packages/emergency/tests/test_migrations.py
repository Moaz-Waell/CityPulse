"""Migrations of schema ``emergency``: round trip, constraints, grants, models in sync (P1-01 R6).

Sync tests on purpose: ``migrations/env.py`` calls ``asyncio.run``.
"""

from __future__ import annotations

import asyncio
import os
import secrets
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NoReturn
from uuid import uuid4

import docker  # type: ignore[import-untyped]
import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from alembic.util import CommandError
from docker.errors import DockerException  # type: ignore[import-untyped]
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, ProgrammingError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool
from testcontainers.core.container import DockerContainer

from citypulse_common.settings import BaseServiceSettings
from emergency.adapters.models import Emergency

DB = "citypulse_db"
SCHEMA = "emergency"
TABLES = {
    "emergencies",
    "emergency_status_history",
    "emergency_tracks",
    "emergency_calls",
    "audit_log",
}
ENUMS = {
    "emergency_branch": ["POLICE", "AMBULANCE", "FIRE", "UNCLASSIFIED"],
    "emergency_priority": ["P1", "P2", "P3"],
    "emergency_status": [
        "RECEIVED",
        "ACKNOWLEDGED",
        "DISPATCHED",
        "ON_SCENE",
        "CLOSED",
        "CANCELLED",
        "FALSE_ALARM",
    ],
    "call_status": ["QUEUED", "RINGING", "IN_PROGRESS", "COMPLETED", "FAILED", "NO_ANSWER"],
    "kyc_status": ["UNVERIFIED", "PENDING", "VERIFIED", "REJECTED"],
}

REPO = Path(__file__).resolve().parents[4]
PACKAGE = Path(__file__).resolve().parents[1]
IMAGE = "postgis/postgis:18-3.6"
ADMIN = "postgres"
LOGINS = ("identity_svc", "civic_svc", "emergency_svc", "emergency_archive")

Statement = str | tuple[str, dict[str, Any]]


def _no_docker(reason: str) -> NoReturn:
    """Skip on a laptop without Docker; in CI a silent skip would hide the grant tests, so fail."""
    if os.environ.get("CI", "").lower() in {"1", "true"}:
        pytest.fail(f"Docker is required in CI: {reason}")
    pytest.skip(f"Docker is not available: {reason}")


@dataclass(frozen=True)
class Postgres:
    host: str
    port: int
    secrets_dir: Path

    def env(self, login: str, database: str) -> dict[str, str]:
        """The same variables compose gives to a service or a migration job."""
        secret = "postgres_admin_password" if login == ADMIN else f"{login}_password"
        return {
            "DB_HOST": self.host,
            "DB_PORT": str(self.port),
            "DB_NAME": database,
            "DB_USER": login,
            "DB_PASSWORD_SECRET": secret,
            "SECRETS_DIR": str(self.secrets_dir),
        }

    def url(self, login: str, database: str) -> str:
        with pytest.MonkeyPatch.context() as mp:
            for key, value in self.env(login, database).items():
                mp.setenv(key, value)
            return BaseServiceSettings().database_url()

    def run(
        self, *statements: Statement, login: str = ADMIN, database: str = DB, commit: bool = False
    ) -> list[Any]:
        """Run all statements in one transaction (rolled back by default); return the last rows."""

        async def go() -> list[Any]:
            engine = create_async_engine(self.url(login, database), poolclass=NullPool)
            try:
                async with engine.connect() as conn:
                    rows: list[Any] = []
                    for statement in statements:
                        sql, params = statement if isinstance(statement, tuple) else (statement, {})
                        result = await conn.execute(text(sql), params)
                        rows = list(result.all()) if result.returns_rows else []
                    if commit:
                        await conn.commit()
                    return rows
            finally:
                await engine.dispose()

        return asyncio.run(go())

    def alembic(self, command_fn: Callable[..., Any], *args: str, database: str = DB) -> None:
        with pytest.MonkeyPatch.context() as mp:
            for key, value in self.env(ADMIN, database).items():
                mp.setenv(key, value)
            command_fn(Config(PACKAGE / "alembic.ini"), *args)


def _wait_ready(container: DockerContainer, server: Postgres) -> None:
    # The init scripts run on a socket-only temporary server, so a TCP connection that sees the
    # last object they create (pgcrypto in identity_db) means bootstrap is complete.
    deadline = time.monotonic() + 120
    while True:
        try:
            if server.run(
                "SELECT 1 FROM pg_extension WHERE extname = 'pgcrypto'", database="identity_db"
            ):
                return
        except OSError, SQLAlchemyError:
            pass
        if time.monotonic() > deadline:
            out, err = container.get_logs()
            pytest.fail("PostgreSQL did not start:\n" + (out + err).decode()[-3000:])
        time.sleep(1)


@pytest.fixture(scope="module")
def server(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Postgres]:
    """PostgreSQL bootstrapped by the real infra/postgres/init scripts (roles, schemas, grants)."""
    try:
        docker.from_env().ping()
    except DockerException as exc:
        _no_docker(type(exc).__name__)

    secrets_dir = tmp_path_factory.mktemp("secrets")
    secrets_dir.chmod(0o755)  # the container's postgres user must be able to read the files
    for name in ("postgres_admin", *LOGINS):
        # '%' and '@' prove that the URL is quoted and never goes through configparser.
        (secrets_dir / f"{name}_password").write_text(f"%@{secrets.token_urlsafe(16)}")
        (secrets_dir / f"{name}_password").chmod(0o644)

    container = (
        DockerContainer(IMAGE)
        .with_env("POSTGRES_USER", ADMIN)
        .with_env("POSTGRES_PASSWORD_FILE", "/run/secrets/postgres_admin_password")
        .with_volume_mapping(str(secrets_dir), "/run/secrets", "ro")
        .with_volume_mapping(
            str(REPO / "infra" / "postgres" / "init"), "/docker-entrypoint-initdb.d", "ro"
        )
        .with_exposed_ports(5432)
    )
    with container:
        started = Postgres(
            host=container.get_container_host_ip(),
            port=int(container.get_exposed_port(5432)),
            secrets_dir=secrets_dir,
        )
        _wait_ready(container, started)
        yield started


@pytest.fixture
def db(server: Postgres) -> Postgres:
    """The server with this package migrated to head."""
    server.alembic(command.upgrade, "head")
    return server


def _enums(db: Postgres) -> dict[str, list[str]]:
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


def _tables(db: Postgres) -> set[str]:
    rows = db.run(("SELECT tablename FROM pg_tables WHERE schemaname = :s", {"s": SCHEMA}))
    return {name for (name,) in rows}


@pytest.mark.parametrize(
    ("ci", "outcome"), [("true", pytest.fail.Exception), ("", pytest.skip.Exception)]
)
def test_missing_docker_fails_in_ci_and_skips_locally(
    monkeypatch: pytest.MonkeyPatch, ci: str, outcome: type[BaseException]
) -> None:
    monkeypatch.setenv("CI", ci)
    with pytest.raises(outcome):
        _no_docker("test")


def test_upgrade_downgrade_upgrade(server: Postgres) -> None:
    server.alembic(command.upgrade, "head")
    assert _tables(server) == TABLES | {"alembic_version"}
    server.alembic(command.downgrade, "base")
    assert _tables(server) == {"alembic_version"}
    assert _enums(server) == {}
    server.alembic(command.upgrade, "head")
    assert _tables(server) == TABLES | {"alembic_version"}


def test_enum_values(db: Postgres) -> None:
    assert _enums(db) == ENUMS


def test_models_match_migrations(db: Postgres) -> None:
    db.alembic(command.check)


@pytest.mark.parametrize(
    ("change", "revert"),
    [
        (
            "ALTER TABLE emergency.emergencies ADD COLUMN drift TEXT",
            "ALTER TABLE emergency.emergencies DROP COLUMN drift",
        ),
        (
            "ALTER TABLE emergency.emergency_tracks ALTER COLUMN trail "
            "TYPE geography(MultiLineString,4326) USING NULL",
            "ALTER TABLE emergency.emergency_tracks ALTER COLUMN trail "
            "TYPE geography(LineString,4326) USING NULL",
        ),
    ],
    ids=["extra-column", "geography-type"],
)
def test_check_detects_drift(db: Postgres, change: str, revert: str) -> None:
    db.run(change, commit=True)
    try:
        with pytest.raises(CommandError):
            db.alembic(command.check)
    finally:
        db.run(revert, commit=True)


def test_version_table_is_in_schema_emergency(db: Postgres) -> None:
    # citypulse_db is shared with civic: a common public.alembic_version would mix two histories.
    rows = db.run("SELECT schemaname FROM pg_tables WHERE tablename = 'alembic_version'")
    assert [schema for (schema,) in rows] == ["emergency"]
    heads = ScriptDirectory.from_config(Config(PACKAGE / "alembic.ini")).get_heads()
    assert db.run("SELECT version_num FROM emergency.alembic_version") == [(h,) for h in heads]


def test_upgrade_without_postgis_fails_clearly(server: Postgres) -> None:
    # template0: the image may install PostGIS in other templates.
    async def admin(sql: str) -> None:
        engine = create_async_engine(
            server.url(ADMIN, "postgres"), poolclass=NullPool, isolation_level="AUTOCOMMIT"
        )
        async with engine.connect() as conn:
            await conn.execute(text(sql))
        await engine.dispose()

    asyncio.run(admin("CREATE DATABASE no_postgis TEMPLATE template0"))
    try:
        server.run("CREATE SCHEMA emergency", database="no_postgis", commit=True)
        with pytest.raises(CommandError, match="PostGIS is not installed"):
            server.alembic(command.upgrade, "head", database="no_postgis")
        assert server.run(
            "SELECT count(*) FROM pg_extension WHERE extname = 'postgis'", database="no_postgis"
        ) == [(0,)]
    finally:
        asyncio.run(admin("DROP DATABASE no_postgis"))


def _emergency(emergency_id: str) -> Statement:
    return (
        "INSERT INTO emergency.emergencies (id, reporter_id, reporter_kyc_status, branch, "
        "priority, status, initial_location, last_event_seq, created_at) VALUES "
        "(CAST(:id AS uuid), gen_random_uuid(), 'UNVERIFIED', 'POLICE', 'P1', 'RECEIVED', "
        "'SRID=4326;POINT(31.2357 30.0444)', 1, now())",
        {"id": emergency_id},
    )


def test_source_event_id_is_unique(db: Postgres) -> None:
    emergency_id = str(uuid4())
    history: Statement = (
        "INSERT INTO emergency.emergency_status_history (emergency_id, source_event_id, "
        "to_status, changed_at) VALUES (CAST(:id AS uuid), '1-0', 'RECEIVED', now())",
        {"id": emergency_id},
    )
    with pytest.raises(IntegrityError, match="uq_emergency_status_history_source_event_id"):
        db.run(_emergency(emergency_id), history, history)


def test_ids_have_no_default(db: Postgres) -> None:
    rows = db.run(
        "SELECT table_name, column_default FROM information_schema.columns "
        "WHERE table_schema = 'emergency' AND column_name = 'id' "
        "AND table_name IN ('emergencies', 'emergency_calls') ORDER BY 1"
    )
    assert rows == [("emergencies", None), ("emergency_calls", None)]


def test_gist_indexes_exist(db: Postgres) -> None:
    rows = db.run(
        "SELECT indexname FROM pg_indexes WHERE schemaname = 'emergency' "
        "AND indexdef LIKE '%USING gist%' ORDER BY 1"
    )
    assert [name for (name,) in rows] == [
        "ix_emergencies_initial_location",
        "ix_emergency_tracks_trail",
    ]


def test_orm_reads_and_writes_geography(db: Postgres) -> None:
    """P4-03 binds EWKT text through the model; asyncpg needs no extra codec."""
    emergency_id = uuid4()

    async def go() -> tuple[float, float]:
        engine = create_async_engine(db.url("emergency_archive", DB), poolclass=NullPool)
        try:
            async with AsyncSession(engine) as session:
                session.add(
                    Emergency(
                        id=emergency_id,
                        reporter_id=uuid4(),
                        reporter_kyc_status="PENDING",
                        branch="FIRE",
                        priority="P2",
                        status="RECEIVED",
                        initial_location="SRID=4326;POINT(31.2357 30.0444)",
                        last_event_seq=1,
                        created_at=datetime.now(UTC),
                    )
                )
                await session.flush()
                row = await session.execute(
                    text(
                        "SELECT ST_X(initial_location::geometry), ST_Y(initial_location::geometry) "
                        "FROM emergency.emergencies WHERE id = :id"
                    ),
                    {"id": emergency_id},
                )
                lng, lat = row.one()
                return lng, lat
        finally:
            await engine.dispose()

    assert asyncio.run(go()) == (31.2357, 30.0444)


def test_emergency_svc_can_only_read(db: Postgres) -> None:
    """D4-6 / D8-5: the database itself stops the Emergency service from writing."""
    assert db.run("SELECT count(*) FROM emergency.emergencies", login="emergency_svc") == [(0,)]
    for statement in (
        _emergency(str(uuid4())),
        "UPDATE emergency.emergencies SET last_event_seq = 2",
        "DELETE FROM emergency.emergencies",
    ):
        with pytest.raises(ProgrammingError, match="permission denied for table emergencies"):
            db.run(statement, login="emergency_svc")


def test_emergency_archive_can_write(db: Postgres) -> None:
    emergency_id = str(uuid4())
    audit = (
        "INSERT INTO emergency.audit_log (action, target_type) VALUES ('ACK', 'emergency') "
        "RETURNING id"
    )
    assert db.run(_emergency(emergency_id), audit, login="emergency_archive")
