"""P6-01 R11 / QA 5.5 (API half): a department and a category created through the API reach the
category catalog and a citizen's report, with no code change and no restart (ADR-009).

Civic API (``civic_svc``) → ``GET /categories`` (category cache with an injected 1 s TTL instead
of 60 s; never cleared explicitly, D5-2) → ``POST /tickets`` (``civic.intake`` stream) → the
``civic.intake`` worker consumer (``civic_svc``) → receipt ``ACCEPTED`` with the new category.
Photos are checked by a fake inspector (no MinIO). The report point is in Aswan, far from every
other civic test point.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from citypulse_common.auth import AUDIENCE, ISSUER, StaticKeySource, rsa_public_jwk
from citypulse_common.settings import BaseServiceSettings
from civic.adapters.admin_repository import SqlAdminConfig
from civic.adapters.category_cache import CachedCategoryCatalog, SqlCategoryCatalog
from civic.adapters.intake_publisher import RedisIntakeQueue
from civic.adapters.notify_publisher import RedisCivicNotifier
from civic.adapters.receipt_store import RedisReceiptStore
from civic.config import Settings
from civic.domain.categories import CategoryService
from civic.domain.intake_service import IntakeService
from civic.domain.media import new_media_key
from civic.domain.receipts import ReceiptStatus
from civic.main import API_PREFIX, build_services, create_app, create_redis, install_services
from pg_harness import Postgres
from worker.civic.intake import IntakeDeps, build_intake_consumer
from worker.runtime import Registry, RuntimeConfig, WorkerRuntime

ASWAN = {"lat": 24.0889, "lng": 32.8998}
DEPT_CODE, CATEGORY_CODE = "PARKS_P601", "BENCHES_P601"
FAST = RuntimeConfig(
    block_ms=100,
    reclaim_interval_s=0.1,
    min_idle_ms=400,
    heartbeat_interval_s=0.1,
    drain_timeout_s=5,
    error_backoff_s=0.1,
)
TEARDOWN = [
    "TRUNCATE civic.tickets CASCADE",
    f"DELETE FROM civic.categories WHERE code = '{CATEGORY_CODE}'",  # noqa: S608
    f"DELETE FROM civic.departments WHERE code = '{DEPT_CODE}'",  # noqa: S608
]


class Ready:
    async def all_ready(self, keys: Sequence[str]) -> bool:
        return True


@dataclass
class Api:
    client: httpx.AsyncClient
    key: Any

    def auth(self, role: str, sub: UUID | None = None) -> dict[str, str]:
        now = int(time.time())
        claims = {
            "sub": str(sub or uuid4()),
            "role": role,
            "kyc_status": "VERIFIED",
            "phone": "+201000000009",
            "iss": ISSUER,
            "aud": AUDIENCE,
            "iat": now,
            "exp": now + 900,
        }
        kid = rsa_public_jwk(self.key.public_key())["kid"]
        token = jwt.encode(claims, self.key, algorithm="RS256", headers={"kid": kid})
        return {"Authorization": f"Bearer {token}"}


async def _run(engine: AsyncEngine, statements: list[str]) -> None:
    async with engine.begin() as conn:
        for statement in statements:
            await conn.execute(text(statement))


@pytest.fixture
async def api(
    migrations: Postgres,
    settings: BaseServiceSettings,
    engines: dict[str, AsyncEngine],
    redis: Redis,
    tmp_path: Path,
) -> AsyncIterator[Api]:
    admin = engines["admin"]
    await _run(admin, TEARDOWN)  # a previous run that died half-way
    secrets = tmp_path / "secrets"
    secrets.mkdir()
    (secrets / "redis_password").write_text((settings.secrets_dir / "redis_password").read_text())
    (secrets / "minio_root_user").write_text("citypulse-test")
    (secrets / "minio_root_password").write_text("test-secret-key-0123456789")
    civic_settings = Settings(
        secrets_dir=secrets,
        redis_host=settings.redis_host,
        redis_port=settings.redis_port,
        storage_public_endpoint="http://localhost:9000",
    )
    client_redis = create_redis(civic_settings)
    engine = engines["civic_svc"]
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    services = await build_services(civic_settings, engine=engine, redis=client_redis)
    services.keys = StaticKeySource([key.public_key()])
    # The cache seam: 1 s TTL instead of 60 s (QA 5.5 itself measures the 60 s in P7-03).
    categories = CategoryService(
        CachedCategoryCatalog(client_redis, SqlCategoryCatalog(engine, timeout_s=2.0), ttl_s=1),
        all_reader=SqlAdminConfig(engine),
    )
    queue = RedisIntakeQueue(client_redis)
    await queue.load()
    services.categories = categories
    services.intake = IntakeService(queue, categories)
    app = create_app(civic_settings, services=services)
    install_services(app, services)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://civic") as client:
        try:
            yield Api(client, key)
        finally:
            await client_redis.aclose()
            await _run(admin, TEARDOWN)


async def _category_ids(api: Api, headers: dict[str, str]) -> list[int]:
    resp = await api.client.get(f"{API_PREFIX}/categories", headers=headers)
    assert resp.status_code == 200, resp.text
    return [c["id"] for c in resp.json()]


async def test_new_department_and_category_reach_intake(
    api: Api, engines: dict[str, AsyncEngine], redis: Redis
) -> None:
    mona, sara = api.auth("MANAGER"), uuid4()
    citizen = api.auth("CITIZEN", sara)
    before = await _category_ids(api, citizen)  # warms the cache without the new category

    resp = await api.client.post(
        f"{API_PREFIX}/departments",
        json={"code": DEPT_CODE, "name": "Parks Maintenance"},
        headers=mona,
    )
    assert resp.status_code == 201, resp.text
    resp = await api.client.post(
        f"{API_PREFIX}/categories",
        json={
            "code": CATEGORY_CODE,
            "name": "Broken benches",
            "department_id": resp.json()["id"],
            "sla_hours": 72,
        },
        headers=mona,
    )
    assert resp.status_code == 201, resp.text
    category_id = resp.json()["id"]
    assert category_id not in before

    async with asyncio.timeout(10):  # cache TTL (1 s here, 60 s in production)
        while category_id not in await _category_ids(api, citizen):  # noqa: ASYNC110
            await asyncio.sleep(0.2)

    body = {
        "category_id": category_id,
        "location": ASWAN,
        "media_keys": [new_media_key(sara, uuid4())],
    }
    resp = await api.client.post(
        f"{API_PREFIX}/tickets",
        json=body,
        headers={**citizen, "Idempotency-Key": str(uuid4())},
    )
    assert resp.status_code == 202, resp.text
    receipt_id = UUID(resp.json()["receipt_id"])

    deps = IntakeDeps(
        receipts=RedisReceiptStore(redis), media=Ready(), notifier=RedisCivicNotifier(redis)
    )
    registry = Registry(
        "civic", engines["civic_svc"], redis, consumers=[build_intake_consumer(deps, concurrency=2)]
    )
    runtime = WorkerRuntime(redis, [registry], config=FAST, consumer_name="test-p601")
    runtime.start()
    try:
        async with asyncio.timeout(30):
            while True:
                receipt = await RedisReceiptStore(redis).get(receipt_id)
                if receipt is not None and receipt.status is not ReceiptStatus.QUEUED:
                    break
                await asyncio.sleep(0.05)
    finally:
        await runtime.stop()
    assert receipt.status is ReceiptStatus.ACCEPTED, receipt
    assert receipt.ticket_id is not None
    async with engines["admin"].connect() as conn:
        row = (
            await conn.execute(
                text("SELECT category_id, reporter_id FROM civic.tickets WHERE id = :id"),
                {"id": receipt.ticket_id},
            )
        ).one()
    assert (row.category_id, row.reporter_id) == (category_id, sara)
