"""ConsumerRunner decisions for one entry, without Redis (the loop itself: tests/integration)."""

from __future__ import annotations

import logging
from typing import Any
from unittest.mock import AsyncMock, Mock

import pytest

from citypulse_common.streams import Envelope
from citypulse_common.tracing import get_trace_id
from worker.runtime import Consumer, HandlerContext, RuntimeConfig
from worker.runtime import consumer as consumer_module
from worker.runtime.consumer import ConsumerRunner

FIELDS = Envelope(
    type="t", producer="civic", data={"phone": "+201012345678"}, trace_id="req-1"
).to_fields()


class Harness:
    def __init__(self, monkeypatch: pytest.MonkeyPatch, *, fails: bool = False) -> None:
        self.handled: list[tuple[str, str | None]] = []
        self.on_dead = AsyncMock()
        self.dead_letter = AsyncMock()
        self.redis: Any = Mock(xack=AsyncMock())
        monkeypatch.setattr(consumer_module, "dead_letter", self.dead_letter)

        async def handle(envelope: Envelope, ctx: HandlerContext) -> None:
            self.handled.append((ctx.entry_id, get_trace_id()))
            if fails:
                raise RuntimeError("bad row +201012345678")

        engine: Any = Mock()
        self.runner = ConsumerRunner(
            Consumer("s", "g", handle, on_dead=self.on_dead),
            redis=self.redis,
            engine=engine,
            logger=logging.getLogger("worker.test"),
            name="me",
            config=RuntimeConfig(),
        )

    async def deliver(self, fields: dict[str, str], deliveries: int = 1) -> None:
        self.runner._hold("1-0", fields, deliveries)
        task = self.runner._held["1-0"].task
        assert task is not None
        await task

    @property
    def dead(self) -> tuple[str, int]:
        self.dead_letter.assert_awaited_once()
        kwargs = self.dead_letter.await_args_list[0].kwargs
        return kwargs["error"], kwargs["deliveries"]


async def test_success_acks_and_runs_under_the_message_trace_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    h = Harness(monkeypatch)
    await h.deliver(FIELDS)
    assert h.handled == [("1-0", "req-1")]
    h.redis.xack.assert_awaited_once_with("s", "g", "1-0")
    h.dead_letter.assert_not_awaited()


async def test_failure_is_not_acked_and_logs_no_payload(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    h = Harness(monkeypatch, fails=True)
    await h.deliver(FIELDS, deliveries=4)
    h.redis.xack.assert_not_awaited()
    h.dead_letter.assert_not_awaited()
    record = caplog.records[0]
    assert record.entry_id == "1-0"  # type: ignore[attr-defined]
    assert record.error == "RuntimeError"  # type: ignore[attr-defined]
    assert "+2010" not in repr([vars(r) for r in caplog.records])


async def test_fifth_failure_is_dead_lettered_once(monkeypatch: pytest.MonkeyPatch) -> None:
    h = Harness(monkeypatch, fails=True)
    await h.deliver(FIELDS, deliveries=5)
    assert h.dead == ("RuntimeError", 5)
    h.on_dead.assert_awaited_once()


async def test_worker_lost_during_the_fifth_delivery(monkeypatch: pytest.MonkeyPatch) -> None:
    h = Harness(monkeypatch)
    await h.deliver(FIELDS, deliveries=6)  # the reclaim itself counted as the sixth
    assert h.handled == []
    assert h.dead == ("WorkerLostError", 5)
    h.on_dead.assert_awaited_once()


async def test_malformed_entry_is_dead_lettered_without_on_dead(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    h = Harness(monkeypatch)
    await h.deliver({"garbage": "1"})
    assert h.handled == []
    assert h.dead == ("EnvelopeError", 1)
    h.on_dead.assert_not_awaited()


async def test_unknown_version_is_dead_lettered_with_on_dead(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    h = Harness(monkeypatch)
    await h.deliver({**FIELDS, "v": "2"})
    assert h.handled == []
    assert h.dead == ("UnsupportedVersionError", 1)
    h.on_dead.assert_awaited_once()


async def test_failing_on_dead_is_only_logged(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    h = Harness(monkeypatch, fails=True)
    h.on_dead.side_effect = RuntimeError("no")
    await h.deliver(FIELDS, deliveries=5)
    assert "on_dead failed" in caplog.text
    h.dead_letter.assert_awaited_once()


def test_heartbeat_must_be_shorter_than_the_reclaim_idle_time() -> None:
    with pytest.raises(ValueError, match="heartbeat_interval_s"):
        RuntimeConfig(heartbeat_interval_s=60)


def test_defaults_match_the_task() -> None:
    c = RuntimeConfig()
    assert (c.block_ms, c.reclaim_interval_s, c.min_idle_ms) == (5000, 30, 60_000)
    assert (c.max_deliveries, c.drain_timeout_s) == (5, 20)
