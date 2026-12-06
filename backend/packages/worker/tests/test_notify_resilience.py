"""R6: retry policy and the per-provider circuit breaker, with a fake clock and fake sleep."""

from __future__ import annotations

import asyncio

import pytest

from worker.identity.notify.resilience import (
    BreakerState,
    CircuitBreaker,
    CircuitOpenError,
    TransientError,
    call_with_retries,
)
from worker.runtime import PermanentError


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


async def no_sleep(_seconds: float) -> None:
    return None


def test_breaker_opens_after_five_consecutive_failures() -> None:
    clock = Clock()
    breaker = CircuitBreaker("p", clock=clock)
    for _ in range(4):
        breaker.before_call()
        breaker.record_failure()
    assert breaker.state is BreakerState.CLOSED
    breaker.before_call()
    breaker.record_failure()
    assert breaker.state is BreakerState.OPEN
    with pytest.raises(CircuitOpenError):
        breaker.before_call()


def test_a_success_resets_the_count() -> None:
    breaker = CircuitBreaker("p", clock=Clock())
    for _ in range(4):
        breaker.record_failure()
    breaker.record_success()
    for _ in range(4):
        breaker.record_failure()
    assert breaker.state is BreakerState.CLOSED


def test_half_open_after_sixty_seconds_lets_exactly_one_call_through() -> None:
    clock = Clock()
    breaker = CircuitBreaker("p", clock=clock)
    for _ in range(5):
        breaker.record_failure()
    clock.now += 59.9
    assert breaker.state is BreakerState.OPEN
    clock.now += 0.1
    assert breaker.state is BreakerState.HALF_OPEN
    breaker.before_call()  # the trial
    with pytest.raises(CircuitOpenError):
        breaker.before_call()  # a second caller while the trial runs


def test_failed_trial_reopens_for_another_sixty_seconds() -> None:
    clock = Clock()
    breaker = CircuitBreaker("p", clock=clock)
    for _ in range(5):
        breaker.record_failure()
    clock.now += 60
    breaker.before_call()
    breaker.record_failure()
    assert breaker.state is BreakerState.OPEN
    clock.now += 59
    assert breaker.state is BreakerState.OPEN
    clock.now += 1
    assert breaker.state is BreakerState.HALF_OPEN


def test_successful_trial_closes() -> None:
    clock = Clock()
    breaker = CircuitBreaker("p", clock=clock)
    for _ in range(5):
        breaker.record_failure()
    clock.now += 60
    breaker.before_call()
    breaker.record_success()
    assert breaker.state is BreakerState.CLOSED
    breaker.before_call()
    breaker.before_call()


async def test_permanent_error_neither_retries_nor_counts() -> None:
    clock = Clock()
    breaker = CircuitBreaker("p", clock=clock)
    calls = 0

    async def call() -> None:
        nonlocal calls
        calls += 1
        raise PermanentError("4xx")

    for _ in range(10):
        with pytest.raises(PermanentError):
            await call_with_retries(call, breaker=breaker, sleep=no_sleep)
    assert calls == 10
    assert breaker.state is BreakerState.CLOSED


async def test_permanent_error_during_the_trial_frees_the_trial_slot() -> None:
    clock = Clock()
    breaker = CircuitBreaker("p", clock=clock)
    for _ in range(5):
        breaker.record_failure()
    clock.now += 60

    async def call() -> None:
        raise PermanentError("4xx")

    with pytest.raises(PermanentError):
        await call_with_retries(call, breaker=breaker, sleep=no_sleep)
    breaker.before_call()  # not stuck


async def test_a_hanging_call_times_out_and_is_retried() -> None:
    attempts = 0

    async def call() -> str:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            await asyncio.sleep(10)
        return "ok"

    breaker = CircuitBreaker("p", clock=Clock())
    assert await call_with_retries(call, breaker=breaker, timeout_s=0.01, sleep=no_sleep) == "ok"
    assert attempts == 3


async def test_retry_delays_and_final_error() -> None:
    sleeps: list[float] = []

    async def record(seconds: float) -> None:
        sleeps.append(seconds)

    async def call() -> None:
        raise TransientError("http 503")

    with pytest.raises(TransientError):
        await call_with_retries(call, breaker=CircuitBreaker("p", clock=Clock()), sleep=record)
    assert sleeps == [0.5, 1.0, 2.0]
