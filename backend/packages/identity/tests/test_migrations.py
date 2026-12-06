"""Migrations of ``identity_db``: round trip, constraints, enums, models in sync (task P1-01 R6).

Sync tests on purpose: ``migrations/env.py`` calls ``asyncio.run``.
"""

from __future__ import annotations

import asyncio
import os
import secrets
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NoReturn
from uuid import uuid4

import docker  # type: ignore[import-untyped]
import pytest
from alembic import command
from alembic.config import Config
from alembic.util import CommandError
from docker.errors import DockerException  # type: ignore[import-untyped]
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, ProgrammingError, SQLAlchemyError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from testcontainers.core.container import DockerContainer

from citypulse_common.settings import BaseServiceSettings

DB = "identity_db"
SCHEMA = "public"
TABLES = {
    "users",
    "kyc_records",
    "device_tokens",
    "refresh_tokens",
    "otp_attempts",
    "audit_log",
}
ENUMS = {
    "user_role": ["CITIZEN", "DISPATCHER", "WORKER", "MANAGER"],
    "kyc_status": ["UNVERIFIED", "PENDING", "VERIFIED", "REJECTED"],
    "kyc_record_status": ["PENDING", "VERIFIED", "REJECTED"],
    "device_platform": ["ANDROID", "IOS"],
    "otp_purpose": ["SIGNUP", "LOGIN", "RESET"],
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


def test_check_detects_drift(db: Postgres) -> None:
    db.run("ALTER TABLE users ADD COLUMN drift TEXT", commit=True)
    try:
        with pytest.raises(CommandError):
            db.alembic(command.check)
    finally:
        db.run("ALTER TABLE users DROP COLUMN drift", commit=True)


def _user(user_id: str, phone: str) -> Statement:
    return (
        "INSERT INTO users (id, phone_number, full_name, password_hash, role, kyc_status, "
        "is_active) VALUES (CAST(:id AS uuid), :phone, 'Test User', 'x', 'CITIZEN', 'PENDING', "
        "true)",
        {"id": user_id, "phone": phone},
    )


def _kyc(user_id: str, status: str, hmac: bytes) -> Statement:
    return (
        "INSERT INTO kyc_records (user_id, status, national_id_hmac, id_front_key, id_back_key, "
        "selfie_key, submitted_at) VALUES (CAST(:user_id AS uuid), "
        "CAST(:status AS kyc_record_status), :hmac, 'f', 'b', 's', now())",
        {"user_id": user_id, "status": status, "hmac": hmac},
    )


def test_one_national_id_verifies_one_account(db: Postgres) -> None:
    a, b = str(uuid4()), str(uuid4())
    users = [_user(a, "+201000000001"), _user(b, "+201000000002")]
    with pytest.raises(IntegrityError, match="uq_kyc_records_national_id_hmac_verified"):
        db.run(*users, _kyc(a, "VERIFIED", b"same"), _kyc(b, "VERIFIED", b"same"))


def test_one_verified_record_per_user(db: Postgres) -> None:
    a = str(uuid4())
    with pytest.raises(IntegrityError, match="uq_kyc_records_user_id_verified"):
        db.run(_user(a, "+201000000001"), _kyc(a, "VERIFIED", b"one"), _kyc(a, "VERIFIED", b"two"))


def test_pending_records_may_repeat_user_and_hmac(db: Postgres) -> None:
    a = str(uuid4())
    rows = db.run(
        _user(a, "+201000000001"),
        _kyc(a, "PENDING", b"same"),
        _kyc(a, "PENDING", b"same"),
        _kyc(a, "VERIFIED", b"same"),
        "SELECT count(*) FROM kyc_records",
    )
    assert rows[0][0] == 3


def test_phone_number_is_unique(db: Postgres) -> None:
    with pytest.raises(IntegrityError, match="uq_users_phone_number"):
        db.run(_user(str(uuid4()), "+201000000001"), _user(str(uuid4()), "+201000000001"))


def test_refresh_token_hash_is_unique(db: Postgres) -> None:
    a = str(uuid4())
    token: Statement = (
        "INSERT INTO refresh_tokens (user_id, token_hash, expires_at) "
        "VALUES (CAST(:user_id AS uuid), 'hash', now())",
        {"user_id": a},
    )
    with pytest.raises(IntegrityError, match="uq_refresh_tokens_token_hash"):
        db.run(_user(a, "+201000000001"), token, token)


def test_identity_svc_has_dml_but_no_ddl(db: Postgres) -> None:
    audit = "INSERT INTO audit_log (action, target_type) VALUES ('LOGIN', 'user') RETURNING id"
    assert db.run(_user(str(uuid4()), "+201000000001"), audit, login="identity_svc")
    with pytest.raises(ProgrammingError, match="permission denied"):
        db.run("CREATE TABLE nope (id int)", login="identity_svc")
