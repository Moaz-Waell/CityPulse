"""Cross-boundary harness: the shared PostgreSQL server (``pg_harness``) plus a real Redis.

* ``settings``: worker settings that point at both, with the same secret file names as compose.
* ``migrations`` (session): every package that has migrations, upgraded to head.
* ``engines`` / ``redis`` (per test): one engine per login (``admin`` on citypulse_db,
  ``identity_svc``, ``civic_svc``, ``emergency_svc``, ``emergency_archive``) and an empty Redis.

Every test below this folder gets the ``integration`` marker. Without Docker the tests skip, except
in CI, where they fail (``pg_harness.no_docker``).
"""

from __future__ import annotations

import secrets
import time
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
from alembic import command
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from testcontainers.core.container import DockerContainer

from citypulse_common.settings import BaseServiceSettings
from pg_harness import ADMIN, LOGINS, PACKAGES, Postgres, ini_path
from worker.runtime.pools import create_redis

_HERE = Path(__file__).parent


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if _HERE in Path(str(item.path)).parents:
            item.add_marker(pytest.mark.integration)


@pytest.fixture(scope="session")
def settings(postgres: Postgres) -> Iterator[BaseServiceSettings]:
    password = secrets.token_hex(16)
    (postgres.secrets_dir / "redis_password").write_text(password)
    container = (
        DockerContainer("redis:8.10")
        .with_command(["redis-server", "--requirepass", password])
        .with_exposed_ports(6379)
    )
    ping = ["redis-cli", "-a", password, "--no-auth-warning", "ping"]
    with container:
        deadline = time.monotonic() + 60
        while container.exec(ping).exit_code != 0:
            assert time.monotonic() < deadline, "Redis did not start"
            time.sleep(0.2)
        yield BaseServiceSettings(
            service_name="worker",
            secrets_dir=postgres.secrets_dir,
            db_host=postgres.host,
            db_port=postgres.port,
            redis_host=container.get_container_host_ip(),
            redis_port=int(container.get_exposed_port(6379)),
        )


@pytest.fixture(scope="session")
def migrations(postgres: Postgres) -> Postgres:
    """The server with every schema at head. Use it in tests that need the real tables."""
    for package in PACKAGES:
        if ini_path(package).exists():  # test_migrations_all fails for a package without one
            postgres.alembic(package, command.upgrade, "head")
    return postgres


@pytest.fixture
async def engines(postgres: Postgres) -> AsyncIterator[dict[str, AsyncEngine]]:
    made = {login: create_async_engine(postgres.url(login, db)) for login, db in LOGINS.items()}
    made["admin"] = create_async_engine(postgres.url(ADMIN, "citypulse_db"))
    yield made
    for engine in made.values():
        await engine.dispose()


@pytest.fixture
async def redis(settings: BaseServiceSettings) -> AsyncIterator[Redis]:
    client = create_redis(settings)
    await client.flushdb()
    yield client
    await client.aclose()
