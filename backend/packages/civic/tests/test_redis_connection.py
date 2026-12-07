"""P3-06 R3: Redis connections resolve DNS in the executor (no unread future after a timeout).

The live proof is AC2 (uvloop in the civic container, ``docker compose stop redis``): uvloop
resolves inside ``create_connection`` with libuv, which a test cannot slow down. These tests pin
the contract of :class:`ExecutorResolvedConnection`: it really connects by host name, maps DNS
failures to redis-py errors, and leaves nothing behind when the connect timeout cancels a slow
lookup.
"""

from __future__ import annotations

import asyncio
import gc
import socket
import time
from typing import Any

import pytest
from redis.asyncio import Redis
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import TimeoutError as RedisTimeoutError

from civic.adapters import redis_connection
from civic.adapters.redis_connection import ExecutorResolvedConnection


def _client(host: str, port: int, timeout: float = 0.3) -> Redis:
    # Same construction as civic.main.create_redis (``connection_class`` goes to the pool).
    return Redis.from_url(
        f"redis://{host}:{port}/0",
        connection_class=ExecutorResolvedConnection,
        socket_connect_timeout=timeout,
        socket_timeout=timeout,
        retry=Retry(NoBackoff(), 0),
    )


async def test_connects_by_host_name(redis_server: Any) -> None:
    client = _client("localhost", redis_server.port, timeout=2.0)
    try:
        assert await client.ping() is True
    finally:
        await client.aclose()


async def test_dns_failure_is_a_connection_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*_: Any) -> Any:
        raise socket.gaierror(-5, "No address associated with hostname")

    monkeypatch.setattr(redis_connection.socket, "getaddrinfo", fail)
    client = _client("redis", 6379)
    try:
        with pytest.raises(RedisConnectionError):
            await client.ping()
    finally:
        await client.aclose()


async def test_slow_dns_times_out_and_leaves_no_unread_future(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def slow_fail(*_: Any) -> Any:  # a stopped compose container: DNS fails after > 2 s
        time.sleep(0.6)
        raise socket.gaierror(-5, "No address associated with hostname")

    monkeypatch.setattr(redis_connection.socket, "getaddrinfo", slow_fail)
    loop = asyncio.get_running_loop()
    contexts: list[dict[str, Any]] = []
    previous = loop.get_exception_handler()
    loop.set_exception_handler(lambda _loop, context: contexts.append(context))
    client = _client("redis", 6379, timeout=0.2)
    try:
        started = time.perf_counter()
        with pytest.raises(RedisTimeoutError):
            await client.ping()
        assert time.perf_counter() - started < 0.5  # bounded by the connect timeout
        await asyncio.sleep(0.8)  # the lookup thread fails meanwhile
        gc.collect()
        await asyncio.sleep(0)
    finally:
        loop.set_exception_handler(previous)
        await client.aclose()
    assert not [c for c in contexts if "never retrieved" in str(c.get("message"))], contexts
