"""Helpers of the P4-03 emergency integration tests (``tests/integration/test_emergency_*.py``).

* :func:`emergency_api` — the real Emergency app (lifespan, background tasks, call tick) on the
  integration Redis, called in-process with ``httpx`` and RS256 tokens from a throw-away key.
* :func:`archive_worker` — the ``emergency.archive`` consumer in a :class:`WorkerRuntime` on the
  ``emergency_archive`` pool (test timings).
* :func:`eventually`, :func:`rows` — polling and a small SQL reader.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey
from fastapi import FastAPI
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from citypulse_common.auth import AUDIENCE, ISSUER, StaticKeySource, rsa_public_jwk
from citypulse_common.settings import BaseServiceSettings
from emergency.config import Settings
from emergency.main import create_app
from worker.emergency.archive import build_archive_consumer
from worker.runtime import Registry, RuntimeConfig, WorkerRuntime

FAST = RuntimeConfig(
    block_ms=100,
    reclaim_interval_s=0.1,
    min_idle_ms=400,
    heartbeat_interval_s=0.1,
    drain_timeout_s=5,
    error_backoff_s=0.1,
)
SOS_BODY: dict[str, Any] = {
    "branch": "UNCLASSIFIED",
    "sub_type": None,
    "location": {"lat": 30.0444, "lng": 31.2357, "accuracy_m": 8},
    "client_time": "2026-12-08T10:00:00Z",
}


@dataclass(frozen=True)
class User:
    sub: str
    role: str
    phone: str


@dataclass
class EmergencyApi:
    app: FastAPI
    client: httpx.AsyncClient
    key: RSAPrivateKey
    users: dict[str, User] = field(default_factory=dict)

    def user(self, name: str, role: str, phone: str) -> User:
        self.users[name] = User(str(uuid4()), role, phone)
        return self.users[name]

    def headers(self, name: str, **extra: str) -> dict[str, str]:
        user = self.users[name]
        now = int(time.time())
        claims = {
            "sub": user.sub,
            "role": user.role,
            "kyc_status": "VERIFIED",
            "phone": user.phone,
            "iss": ISSUER,
            "aud": AUDIENCE,
            "iat": now,
            "exp": now + 600,
        }
        kid = rsa_public_jwk(self.key.public_key())["kid"]
        token = jwt.encode(claims, self.key, algorithm="RS256", headers={"kid": kid})
        return {"Authorization": f"Bearer {token}", **extra}

    async def sos(self, name: str, body: dict[str, Any] | None = None) -> str:
        response = await self.client.post(
            "/api/emergency/sos",
            json=body or SOS_BODY,
            headers=self.headers(name, **{"Idempotency-Key": str(uuid4())}),
        )
        assert response.status_code == 201, response.text
        alert_id: str = response.json()["emergency_id"]
        return alert_id

    async def act(self, name: str, alert_id: str, action: str, body: Any = None) -> Any:
        response = await self.client.post(
            f"/api/emergency/{alert_id}/{action}", json=body or {}, headers=self.headers(name)
        )
        return response


@asynccontextmanager
async def emergency_api(
    settings: BaseServiceSettings, *, voice_provider: str = "fake"
) -> AsyncIterator[EmergencyApi]:
    """The Emergency app with its lifespan (background tasks included) on the test Redis."""
    service_settings = Settings(
        secrets_dir=settings.secrets_dir,
        db_host=settings.db_host,
        db_port=settings.db_port,
        redis_host=settings.redis_host,
        redis_port=settings.redis_port,
        voice_provider=voice_provider,
    )
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    client = Redis.from_url(service_settings.redis_url(), decode_responses=True)
    app = create_app(service_settings, redis=client, keys=StaticKeySource([key.public_key()]))
    try:
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
                yield EmergencyApi(app, http, key)
    finally:
        await client.aclose()


@asynccontextmanager
async def archive_worker(
    engine: AsyncEngine, redis: Redis, *, concurrency: int = 4, name: str = "test-archive"
) -> AsyncIterator[WorkerRuntime]:
    consumer = build_archive_consumer(concurrency=concurrency)
    registry = Registry("emergency", engine, redis, consumers=[consumer])
    runtime = WorkerRuntime(redis, [registry], config=FAST, consumer_name=name)
    runtime.start()
    try:
        yield runtime
    finally:
        await runtime.stop()


async def eventually(check: Callable[[], Awaitable[bool]], timeout_s: float = 30) -> None:
    async with asyncio.timeout(timeout_s):
        while not await check():  # noqa: ASYNC110 - polls external state
            await asyncio.sleep(0.05)


EMERGENCY_TABLES = (
    "emergency.audit_log, emergency.emergency_calls, emergency.emergency_tracks, "
    "emergency.emergency_status_history, emergency.emergencies"
)


async def truncate_emergency(admin: AsyncEngine) -> None:
    """Empty the archive tables (the session database is shared with other integration tests,
    e.g. ``test_migrations_all`` expects an empty ``emergencies``)."""
    async with admin.begin() as conn:
        await conn.execute(text(f"TRUNCATE {EMERGENCY_TABLES}"))


async def rows(engine: AsyncEngine, sql: str, **params: Any) -> list[Any]:
    async with engine.connect() as conn:
        result = await conn.execute(text(sql), params)
        return list(result.all())


__all__ = [
    "FAST",
    "SOS_BODY",
    "EmergencyApi",
    "User",
    "archive_worker",
    "emergency_api",
    "eventually",
    "rows",
    "truncate_emergency",
]
