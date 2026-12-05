"""drain(): bounded wait, then cancel."""

from __future__ import annotations

import asyncio
import signal

from worker.runtime.shutdown import drain, stop_on_signals


async def test_drain_waits_for_quick_tasks_and_cancels_slow_ones() -> None:
    quick = asyncio.create_task(asyncio.sleep(0.02))
    slow = asyncio.create_task(asyncio.sleep(60))
    assert await drain([quick, slow], 0.2) == 1
    assert quick.done()
    assert not quick.cancelled()
    assert slow.cancelled()


async def test_drain_of_nothing_returns_at_once() -> None:
    assert await drain([], 60) == 0


async def test_signal_sets_stop_and_handlers_are_restored() -> None:
    before = signal.getsignal(signal.SIGINT)
    with stop_on_signals() as stop:
        signal.raise_signal(signal.SIGINT)
        await asyncio.wait_for(stop.wait(), timeout=2)
        assert stop.name == "SIGINT"
    assert signal.getsignal(signal.SIGINT) is before
