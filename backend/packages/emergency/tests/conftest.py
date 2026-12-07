"""Shared fixtures of the emergency tests (P4-01 kernel; P4-02/P4-03 may reuse them).

* ``redis_server`` — one pinned ``redis:8.10`` container per session (civic conftest pattern):
  skips without Docker on a laptop, fails when ``CI=true``.
* ``redis`` — an empty database on it, ``decode_responses=True`` like the service client.
* ``realtime`` / ``store`` — :class:`RealtimeRedis` + :class:`RedisAlertStore` on that client.
* ``new_alert`` — factory for a RECEIVED :class:`Alert` (override any field).
* ``multis`` — records the queued commands of every ``MULTI … EXEC`` the store runs.
"""

from __future__ import annotations

import os
import time
from collections.abc import AsyncIterator, Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, NoReturn
from uuid import uuid4

import docker  # type: ignore[import-untyped]
import pytest
from docker.errors import DockerException  # type: ignore[import-untyped]
from redis.asyncio import Redis
from redis.asyncio.client import Pipeline
from testcontainers.core.container import DockerContainer

from emergency.adapters.realtime.alert_store import RedisAlertStore
from emergency.adapters.realtime.redis_client import RealtimeRedis
from emergency.domain.alerts import Alert, AlertStatus, Branch, Priority

REDIS_IMAGE = "redis:8.10"
NOW = datetime(2026, 12, 7, 10, 0, 0, tzinfo=UTC)
PHONE = "+201000000001"


def no_docker(reason: str) -> NoReturn:
    """Skip on a laptop without Docker; in CI a silent skip would hide the Redis tests, so fail."""
    if os.environ.get("CI", "").lower() in {"1", "true"}:
        pytest.fail(f"Docker is required in CI: {reason}")
    pytest.skip(f"Docker is not available: {reason}")


@dataclass(frozen=True)
class RedisServer:
    host: str
    port: int


@pytest.fixture(scope="session")
def redis_server() -> Iterator[RedisServer]:
    """One ``redis:8.10`` container for the whole emergency test session."""
    try:
        docker.from_env().ping()
    except DockerException as exc:
        no_docker(type(exc).__name__)
    container = DockerContainer(REDIS_IMAGE).with_exposed_ports(6379)
    with container:
        deadline = time.monotonic() + 60
        while container.exec(["redis-cli", "ping"]).exit_code != 0:
            if time.monotonic() > deadline:
                pytest.fail("Redis did not start")
            time.sleep(0.2)
        yield RedisServer(container.get_container_host_ip(), int(container.get_exposed_port(6379)))


@pytest.fixture
async def redis(redis_server: RedisServer) -> AsyncIterator[Redis]:
    """An empty database on the shared server, decoded like the service's client."""
    client = Redis(host=redis_server.host, port=redis_server.port, decode_responses=True)
    await client.flushdb()
    yield client
    await client.aclose()


@pytest.fixture
def realtime(redis: Redis) -> RealtimeRedis:
    return RealtimeRedis(redis)


@pytest.fixture
def store(realtime: RealtimeRedis) -> RedisAlertStore:
    return RedisAlertStore(realtime)


@pytest.fixture
def new_alert() -> Callable[..., Alert]:
    def make(**overrides: Any) -> Alert:
        values: dict[str, Any] = {
            "id": str(uuid4()),
            "reporter_id": str(uuid4()),
            "reporter_phone": PHONE,
            "reporter_kyc_status": "VERIFIED",
            "branch": Branch.UNCLASSIFIED,
            "sub_type": None,
            "priority": Priority.P1,
            "status": AlertStatus.RECEIVED,
            "lat": 30.0444,
            "lng": 31.2357,
            "accuracy_m": 8.0,
            "created_at": NOW,
        }
        values.update(overrides)
        return Alert(**values)

    return make


@pytest.fixture
def multis(monkeypatch: pytest.MonkeyPatch) -> list[list[tuple[Any, ...]]]:
    """Every transaction's queued commands (``args`` tuples), recorded at ``execute()``."""
    recorded: list[list[tuple[Any, ...]]] = []
    original = Pipeline.execute

    async def execute(self: Pipeline, raise_on_error: bool = True) -> list[Any]:
        if self.explicit_transaction:
            recorded.append([tuple(args) for args, _ in self.command_stack])
        return await original(self, raise_on_error)

    monkeypatch.setattr(Pipeline, "execute", execute)
    return recorded
