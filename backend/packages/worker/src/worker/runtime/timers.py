"""Fixed-delay timers: run, wait ``interval_s``, run again. One task per timer."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from worker.runtime.shutdown import drain

logger = logging.getLogger("worker.timers")


@dataclass(frozen=True, slots=True)
class Timer:
    name: str
    interval_s: float
    fn: Callable[[], Awaitable[None]]
    run_on_start: bool = False

    def __post_init__(self) -> None:
        if self.interval_s <= 0:
            raise ValueError("interval_s must be positive")


class TimerRunner:
    def __init__(self, timer: Timer) -> None:
        self.timer = timer
        self._stopping = asyncio.Event()
        self._task: asyncio.Task[None] | None = None

    def start(self) -> None:
        self._task = asyncio.create_task(self._loop(), name=f"timer:{self.timer.name}")

    async def stop(self, timeout_s: float) -> None:
        """Wake the timer if it is waiting; let a run that has started finish."""
        self._stopping.set()
        if self._task is not None and await drain([self._task], timeout_s):
            logger.warning("timer cancelled at shutdown", extra={"timer": self.timer.name})

    async def _loop(self) -> None:
        if self.timer.run_on_start:
            await self._run_once()
        while not await self._stopped_within(self.timer.interval_s):
            await self._run_once()

    async def _stopped_within(self, seconds: float) -> bool:
        try:
            await asyncio.wait_for(self._stopping.wait(), timeout=seconds)
        except TimeoutError:
            return False
        return True

    async def _run_once(self) -> None:
        try:
            await self.timer.fn()
        except Exception as exc:
            # Class name only: messages can quote row values (CLAUDE.md §1 rule 5).
            logger.error(
                "timer failed", extra={"timer": self.timer.name, "error": type(exc).__name__}
            )


__all__ = ["Timer", "TimerRunner"]
