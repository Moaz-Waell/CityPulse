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
from datetime import datetime
from pathlib import Path
from typing import Any, NoReturn
from uuid import UUID, uuid4

import docker  # type: ignore[import-untyped]
import jwt
import pytest
from alembic import command
from alembic.config import Config
from cryptography.hazmat.primitives.asymmetric import rsa
from docker.errors import DockerException  # type: ignore[import-untyped]
from redis.asyncio import Redis
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from testcontainers.core.container import DockerContainer

from citypulse_common.auth import AUDIENCE, ISSUER, rsa_public_jwk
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


# ---------------------------------------------------------------- civic API world (P3-01 Part B)
ORIGIN = (30.0444, 31.2357)  # lat, lng (Tahrir, Cairo)
UNREACHABLE_REDIS = 1  # a TCP port nothing listens on: "Redis is down"


@dataclass
class ApiWorld:
    """The civic app on real PostGIS + Redis, signed tokens and row builders for one test."""

    client: Any  # httpx.AsyncClient
    redis: Redis
    admin: Any  # AsyncEngine, admin login (fixture rows)
    key: Any  # RSA private key of the token signer
    app: Any

    def token(
        self, role: str = "CITIZEN", *, sub: UUID | None = None, kyc: str = "VERIFIED"
    ) -> str:
        now = int(time.time())
        claims = {
            "sub": str(sub or uuid4()),
            "role": role,
            "kyc_status": kyc,
            "phone": "+201000000009",
            "iss": ISSUER,
            "aud": AUDIENCE,
            "iat": now,
            "exp": now + 900,
        }
        kid = rsa_public_jwk(self.key.public_key())["kid"]
        return jwt.encode(claims, self.key, algorithm="RS256", headers={"kid": kid})

    def auth(
        self, role: str = "CITIZEN", *, sub: UUID | None = None, kyc: str = "VERIFIED"
    ) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token(role, sub=sub, kyc=kyc)}"}

    async def sql(self, statement: str, params: dict[str, Any] | None = None) -> list[Any]:
        async with self.admin.begin() as conn:
            result = await conn.execute(text(statement), params or {})
            return list(result.all()) if result.returns_rows else []

    async def ticket(
        self,
        reporter: UUID,
        *,
        category_id: int = 1,
        status: str = "SUBMITTED",
        distance_m: float = 0.0,
        azimuth: float = 0.0,
        at: tuple[float, float] = ORIGIN,
        zone_id: int | None = None,
        created_at: datetime | None = None,
        landmark: str | None = None,
        upvotes: int = 0,
    ) -> UUID:
        """A ticket ``distance_m`` from ``at`` (ST_Project) + its REPORTER row + history."""
        rows = await self.sql(
            """
            INSERT INTO civic.tickets (intake_receipt_id, reporter_id, category_id, zone_id,
                status, location, landmark_text, upvote_count, created_at, updated_at)
            VALUES (gen_random_uuid(), :reporter, :category_id, :zone_id,
                    CAST(:status AS civic.ticket_status),
                    ST_Project(ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography,
                               CAST(:distance_m AS float8), radians(CAST(:azimuth AS float8))),
                    :landmark, :upvotes, COALESCE(:created_at, now()), COALESCE(:created_at, now()))
            RETURNING id
            """,
            {
                "reporter": reporter,
                "category_id": category_id,
                "zone_id": zone_id,
                "status": status,
                "lat": at[0],
                "lng": at[1],
                "distance_m": distance_m,
                "azimuth": azimuth,
                "landmark": landmark,
                "upvotes": upvotes,
                "created_at": created_at,
            },
        )
        ticket_id: UUID = rows[0].id
        await self.subscribe(ticket_id, reporter, "REPORTER")
        await self.sql(
            "INSERT INTO civic.ticket_status_history (ticket_id, from_status, to_status, actor_id,"
            " actor_role, changed_at) VALUES (:t, NULL, 'SUBMITTED', :a, 'CITIZEN',"
            " COALESCE(:at, now()))",
            {"t": ticket_id, "a": reporter, "at": created_at},
        )
        return ticket_id

    async def subscribe(self, ticket_id: UUID, user: UUID, source: str = "UPVOTE") -> None:
        await self.sql(
            "INSERT INTO civic.ticket_subscribers (ticket_id, user_id, source)"
            " VALUES (:t, :u, CAST(:s AS civic.subscriber_source))",
            {"t": ticket_id, "u": user, "s": source},
        )

    async def history(self, ticket_id: UUID, frm: str, to: str, role: str, at: datetime) -> None:
        await self.sql(
            "INSERT INTO civic.ticket_status_history (ticket_id, from_status, to_status, actor_id,"
            " actor_role, reason, changed_at) VALUES (:t, CAST(:f AS civic.ticket_status),"
            " CAST(:to AS civic.ticket_status), NULL, :r, 'test', :at)",
            {"t": ticket_id, "f": frm, "to": to, "r": role, "at": at},
        )

    async def photo(
        self,
        ticket_id: UUID,
        uploader: UUID,
        *,
        media_type: str = "INITIAL",
        created_at: datetime | None = None,
    ) -> str:
        key = f"uploads/{uploader}/{uuid4()}.jpg"
        await self.sql(
            "INSERT INTO civic.ticket_media (ticket_id, media_type, storage_key, uploaded_by,"
            " created_at) VALUES (:t, CAST(:m AS civic.media_type), :k, :u, COALESCE(:c, now()))",
            {"t": ticket_id, "m": media_type, "k": key, "u": uploader, "c": created_at},
        )
        return key

    async def crew_member(self, user: UUID, crew_id: int = 1) -> None:
        await self.sql(
            "INSERT INTO civic.crew_members (crew_id, user_id, display_name) VALUES (:c, :u, 'T')",
            {"c": crew_id, "u": user},
        )

    async def work_order(self, ticket_id: UUID, crew_id: int = 1, status: str = "ACTIVE") -> None:
        await self.sql(
            "INSERT INTO civic.work_orders (ticket_id, crew_id, assigned_by, status)"
            " VALUES (:t, :c, gen_random_uuid(), CAST(:s AS civic.work_order_status))",
            {"t": ticket_id, "c": crew_id, "s": status},
        )

    async def stream(self) -> list[tuple[str, dict[str, str]]]:
        entries: Any = await self.redis.xrange("civic.intake", "-", "+")
        return list(entries)


@pytest.fixture(scope="module")
def api_db(server: Postgres) -> Postgres:
    """Migrated + seeded once per test module (the API tests only add and truncate tickets)."""
    from civic.seed import load_manifest, run

    server.alembic(command.upgrade, "head")
    asyncio.run(run(load_manifest(MANIFEST), server.url(ADMIN)))
    return server


@pytest.fixture(scope="session")
def signing_key() -> Any:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def civic_settings(tmp_path: Path) -> Any:
    """Settings for local presigning: dummy storage credentials, no network call is ever made."""
    from civic.config import Settings

    (tmp_path / "minio_root_user").write_text("test-access-key")
    (tmp_path / "minio_root_password").write_text("test-secret-key-0123456789")
    return Settings(secrets_dir=tmp_path, storage_public_endpoint="http://localhost:9000")


async def _world(
    seeded: Postgres, redis: Redis, signing_key: Any, settings: Any
) -> AsyncIterator[ApiWorld]:
    import httpx

    from citypulse_common.auth import StaticKeySource
    from civic.main import build_services, create_app, install_services

    admin = create_async_engine(seeded.url(ADMIN), poolclass=NullPool)
    engine = create_async_engine(seeded.url("civic_svc"), poolclass=NullPool, hide_parameters=True)
    async with admin.begin() as conn:
        await conn.execute(text("TRUNCATE civic.tickets CASCADE"))
    services = await build_services(settings, engine=engine, redis=redis)
    services.keys = StaticKeySource([signing_key.public_key()])
    app = create_app(settings, services=services)
    install_services(app, services)  # ASGITransport does not run the lifespan
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://civic") as client:
        world = ApiWorld(client=client, redis=redis, admin=admin, key=signing_key, app=app)
        try:
            yield world
        finally:
            async with admin.begin() as conn:
                await conn.execute(text("TRUNCATE civic.tickets CASCADE"))
                await conn.execute(text("DELETE FROM civic.crew_members WHERE display_name = 'T'"))
            await engine.dispose()
            await admin.dispose()


@pytest.fixture
async def world(
    api_db: Postgres, redis: Redis, signing_key: Any, civic_settings: Any
) -> AsyncIterator[ApiWorld]:
    async for w in _world(api_db, redis, signing_key, civic_settings):
        yield w


@pytest.fixture
async def down_world(
    api_db: Postgres, redis_server: RedisServer, signing_key: Any, civic_settings: Any
) -> AsyncIterator[ApiWorld]:
    """The same app with Redis unreachable (PostgreSQL still up)."""
    broken = Redis(
        host="127.0.0.1",
        port=UNREACHABLE_REDIS,
        decode_responses=True,
        socket_connect_timeout=0.5,
        socket_timeout=0.5,
        retry=Retry(NoBackoff(), 0),
    )
    async for w in _world(api_db, broken, signing_key, civic_settings):
        yield w
    await broken.aclose()
