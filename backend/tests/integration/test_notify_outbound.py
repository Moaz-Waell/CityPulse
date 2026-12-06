"""P2-03 R5 against real Redis (testcontainers, P1-04 harness): an OTP is XDEL'd after it is sent
and the group has nothing pending; a dead-lettered OTP reaches ``notify.outbound.dlq`` with
``params.code`` redacted and the original deleted. Senders are fakes (no network)."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any
from uuid import UUID

import pytest
from redis.asyncio import Redis

from citypulse_common.streams import GROUPS, NOTIFY_OUTBOUND, Envelope, dlq, publish
from identity.domain.users import User
from worker.identity.notify.handler import NotifyHandler, scrub_dead_letter
from worker.identity.notify.push import PushMessage
from worker.identity.notify.resilience import CircuitOpenError
from worker.identity.notify.sms import SmsMessage
from worker.runtime import Consumer, Registry, RuntimeConfig, WorkerRuntime

PHONE = "+201012345678"
FAST = RuntimeConfig(
    block_ms=100,
    reclaim_interval_s=0.1,
    min_idle_ms=400,
    heartbeat_interval_s=0.1,
    drain_timeout_s=5,
    error_backoff_s=0.1,
)


class Sms:
    name = "fake"

    def __init__(self, *, fails: bool = False) -> None:
        self.sent: list[SmsMessage] = []
        self.fails = fails

    async def send(self, message: SmsMessage) -> None:
        if self.fails:
            raise CircuitOpenError("android_gateway")
        self.sent.append(message)


class Push:
    name = "fake"

    async def send(self, message: PushMessage) -> None: ...


class NoUsers:
    async def get_by_id(self, user_id: UUID) -> User | None:
        return None


def otp(dedupe_key: str, code: str = "482913") -> Envelope:
    return Envelope(
        type="notify.sms",
        producer="identity",
        data={
            "to": {"phone_number": PHONE},
            "template": "OTP_SIGNUP",
            "params": {"code": code, "expires_in_min": 5},
            "dedupe_key": dedupe_key,
        },
    )


async def eventually(check: Callable[[], Awaitable[bool]], timeout_s: float = 15) -> None:
    async with asyncio.timeout(timeout_s):
        while not await check():  # noqa: ASYNC110 - polls external state (Redis)
            await asyncio.sleep(0.05)


async def pending(redis: Redis) -> int:
    summary: Any = await redis.xpending(NOTIFY_OUTBOUND, GROUPS[NOTIFY_OUTBOUND])
    return int(summary["pending"])


@pytest.fixture
async def start(redis: Redis) -> AsyncIterator[Callable[[Sms], WorkerRuntime]]:
    runtimes: list[WorkerRuntime] = []

    def run(sms: Sms) -> WorkerRuntime:
        engine: Any = None  # the handler uses injected fakes, not the pool
        registry = Registry("identity", engine, redis)
        handler = NotifyHandler(sms=sms, push=Push(), users=NoUsers())
        registry.add_consumer(
            Consumer(
                NOTIFY_OUTBOUND,
                GROUPS[NOTIFY_OUTBOUND],
                handler,
                concurrency=4,
                scrub=scrub_dead_letter,
            )
        )
        runtime = WorkerRuntime(redis, [registry], config=FAST, consumer_name="notify-test")
        runtime.start()
        runtimes.append(runtime)
        return runtime

    yield run
    for runtime in runtimes:
        await runtime.stop()


async def test_sent_otps_are_deleted_and_nothing_stays_pending(
    redis: Redis, start: Callable[[Sms], WorkerRuntime]
) -> None:
    sms = Sms()
    start(sms)
    for n in range(5):
        await publish(redis, NOTIFY_OUTBOUND, otp(f"otp-{n}"))
    await publish(redis, NOTIFY_OUTBOUND, otp("otp-0"))  # a duplicate: acked, not sent

    async def done() -> bool:
        return (
            await redis.xlen(NOTIFY_OUTBOUND) == 0
            and len(sms.sent) == 5
            and await pending(redis) == 0
        )

    await eventually(done)
    assert sorted(m.otp_code or "" for m in sms.sent) == ["482913"] * 5
    for n in range(5):
        assert await redis.ttl(f"identity:notify:otp-{n}") > 86_000
    groups: Any = await redis.xinfo_groups(NOTIFY_OUTBOUND)
    assert [(g["name"], g["pending"]) for g in groups] == [("notify-workers", 0)]


async def test_dead_lettered_otp_has_no_code_and_the_original_is_gone(
    redis: Redis, start: Callable[[Sms], WorkerRuntime]
) -> None:
    start(Sms(fails=True))  # breaker open on every delivery → dead letter after the 5th
    source_id = await publish(redis, NOTIFY_OUTBOUND, otp("otp-dead", code="771204"))

    async def dead() -> bool:
        return await redis.xlen(dlq(NOTIFY_OUTBOUND)) == 1

    await eventually(dead, timeout_s=30)
    [(_dead_id, fields)] = await redis.xrange(dlq(NOTIFY_OUTBOUND))
    assert fields["source_id"] == source_id
    assert fields["deliveries"] == "5"
    assert fields["error"] == "CircuitOpenError"
    data = json.loads(fields["data"])
    assert data["params"]["code"] == "***"
    assert data["to"]["phone_number"] == "+20…78"
    dump = json.dumps(fields, ensure_ascii=False)
    assert "771204" not in dump
    assert PHONE not in dump
    assert await redis.xlen(NOTIFY_OUTBOUND) == 0  # XDEL'd in the same MULTI
    assert await pending(redis) == 0
