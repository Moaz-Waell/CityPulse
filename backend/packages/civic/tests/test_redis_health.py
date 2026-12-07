"""P3-06 R3: the shared 5 s "Redis down" memo and the intake queue that honours it."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from redis.asyncio import Redis
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import NoScriptError

from civic.adapters.intake_publisher import RedisIntakeQueue
from civic.adapters.redis_health import RedisHealth
from civic.domain.geo import LatLng
from civic.domain.intake import IntakeMessage
from civic.domain.intake_service import IntakeQueueError

UNREACHABLE_REDIS = 1  # same as conftest: a TCP port nothing listens on


class Clock:
    def __init__(self) -> None:
        self.now = 50.0

    def __call__(self) -> float:
        return self.now


def test_memo_marks_down_for_five_seconds() -> None:
    clock = Clock()
    health = RedisHealth(5.0, clock=clock)
    assert not health.is_down()
    health.mark_down()
    assert health.is_down()
    clock.now += 4.99
    assert health.is_down()
    clock.now += 0.02
    assert not health.is_down()  # after 5 s: try Redis again
    health.mark_down()  # a new failure starts a new window
    clock.now += 1
    assert health.is_down()


def _message() -> IntakeMessage:
    return IntakeMessage(
        receipt_id=uuid4(),
        reporter_id=uuid4(),
        category_id=1,
        location=LatLng(lat=30.0444, lng=31.2357),
        landmark_text=None,
        media_keys=(f"uploads/{uuid4()}/{uuid4()}.jpg",),
        upvote_ticket_id=None,
        submitted_at=datetime.now(UTC),
    )


async def _enqueue(queue: RedisIntakeQueue) -> Any:
    return await queue.enqueue(
        user_id=uuid4(), idempotency_key=uuid4(), body_hash="h", message=_message()
    )


class ScriptRedis:
    """``evalsha``/``eval`` with call counts; ``error`` is raised by every call when set."""

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls = 0

    async def evalsha(self, *_: Any) -> Any:
        self.calls += 1
        raise self.error or NoScriptError("NOSCRIPT")

    async def eval(self, *_: Any) -> Any:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return ["new", str(uuid4())]


async def test_intake_failure_marks_down_and_skips_redis_within_the_memo() -> None:
    clock = Clock()
    health = RedisHealth(5.0, clock=clock)
    redis = ScriptRedis(RedisConnectionError("down"))
    queue = RedisIntakeQueue(redis, health=health)  # type: ignore[arg-type]
    with pytest.raises(IntakeQueueError):
        await _enqueue(queue)
    assert health.is_down()
    assert redis.calls == 1
    with pytest.raises(IntakeQueueError):
        await _enqueue(queue)
    assert redis.calls == 1  # within 5 s: the script is not sent at all
    clock.now += 5.1
    redis.error = None
    await _enqueue(queue)  # Redis is tried again and answers
    assert redis.calls == 2


async def test_noscript_does_not_mark_redis_down() -> None:
    health = RedisHealth(5.0, clock=Clock())
    redis = ScriptRedis()
    queue = RedisIntakeQueue(redis, health=health)  # type: ignore[arg-type]
    queue._sha = "0" * 40  # as if loaded before a Redis restart
    await _enqueue(queue)  # EVALSHA → NOSCRIPT → EVAL
    assert redis.calls == 2
    assert not health.is_down()


async def test_stopped_redis_second_intake_under_100_ms() -> None:
    redis = Redis(
        host="127.0.0.1",
        port=UNREACHABLE_REDIS,
        socket_connect_timeout=0.5,
        socket_timeout=0.5,
        retry=Retry(NoBackoff(), 0),
    )
    queue = RedisIntakeQueue(redis, health=RedisHealth(5.0))
    try:
        with pytest.raises(IntakeQueueError):
            await _enqueue(queue)
        started = time.perf_counter()
        with pytest.raises(IntakeQueueError):
            await _enqueue(queue)
        assert time.perf_counter() - started < 0.1
    finally:
        await redis.aclose()
