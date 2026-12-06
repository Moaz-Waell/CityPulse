"""Nominatim adapter, throttle, breaker and cache (task P2-01 R4, R10; ADR-012).

No live network: ``respx`` intercepts httpx. The Redis throttle/cache are in-memory stand-ins with
the same command semantics (``SET NX PX``, ``PTTL``, ``GET``, ``SET EX``); the real Redis commands
are exercised in ``test_redis_adapters.py``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx

from identity.adapters.geocode_cache import CACHE_TTL_S, CachedGeocoder, cache_key
from identity.adapters.geocoder_nominatim import (
    THROTTLE_KEY,
    CircuitBreaker,
    NominatimGeocoder,
    map_nominatim,
)
from identity.domain.address import AddressLookup, GeocodingUnavailableError

BASE = "https://nominatim.test"
FIXTURE = json.loads(
    (Path(__file__).parent / "fixtures" / "nominatim_reverse_tahrir.json").read_text("utf-8")
)
TAHRIR = (30.0444, 31.2357)


class MemoryRedis:
    """``SET NX PX`` / ``PTTL`` / ``GET`` / ``SET EX`` with a manual clock (ms)."""

    def __init__(self) -> None:
        self.now_ms = 0
        self.values: dict[str, tuple[str, int | None]] = {}
        self.sets: list[tuple[str, dict[str, Any]]] = []
        self.down = False

    def _alive(self, key: str) -> bool:
        item = self.values.get(key)
        if item is None:
            return False
        if item[1] is not None and item[1] <= self.now_ms:
            del self.values[key]
            return False
        return True

    async def set(
        self,
        name: str,
        value: str,
        *,
        nx: bool = False,
        px: int | None = None,
        ex: int | None = None,
    ) -> bool | None:
        if self.down:
            raise ConnectionError("redis down")
        self.sets.append((name, {"nx": nx, "px": px, "ex": ex}))
        if nx and self._alive(name):
            return None
        expiry = self.now_ms + px if px else (self.now_ms + ex * 1000 if ex else None)
        self.values[name] = (value, expiry)
        return True

    async def pttl(self, name: str) -> int:
        if not self._alive(name):
            return -2
        expiry = self.values[name][1]
        return -1 if expiry is None else expiry - self.now_ms

    async def get(self, name: str) -> str | None:
        if self.down:
            raise ConnectionError("redis down")
        return self.values[name][0] if self._alive(name) else None


class Sleeper:
    def __init__(self, redis: MemoryRedis | None = None) -> None:
        self.calls: list[float] = []
        self.redis = redis

    async def __call__(self, seconds: float) -> None:
        self.calls.append(seconds)
        if self.redis is not None:
            self.redis.now_ms += int(seconds * 1000)


class ManualClock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


def make(
    redis: MemoryRedis | None = None,
    *,
    email: str | None = "team@example.org",
    breaker: CircuitBreaker | None = None,
    sleep: Sleeper | None = None,
) -> tuple[NominatimGeocoder, MemoryRedis, Sleeper]:
    redis = redis or MemoryRedis()
    sleeper = sleep or Sleeper(redis)
    geocoder = NominatimGeocoder(
        client=httpx.AsyncClient(),
        throttle=redis,
        base_url=BASE,
        contact_email=email,
        version="0.1.0",
        breaker=breaker,
        sleep=sleeper,
    )
    return geocoder, redis, sleeper


def free_slot(redis: MemoryRedis) -> None:
    redis.now_ms += 1000


# ------------------------------------------------------------------ mapping + request shape
def test_field_mapping_from_recorded_fixture() -> None:
    """Recorded Nominatim answer for Tahrir: no city_district, so suburb is the district."""
    result = map_nominatim(FIXTURE)
    assert result == AddressLookup(
        governorate="القاهرة", district="باب اللوق", street="ميدان التحرير"
    )


@pytest.mark.parametrize(
    ("address", "district"),
    [
        ({"suburb": "S", "city": "C", "town": "T"}, "S"),
        ({"city": "C", "town": "T"}, "C"),
        ({"town": "T"}, "T"),
        ({}, None),
    ],
)
def test_district_fallback_order(address: dict[str, str], district: str | None) -> None:
    assert map_nominatim({"address": address}).district == district


def test_error_answer_maps_to_nulls() -> None:
    assert map_nominatim({"error": "Unable to geocode"}) == AddressLookup(None, None, None)


@respx.mock
async def test_request_shape_user_agent_and_no_user_data() -> None:
    route = respx.get(f"{BASE}/reverse").mock(return_value=httpx.Response(200, json=FIXTURE))
    geocoder, redis, _ = make()

    result = await geocoder.reverse(*TAHRIR)

    assert result.street == "ميدان التحرير"
    request = route.calls.last.request
    assert request.headers["User-Agent"] == "CityPulse-7SE2/0.1.0 (team@example.org)"
    params = dict(request.url.params)
    assert params == {
        "format": "jsonv2",
        "lat": "30.044400",
        "lon": "31.235700",
        "zoom": "18",
        "addressdetails": "1",
        "accept-language": "ar,en",
    }
    assert redis.sets[0] == (THROTTLE_KEY, {"nx": True, "px": 1000, "ex": None})


async def test_no_contact_email_is_unavailable_without_network() -> None:
    with respx.mock(assert_all_called=False) as mock:
        route = mock.get(f"{BASE}/reverse")
        geocoder, _, _ = make(email=None)
        with pytest.raises(GeocodingUnavailableError):
            await geocoder.reverse(*TAHRIR)
        assert not route.called


# ------------------------------------------------------------------ throttle
@respx.mock
async def test_throttle_waits_once_then_proceeds() -> None:
    respx.get(f"{BASE}/reverse").mock(return_value=httpx.Response(200, json=FIXTURE))
    redis = MemoryRedis()
    await redis.set(THROTTLE_KEY, "1", nx=True, px=1000)  # another request just used the slot
    redis.now_ms += 400
    geocoder, _, sleeper = make(redis)

    await geocoder.reverse(*TAHRIR)

    assert sleeper.calls == [0.6]


@respx.mock
async def test_throttle_still_busy_after_wait_is_unavailable() -> None:
    route = respx.get(f"{BASE}/reverse").mock(return_value=httpx.Response(200, json=FIXTURE))
    redis = MemoryRedis()
    await redis.set(THROTTLE_KEY, "1", nx=True, px=1000)
    geocoder, _, sleeper = make(redis, sleep=Sleeper(redis=None))  # time does not move

    with pytest.raises(GeocodingUnavailableError):
        await geocoder.reverse(*TAHRIR)
    assert len(sleeper.calls) == 1
    assert not route.called


async def test_throttle_store_down_is_unavailable() -> None:
    redis = MemoryRedis()
    redis.down = True
    geocoder, _, _ = make(redis)
    with pytest.raises(GeocodingUnavailableError):
        await geocoder.reverse(*TAHRIR)


# ------------------------------------------------------------------ timeout, retry, breaker
@respx.mock
async def test_timeout_then_retry_succeeds() -> None:
    route = respx.get(f"{BASE}/reverse").mock(
        side_effect=[httpx.ReadTimeout("slow"), httpx.Response(200, json=FIXTURE)]
    )
    geocoder, _, _ = make()
    assert (await geocoder.reverse(*TAHRIR)).governorate == "القاهرة"
    assert route.call_count == 2


@respx.mock
async def test_timeout_twice_is_unavailable_after_one_retry() -> None:
    route = respx.get(f"{BASE}/reverse").mock(side_effect=httpx.ConnectTimeout("down"))
    geocoder, _, _ = make()
    with pytest.raises(GeocodingUnavailableError):
        await geocoder.reverse(*TAHRIR)
    assert route.call_count == 2  # 1 try + 1 retry


@respx.mock
async def test_5xx_is_retried_and_4xx_is_not() -> None:
    route = respx.get(f"{BASE}/reverse").mock(return_value=httpx.Response(503))
    geocoder, redis, _ = make()
    with pytest.raises(GeocodingUnavailableError):
        await geocoder.reverse(*TAHRIR)
    assert route.call_count == 2
    route.mock(return_value=httpx.Response(403))
    free_slot(redis)
    with pytest.raises(GeocodingUnavailableError):
        await geocoder.reverse(*TAHRIR)
    assert route.call_count == 3


@respx.mock
async def test_breaker_opens_after_5_failed_lookups_for_30_s() -> None:
    route = respx.get(f"{BASE}/reverse").mock(side_effect=httpx.ConnectTimeout("down"))
    clock = ManualClock()
    geocoder, redis, _ = make(breaker=CircuitBreaker(clock=clock))
    for _ in range(5):
        free_slot(redis)
        with pytest.raises(GeocodingUnavailableError):
            await geocoder.reverse(*TAHRIR)
    assert route.call_count == 10

    free_slot(redis)
    with pytest.raises(GeocodingUnavailableError):
        await geocoder.reverse(*TAHRIR)
    assert route.call_count == 10  # open: no call

    clock.t += 30  # half-open: one trial lookup, which succeeds and closes the breaker
    route.mock(side_effect=None, return_value=httpx.Response(200, json=FIXTURE))
    free_slot(redis)
    assert (await geocoder.reverse(*TAHRIR)).district == "باب اللوق"


# ------------------------------------------------------------------ cache
class CountingGeocoder:
    def __init__(self, error: Exception | None = None) -> None:
        self.calls = 0
        self.error = error

    async def reverse(self, lat: float, lng: float) -> AddressLookup:
        self.calls += 1
        if self.error:
            raise self.error
        return AddressLookup("القاهرة", "قصر النيل", None)


def test_cache_key_rounds_to_4_decimals() -> None:
    assert cache_key(30.04444, 31.235749) == "identity:geo:rev:30.0444:31.2357"


async def test_cache_hit_skips_provider_and_logs_hit(caplog: pytest.LogCaptureFixture) -> None:
    redis = MemoryRedis()
    inner = CountingGeocoder()
    cached = CachedGeocoder(inner, redis, "nominatim")
    caplog.set_level("INFO", logger="identity.geocoding")

    first = await cached.reverse(*TAHRIR)
    second = await cached.reverse(30.04441, 31.23569)  # same 4-decimal cell

    assert first == second
    assert inner.calls == 1
    key, opts = next((k, o) for k, o in redis.sets if k.startswith("identity:geo:rev:"))
    assert key == "identity:geo:rev:30.0444:31.2357"
    assert opts["ex"] == CACHE_TTL_S == 7 * 24 * 3600
    hits = [getattr(r, "cache_hit", None) for r in caplog.records if r.msg == "reverse geocode"]
    assert hits == [False, True]
    for record in caplog.records:
        assert getattr(record, "provider", None) == "nominatim"
        assert "latency_ms" in record.__dict__
        assert "قصر" not in record.getMessage()


async def test_failures_are_not_cached() -> None:
    redis = MemoryRedis()
    cached = CachedGeocoder(CountingGeocoder(GeocodingUnavailableError()), redis, "nominatim")
    with pytest.raises(GeocodingUnavailableError):
        await cached.reverse(*TAHRIR)
    assert redis.values == {}


async def test_cache_store_down_falls_through_to_provider() -> None:
    redis = MemoryRedis()
    redis.down = True
    inner = CountingGeocoder()
    result = await CachedGeocoder(inner, redis, "nominatim").reverse(*TAHRIR)
    assert result.district == "قصر النيل"
    assert inner.calls == 1
