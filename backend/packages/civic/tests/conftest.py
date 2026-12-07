"""PostGIS container bootstrapped by the real infra/postgres/init scripts, for the civic tests.

Copied from P1-01's ``emergency/tests/test_migrations.py`` on purpose (no shared harness until
P1-04): skips without Docker on a laptop, fails when ``CI=true``. Sync helpers on purpose:
``migrations/env.py`` calls ``asyncio.run``.
"""

from __future__ import annotations

import asyncio
import os
import secrets
import time
from collections.abc import AsyncIterator, Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NoReturn

import docker  # type: ignore[import-untyped]
import pytest
from alembic import command
from alembic.config import Config
from docker.errors import DockerException  # type: ignore[import-untyped]
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from testcontainers.core.container import DockerContainer

from citypulse_common.settings import BaseServiceSettings

DB = "citypulse_db"
REPO = Path(__file__).resolve().parents[4]
PACKAGE = Path(__file__).resolve().parents[1]
MANIFEST = REPO / "infra" / "seed" / "seed_manifest.json"
IMAGE = "postgis/postgis:18-3.6"
ADMIN = "postgres"
LOGINS = ("identity_svc", "civic_svc", "emergency_svc", "emergency_archive")

Statement = str | tuple[str, dict[str, Any]]


def no_docker(reason: str) -> NoReturn:
    """Skip on a laptop without Docker; in CI a silent skip would hide the DB tests, so fail."""
    if os.environ.get("CI", "").lower() in {"1", "true"}:
        pytest.fail(f"Docker is required in CI: {reason}")
    pytest.skip(f"Docker is not available: {reason}")


@dataclass(frozen=True)
class Postgres:
    host: str
    port: int
    secrets_dir: Path

    def env(self, login: str, database: str) -> dict[str, str]:
        """The same variables compose gives to a service or a migration/seed job."""
        secret = "postgres_admin_password" if login == ADMIN else f"{login}_password"
        return {
            "DB_HOST": self.host,
            "DB_PORT": str(self.port),
            "DB_NAME": database,
            "DB_USER": login,
            "DB_PASSWORD_SECRET": secret,
            "SECRETS_DIR": str(self.secrets_dir),
        }

    def url(self, login: str, database: str = DB) -> str:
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


@pytest.fixture(scope="session")
def server(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Postgres]:
    """One container for the whole civic test session (both test modules)."""
    try:
        docker.from_env().ping()
    except DockerException as exc:
        no_docker(type(exc).__name__)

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


@pytest.fixture
def seeded(db: Postgres) -> Postgres:
    """Migrated + the manifest's config rows (idempotent, as on every ``docker compose up``)."""
    from civic.seed import load_manifest, run

    asyncio.run(run(load_manifest(MANIFEST), db.url(ADMIN)))
    return db


@pytest.fixture
def manifest_path() -> Path:
    return MANIFEST


@pytest.fixture
def docker_missing() -> Callable[[str], NoReturn]:
    return no_docker


# ---------------------------------------------------------------- Redis (P3-01)
@dataclass(frozen=True)
class RedisServer:
    host: str
    port: int


@pytest.fixture(scope="session")
def redis_server() -> Iterator[RedisServer]:
    """One ``redis:8.10`` container for the whole civic test session (shared by every file)."""
    try:
        docker.from_env().ping()
    except DockerException as exc:
        no_docker(type(exc).__name__)
    container = DockerContainer("redis:8.10").with_exposed_ports(6379)
    with container:
        deadline = time.monotonic() + 60
        while container.exec(["redis-cli", "ping"]).exit_code != 0:
            if time.monotonic() > deadline:
                pytest.fail("Redis did not start")
            time.sleep(0.2)
        yield RedisServer(container.get_container_host_ip(), int(container.get_exposed_port(6379)))


@pytest.fixture
async def redis(redis_server: RedisServer) -> AsyncIterator[Redis]:
    """An empty database on the shared server, decoded like the services' clients."""
    client = Redis(host=redis_server.host, port=redis_server.port, decode_responses=True)
    await client.flushdb()
    yield client
    await client.aclose()
