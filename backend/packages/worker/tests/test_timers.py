"""Timer runner: fixed delay, survives exceptions, finishes the current run on stop."""

from __future__ import annotations

import asyncio
import logging

import pytest

from worker.runtime.timers import Timer, TimerRunner


async def test_first_run_waits_for_the_interval_unless_run_on_start() -> None:
    calls: list[str] = []

    async def later() -> None:
        calls.append("later")

    async def now() -> None:
        calls.append("now")

    runners = [TimerRunner(Timer("a", 60, later)), TimerRunner(Timer("b", 60, now, True))]
    for runner in runners:
        runner.start()
    await asyncio.sleep(0.05)
    assert calls == ["now"]
    for runner in runners:
        await asyncio.wait_for(runner.stop(1), timeout=1)  # wakes the 60 s wait


async def test_exception_is_logged_without_its_message_and_the_timer_continues(
    caplog: pytest.LogCaptureFixture,
) -> None:
    third = asyncio.Event()
    calls = 0

    async def fn() -> None:
        nonlocal calls
        calls += 1
        if calls == 3:
            third.set()
        raise RuntimeError("row for +201012345678")

    runner = TimerRunner(Timer("boom", 0.01, fn))
    with caplog.at_level(logging.ERROR):
        runner.start()
        await asyncio.wait_for(third.wait(), timeout=2)
        await runner.stop(1)
    assert caplog.records[0].error == "RuntimeError"  # type: ignore[attr-defined]
    assert "+2010" not in caplog.text


async def test_runs_never_overlap() -> None:
    active = peak = runs = 0

    async def slow() -> None:
        nonlocal active, peak, runs
        active += 1
        peak = max(peak, active)
        await asyncio.sleep(0.03)
        active -= 1
        runs += 1

    runner = TimerRunner(Timer("slow", 0.001, slow))
    runner.start()
    await asyncio.sleep(0.15)
    await runner.stop(1)
    assert runs >= 2
    assert peak == 1


async def test_stop_lets_the_current_run_finish() -> None:
    started = asyncio.Event()
    finished = False

    async def fn() -> None:
        nonlocal finished
        started.set()
        await asyncio.sleep(0.1)
        finished = True

    runner = TimerRunner(Timer("t", 60, fn, run_on_start=True))
    runner.start()
    await started.wait()
    await runner.stop(2)
    assert finished


def test_interval_must_be_positive() -> None:
    async def fn() -> None: ...

    with pytest.raises(ValueError, match="interval_s"):
        Timer("t", 0, fn)
