"""Cross-boundary harness: real PostgreSQL + Redis (testcontainers), real roles, real logins.

* ``stack`` (session): ``postgis/postgis:18-3.6`` initialised by ``infra/postgres/init/*`` with
  generated passwords, and a password-protected ``redis:8.10``.
* ``settings``: worker settings that point at the stack, with the same secret file names as compose.
* ``migrations`` (session): ``alembic upgrade head`` for identity, civic and emergency.
* ``engines`` / ``redis`` (per test): one engine per login (``admin``, ``identity_svc``,
  ``civic_svc``, ``emergency_svc``, ``emergency_archive``) and an empty Redis.

Every test below this folder gets the ``integration`` marker. Without Docker the tests skip, except
on CI (``CI`` is set), where a missing Docker fails the run instead of hiding the tests.
"""

from __future__ import annotations

import os
import secrets
import subprocess
import sys
import time
from collections.abc import AsyncIterator, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

import docker
import pytest
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from testcontainers.core.container import DockerContainer

from citypulse_common.settings import BaseServiceSettings
from worker.runtime.pools import create_redis

_HERE = Path(__file__).parent
BACKEND = _HERE.parents[1]
INIT_DIR = BACKEND.parent / "infra" / "postgres" / "init"

#: login -> (database, secret file), the same names as compose.yaml
LOGINS: Mapping[str, tuple[str, str]] = {
    "admin": ("citypulse_db", "postgres_admin_password"),
    "identity_svc": ("identity_db", "identity_svc_password"),
    "civic_svc": ("citypulse_db", "civic_svc_password"),
    "emergency_svc": ("citypulse_db", "emergency_svc_password"),
    "emergency_archive": ("citypulse_db", "emergency_archive_password"),
}
#: package -> database its migrations run against
MIGRATIONS: Mapping[str, str] = {
    "identity": "identity_db",
    "civic": "citypulse_db",
    "emergency": "citypulse_db",
}


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if _HERE in Path(str(item.path)).parents:
            item.add_marker(pytest.mark.integration)


@dataclass(frozen=True)
class Stack:
    settings: BaseServiceSettings

    def url(self, login: str, database: str | None = None) -> str:
        default_database, secret = LOGINS[login]
        return self.settings.model_copy(
            update={
                "db_user": "postgres" if login == "admin" else login,
                "db_name": database or default_database,
                "db_password_secret": secret,
            }
        ).database_url()

    def alembic(self, package: str, *args: str) -> str:
        """Run alembic exactly like the ``migrate-<package>`` compose job (admin login)."""
        ini = BACKEND / "packages" / package / "alembic.ini"
        env = {
            **os.environ,
            "SERVICE_NAME": f"migrate-{package}",
            "SECRETS_DIR": str(self.settings.secrets_dir),
            "DB_HOST": self.settings.db_host,
            "DB_PORT": str(self.settings.db_port),
            "DB_NAME": MIGRATIONS[package],
            "DB_USER": "postgres",
            "DB_PASSWORD_SECRET": "postgres_admin_password",
        }
        done = subprocess.run(
            [sys.executable, "-m", "alembic", "-c", str(ini), *args],
            cwd=ini.parent,
            env=env,
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        assert done.returncode == 0, f"alembic {args} for {package} failed:\n{done.stderr}"
        return done.stdout


def _require_docker() -> None:
    try:
        client = docker.from_env()
        client.ping()
        client.close()
    except Exception as exc:
        if os.environ.get("CI"):
            pytest.fail(f"Docker is required on CI: {type(exc).__name__}")
        pytest.skip("Docker is not available")


def _wait_for(container: DockerContainer, command: list[str], timeout_s: float = 90) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if container.exec(command).exit_code == 0:
            return
        time.sleep(0.5)
    stdout, stderr = container.get_logs()
    raise AssertionError(f"container not ready:\n{stdout.decode()}\n{stderr.decode()}")


@pytest.fixture(scope="session")
def stack(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Stack]:
    _require_docker()
    secrets_dir = tmp_path_factory.mktemp("secrets")
    names = [secret for _database, secret in LOGINS.values()]
    for name in (*names, "redis_password"):
        (secrets_dir / name).write_text(secrets.token_hex(16))

    postgres = (
        DockerContainer("postgis/postgis:18-3.6")
        .with_env("POSTGRES_USER", "postgres")
        .with_env("POSTGRES_PASSWORD_FILE", "/run/secrets/postgres_admin_password")
        .with_exposed_ports(5432)
    )
    for name in names:
        postgres.with_copy_into_container((secrets_dir / name).read_bytes(), f"/run/secrets/{name}")
    for script in sorted(INIT_DIR.iterdir()):
        postgres.with_copy_into_container(
            script.read_bytes(), f"/docker-entrypoint-initdb.d/{script.name}", 0o755
        )
    redis_password = (secrets_dir / "redis_password").read_text()
    redis = (
        DockerContainer("redis:8.10")
        .with_command(["redis-server", "--requirepass", redis_password])
        .with_exposed_ports(6379)
    )
    with postgres, redis:
        # TCP on purpose: the temporary server of the init phase listens on the socket only.
        _wait_for(
            postgres, ["pg_isready", "-h", "127.0.0.1", "-U", "postgres", "-d", "citypulse_db"]
        )
        _wait_for(redis, ["redis-cli", "-a", redis_password, "--no-auth-warning", "ping"])
        yield Stack(
            BaseServiceSettings(
                service_name="worker",
                secrets_dir=secrets_dir,
                db_host=postgres.get_container_host_ip(),
                db_port=int(postgres.get_exposed_port(5432)),
                redis_host=redis.get_container_host_ip(),
                redis_port=int(redis.get_exposed_port(6379)),
            )
        )


@pytest.fixture
def settings(stack: Stack) -> BaseServiceSettings:
    return stack.settings


@pytest.fixture(scope="session")
def migrations(stack: Stack) -> Stack:
    """The stack with every schema at head. Use it in tests that need the real tables."""
    for package in MIGRATIONS:
        stack.alembic(package, "upgrade", "head")
    return stack


@pytest.fixture
async def engines(stack: Stack) -> AsyncIterator[dict[str, AsyncEngine]]:
    made = {login: create_async_engine(stack.url(login)) for login in LOGINS}
    yield made
    for engine in made.values():
        await engine.dispose()


@pytest.fixture
async def redis(settings: BaseServiceSettings) -> AsyncIterator[Redis]:
    client = create_redis(settings)
    await client.flushdb()
    yield client
    await client.aclose()
