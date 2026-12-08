"""The 5 s "Redis down" memo and the fail-fast client (architecture.md §19.1, §19.4; task R4)."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import pytest
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import ResponseError, WatchError
from redis.exceptions import TimeoutError as RedisTimeoutError

from emergency.adapters.realtime.alert_store import RedisAlertStore
from emergency.adapters.realtime.redis_client import RealtimeRedis, create_redis
from emergency.config import Settings
from emergency.domain.ports import RealtimeUnavailable

UNREACHABLE = 1  # a TCP port nothing listens on


class FakeClock:
    def __init__(self) -> None:
        self.now = 1_000.0

    def __call__(self) -> float:
        return self.now


class FailingClient:
    """Stands in for ``redis.asyncio.Redis``: counts calls, raises ``error`` (or answers)."""

    def __init__(self, error: Exception | None) -> None:
        self.error = error
        self.calls = 0

    async def hgetall(self, key: str) -> dict[str, str]:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return {}


def realtime_with(client: FailingClient, clock: FakeClock) -> RealtimeRedis:
    fake: Any = client
    return RealtimeRedis(fake, memo_s=5.0, clock=clock)


@pytest.mark.parametrize(
    "error",
    [
        RedisConnectionError("refused"),
        RedisTimeoutError("slow"),
        ResponseError("LOADING"),
        TimeoutError(),
        OSError("network unreachable"),
    ],
    ids=["connection", "redis-timeout", "response", "timeout", "oserror"],
)
async def test_memo_fails_fast_for_five_seconds(error: Exception) -> None:
    clock = FakeClock()
    client = FailingClient(error)
    store = RedisAlertStore(realtime_with(client, clock))

    with pytest.raises(RealtimeUnavailable) as info:
        await store.get("a-1")
    assert info.value.status == 503
    assert client.calls == 1

    clock.now += 4.99  # still marked: no network call at all
    with pytest.raises(RealtimeUnavailable):
        await store.get("a-1")
    assert client.calls == 1

    client.error = None  # Redis is back
    clock.now += 0.02  # memo expired → the next call goes to Redis again
    assert await store.get("a-1") is None
    assert client.calls == 2


async def test_watch_error_never_sets_the_memo() -> None:
    clock = FakeClock()
    realtime = realtime_with(FailingClient(None), clock)
    with pytest.raises(WatchError):
        async with realtime.guard():
            raise WatchError("conflict")
    assert not realtime.is_down
    realtime.check()  # does not raise


def lost_connection_watch_error(chain: str) -> WatchError:
    """The WatchError redis-py raises when the socket dies or times out after WATCH."""
    if chain == "cause":
        try:
            raise WatchError("x") from RedisTimeoutError("slow")
        except WatchError as exc:
            return exc
    if chain == "context":
        try:
            try:
                raise RedisConnectionError("reset")
            except RedisConnectionError:
                raise WatchError("x")  # noqa: B904 - mimics redis-py's implicit chain
        except WatchError as exc:
            return exc
    return WatchError("A TimeoutError occurred while watching one or more keys")


async def raise_inside_guard(realtime: RealtimeRedis, error: Exception) -> None:
    async with realtime.guard():
        raise error


@pytest.mark.parametrize("chain", ["cause", "context", "message"])
async def test_watch_error_from_a_lost_connection_sets_the_memo(chain: str) -> None:
    realtime = realtime_with(FailingClient(None), FakeClock())
    with pytest.raises(RealtimeUnavailable):
        await raise_inside_guard(realtime, lost_connection_watch_error(chain))
    assert realtime.is_down


async def test_domain_errors_pass_through_unchanged() -> None:
    realtime = realtime_with(FailingClient(None), FakeClock())
    with pytest.raises(KeyError):
        async with realtime.guard():
            raise KeyError("x")
    assert not realtime.is_down


async def test_real_client_against_a_dead_port_is_fast(tmp_path: Path) -> None:
    settings = Settings(redis_host="127.0.0.1", redis_port=UNREACHABLE, secrets_dir=tmp_path)
    client = create_redis(settings)
    kwargs = client.connection_pool.connection_kwargs
    assert kwargs["socket_connect_timeout"] == 0.5
    assert kwargs["socket_timeout"] == 1.0
    store = RedisAlertStore(RealtimeRedis(client, memo_s=settings.redis_down_memo_s))
    try:
        started = time.monotonic()
        with pytest.raises(RealtimeUnavailable):
            await store.get_active_for("u-1")
        first = time.monotonic() - started
        started = time.monotonic()
        with pytest.raises(RealtimeUnavailable):
            await store.get_active_for("u-1")
        second = time.monotonic() - started
    finally:
        await client.aclose()
    assert first < 1.5
    assert second < 0.05  # memo: no network


def test_settings_defaults_are_section_19_10() -> None:
    settings = Settings()
    assert settings.sos_max_body_bytes == 10_240
    assert settings.emergency_redis_connect_timeout_s == 0.5
    assert settings.emergency_redis_socket_timeout_s == 1.0
    assert settings.redis_down_memo_s == 5
    assert settings.ws_auth_timeout_s == 5
    assert settings.ws_ping_interval_s == 20
    assert settings.ws_max_frame_bytes == 16_384
    assert settings.gps_min_interval_s == 2
    assert settings.signal_sweep_interval_s == 5
    assert settings.call_delivery_timeout_s == 5
    assert settings.call_ring_timeout_s == 30
    assert settings.voice_provider.value == "fake"
    assert settings.webrtc_ice_servers == [{"urls": "stun:stun.l.google.com:19302"}]
    assert settings.media_bucket == "media"
    assert settings.emergency_media_prefix == "emergency-media/"
