"""Shared PostgreSQL test harness: the real server image, init scripts, logins and migrations.

Loaded for every test in the workspace by ``backend/conftest.py``; importable as ``pg_harness``.

Fixtures:

* ``postgres`` (session): one server for tests that only need the schema at head.
* ``fresh_postgres`` (module): a server of its own, for tests that downgrade, create drift or need
  to be the only package in ``citypulse_db``. For ``packages/*/tests/test_migrations.py``::

      @pytest.fixture(scope="module")
      def server(fresh_postgres: Postgres) -> PackageDb:
          return fresh_postgres.package("identity")

Every helper works from sync and async tests: ``migrations/env.py`` calls ``asyncio.run``, which
fails inside a running event loop, so Alembic (and :meth:`Postgres.run`) runs in a worker thread.
"""

from __future__ import annotations

import asyncio
import os
import secrets
import time
from collections.abc import Callable, Iterator, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NoReturn

import docker  # type: ignore[import-untyped]
import pytest
from alembic.config import Config
from docker.errors import DockerException  # type: ignore[import-untyped]
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from testcontainers.core.container import DockerContainer

from citypulse_common.settings import BaseServiceSettings

BACKEND = Path(__file__).resolve().parents[2]
INIT_DIR = BACKEND.parent / "infra" / "postgres" / "init"
IMAGE = "postgis/postgis:18-3.6"
ADMIN = "postgres"

#: runtime login -> its database
LOGINS: Mapping[str, str] = {
    "identity_svc": "identity_db",
    "civic_svc": "citypulse_db",
    "emergency_svc": "citypulse_db",
    "emergency_archive": "citypulse_db",
}
#: package with migrations -> the database they run against
PACKAGES: Mapping[str, str] = {
    "identity": "identity_db",
    "civic": "citypulse_db",
    "emergency": "citypulse_db",
}

Statement = str | tuple[str, dict[str, Any]]


def no_docker(reason: str) -> NoReturn:
    """Skip on a laptop without Docker; in CI a silent skip would hide the tests, so fail."""
    if os.environ.get("CI", "").lower() in {"1", "true"}:
        pytest.fail(f"Docker is required in CI: {reason}")
    pytest.skip(f"Docker is not available: {reason}")


def require_docker() -> None:
    try:
        client = docker.from_env()
        client.ping()
        client.close()
    except DockerException as exc:
        no_docker(type(exc).__name__)


def _in_thread[T](fn: Callable[[], T]) -> T:
    """Run ``fn`` in a thread without an event loop and wait for it."""
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(fn).result()


def ini_path(package: str) -> Path:
    return BACKEND / "packages" / package / "alembic.ini"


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
        values: dict[str, Any] = {k.lower(): v for k, v in self.env(login, database).items()}
        return BaseServiceSettings(**values).database_url()

    def run(
        self, *statements: Statement, login: str = ADMIN, database: str, commit: bool = False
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

        return _in_thread(lambda: asyncio.run(go()))

    def alembic(
        self, package: str, command_fn: Callable[..., Any], *args: str, database: str | None = None
    ) -> None:
        """Run ``alembic.command.<fn>`` as the admin login, like the ``migrate-*`` compose jobs."""

        def go() -> None:
            command_fn(Config(ini_path(package)), *args)

        with pytest.MonkeyPatch.context() as mp:
            for key, value in self.env(ADMIN, database or PACKAGES[package]).items():
                mp.setenv(key, value)
            _in_thread(go)

    def package(self, name: str) -> PackageDb:
        return PackageDb(self, name)


@dataclass(frozen=True)
class PackageDb:
    """A :class:`Postgres` seen from one package: its database and its migrations by default."""

    server: Postgres
    name: str

    def url(self, login: str, database: str | None = None) -> str:
        return self.server.url(login, database or PACKAGES[self.name])

    def run(
        self,
        *statements: Statement,
        login: str = ADMIN,
        database: str | None = None,
        commit: bool = False,
    ) -> list[Any]:
        return self.server.run(
            *statements, login=login, database=database or PACKAGES[self.name], commit=commit
        )

    def alembic(
        self, command_fn: Callable[..., Any], *args: str, database: str | None = None
    ) -> None:
        self.server.alembic(self.name, command_fn, *args, database=database)


def _wait_ready(container: DockerContainer, server: Postgres) -> None:
    # The init scripts run on a socket-only temporary server, so a TCP connection that sees the
    # last object they create (pgcrypto in identity_db) means bootstrap is complete.
    ready = "SELECT 1 FROM pg_extension WHERE extname = 'pgcrypto'"
    deadline = time.monotonic() + 120
    while True:
        try:
            if server.run(ready, database="identity_db"):
                return
        except OSError, SQLAlchemyError:
            pass
        if time.monotonic() > deadline:
            out, err = container.get_logs()
            pytest.fail("PostgreSQL did not start:\n" + (out + err).decode()[-3000:])
        time.sleep(0.5)


def start_postgres(secrets_dir: Path) -> Iterator[Postgres]:
    """Start a server bootstrapped by ``infra/postgres/init`` with generated passwords."""
    require_docker()
    container = (
        DockerContainer(IMAGE)
        .with_env("POSTGRES_USER", ADMIN)
        .with_env("POSTGRES_PASSWORD_FILE", "/run/secrets/postgres_admin_password")
        .with_exposed_ports(5432)
    )
    # Copied, not bind-mounted: the container's postgres user can then read them on any host.
    for login in ("postgres_admin", *LOGINS):
        # '%' and '@' prove that the URL is quoted and never goes through configparser.
        password = f"%@{secrets.token_urlsafe(16)}"
        (secrets_dir / f"{login}_password").write_text(password)
        container.with_copy_into_container(password.encode(), f"/run/secrets/{login}_password")
    for script in sorted(INIT_DIR.iterdir()):
        container.with_copy_into_container(
            script.read_bytes(), f"/docker-entrypoint-initdb.d/{script.name}", 0o755
        )
    with container:
        server = Postgres(
            host=container.get_container_host_ip(),
            port=int(container.get_exposed_port(5432)),
            secrets_dir=secrets_dir,
        )
        _wait_ready(container, server)
        yield server


@pytest.fixture(scope="session")
def postgres(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Postgres]:
    yield from start_postgres(tmp_path_factory.mktemp("secrets"))


@pytest.fixture(scope="module")
def fresh_postgres(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Postgres]:
    yield from start_postgres(tmp_path_factory.mktemp("secrets"))
