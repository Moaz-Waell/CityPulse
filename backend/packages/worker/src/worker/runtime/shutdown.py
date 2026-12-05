"""Stop signals and the bounded drain used at shutdown."""

from __future__ import annotations

import asyncio
import signal
from collections.abc import Callable, Collection, Iterator
from contextlib import contextmanager
from types import FrameType
from typing import Any


class StopSignal:
    """Set by SIGTERM / SIGINT (SIGBREAK on Windows)."""

    def __init__(self) -> None:
        self.event = asyncio.Event()
        self.name: str | None = None

    async def wait(self) -> None:
        # Windows delivers signals only while the loop wakes up, hence the poll.
        while not self.event.is_set():
            try:
                await asyncio.wait_for(self.event.wait(), timeout=0.5)
            except TimeoutError:
                continue


def _stop_signals() -> list[signal.Signals]:
    names = ("SIGTERM", "SIGINT", "SIGBREAK")  # SIGBREAK exists only on Windows
    return [getattr(signal, n) for n in names if hasattr(signal, n)]


@contextmanager
def stop_on_signals() -> Iterator[StopSignal]:
    """Install the handlers for the duration of the block, then restore the previous ones."""
    loop = asyncio.get_running_loop()
    stop = StopSignal()

    def request_stop(signum: int, _frame: FrameType | None) -> None:
        # No logging here: a signal can interrupt a log call and deadlock on its lock.
        stop.name = signal.Signals(signum).name
        loop.call_soon_threadsafe(stop.event.set)

    previous: dict[signal.Signals, Callable[[int, FrameType | None], Any] | int | None] = {}
    for sig in _stop_signals():
        previous[sig] = signal.signal(sig, request_stop)
    try:
        yield stop
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)


async def cancel_and_wait(tasks: Collection[asyncio.Task[Any]]) -> None:
    """Cancel ``tasks`` and wait until every one of them has ended."""
    for task in tasks:
        task.cancel()
    if tasks:
        await asyncio.wait(tasks)


async def drain(tasks: Collection[asyncio.Task[Any]], timeout_s: float) -> int:
    """Wait up to ``timeout_s`` for ``tasks``; cancel the rest and return how many that was."""
    if not tasks:
        return 0
    _done, pending = await asyncio.wait(tasks, timeout=timeout_s)
    await cancel_and_wait(pending)
    return len(pending)


__all__ = ["StopSignal", "cancel_and_wait", "drain", "stop_on_signals"]
