"""Identity Redis adapters against a real ``redis:8.10`` (task P2-01 R4, R7, R10).

Starts its own container (testcontainers); skips without Docker on a laptop, fails in CI
(``pg_harness.no_docker``). Nominatim itself is mocked with respx: no live network.
"""

from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import httpx
import pytest
import respx
from redis.asyncio import Redis
from testcontainers.core.container import DockerContainer

from citypulse_common.streams import Envelope
from identity.adapters.geocode_cache import CachedGeocoder, cache_key
from identity.adapters.geocoder_nominatim import THROTTLE_KEY, NominatimGeocoder
from identity.adapters.job_publisher import RedisJobPublisher
from identity.domain.address import GeocodingUnavailableError
from pg_harness import require_docker

BASE = "https://nominatim.test"
ANSWER = {"address": {"state": "الجيزة", "suburb": "الدقي", "road": "شارع التحرير"}}


@pytest.fixture(scope="module")
def redis_port() -> Iterator[tuple[str, int]]:
    require_docker()
    container = DockerContainer("redis:8.10").with_exposed_ports(6379)
    with container:
        deadline = time.monotonic() + 60
        while container.exec(["redis-cli", "ping"]).exit_code != 0:
            assert time.monotonic() < deadline, "Redis did not start"
            time.sleep(0.2)
        yield container.get_container_host_ip(), int(container.get_exposed_port(6379))


@pytest.fixture
async def redis(redis_port: tuple[str, int]) -> AsyncIterator[Redis]:
    client = Redis(host=redis_port[0], port=redis_port[1], decode_responses=True)
    await client.flushdb()
    yield client
    await client.aclose()


async def test_publish_otp_sms_and_read_it_back(redis: Redis) -> None:
    entry = await RedisJobPublisher(redis).send_sms(
        phone_number="+201000000099",
        template="OTP_SIGNUP",
        params={"code": "123456", "expires_in_min": 5},
        dedupe_key="otp-1",
    )
    entries: Any = await redis.xrange("notify.outbound", "-", "+")
    [(entry_id, fields)] = entries
    assert entry_id == entry
    envelope = Envelope.from_fields(fields)
    assert envelope.type == "notify.sms"
    assert envelope.data["to"] == {"phone_number": "+201000000099"}


async def test_kyc_submitted_goes_to_kyc_verify(redis: Redis) -> None:
    await RedisJobPublisher(redis).submit_kyc(
        kyc_record_id=uuid4(),
        user_id=uuid4(),
        keys={"id_front": "a", "id_back": "b", "selfie": "c"},
        liveness={"challenge": "BLINK", "completed_at": "2026-12-06T10:00:00Z"},
        submitted_at=datetime.now(UTC),
    )
    entries: Any = await redis.xrange("kyc.verify", "-", "+")
    [(_, fields)] = entries
    assert fields["type"] == "kyc.submitted"
    assert json.loads(fields["data"])["keys"] == {"id_front": "a", "id_back": "b", "selfie": "c"}


@respx.mock
async def test_throttle_and_cache_on_real_redis(redis: Redis) -> None:
    route = respx.get(f"{BASE}/reverse").mock(return_value=httpx.Response(200, json=ANSWER))
    sleeps: list[float] = []

    async def no_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    nominatim = NominatimGeocoder(
        client=httpx.AsyncClient(),
        throttle=redis,
        base_url=BASE,
        contact_email="team@example.org",
        version="0.1.0",
        sleep=no_sleep,
    )
    geocoder = CachedGeocoder(nominatim, redis, "nominatim")

    first = await geocoder.reverse(30.0384, 31.2118)
    ttl_ms = await redis.pttl(THROTTLE_KEY)
    assert 0 < ttl_ms <= 1000  # the 1 req/s slot is taken
    second = await geocoder.reverse(30.0384, 31.2118)  # cache hit: no throttle, no call

    assert first == second
    assert first.district == "الدقي"
    assert route.call_count == 1
    assert sleeps == []
    key = cache_key(30.0384, 31.2118)
    assert 6 * 24 * 3600 < await redis.ttl(key) <= 7 * 24 * 3600

    # another coordinate within the same second: waits (fake sleep), slot still taken → 503 path
    with pytest.raises(GeocodingUnavailableError):
        await geocoder.reverse(30.1, 31.3)
    assert len(sleeps) == 1
    assert 0 < sleeps[0] <= 1.0
    assert await redis.get(cache_key(30.1, 31.3)) is None  # failures are not cached
