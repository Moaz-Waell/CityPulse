"""Worker entry point: ``python -m worker.main``.

Starts, logs ``worker started`` with the enabled module list, idles until SIGTERM/SIGINT
(SIGBREAK on Windows), then logs ``worker stopped`` and exits 0. Consumers come in Phase 1.
"""

from __future__ import annotations

import asyncio
import logging
import signal
import sys
from collections.abc import Callable
from types import FrameType

from citypulse_common.logging import configure_logging
from citypulse_common.settings import BaseServiceSettings
from worker import __version__

logger = logging.getLogger("worker")

ENABLED_MODULES: tuple[str, ...] = ("civic", "identity", "emergency")
_POLL_SECONDS = 0.5


def _stop_signals() -> list[signal.Signals]:
    names = ("SIGTERM", "SIGINT", "SIGBREAK")  # SIGBREAK exists only on Windows
    return [getattr(signal, n) for n in names if hasattr(signal, n)]


async def run(stop: asyncio.Event) -> None:
    """Idle until ``stop`` is set. Phase 1 starts the stream consumers and timers here."""
    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(), timeout=_POLL_SECONDS)
        except TimeoutError:
            continue


async def _main_async() -> None:
    loop = asyncio.get_running_loop()
    stop = asyncio.Event()

    received: list[str] = []

    def request_stop(signum: int, _frame: FrameType | None) -> None:
        # No logging here: a signal can interrupt a log call and deadlock on its lock.
        received.append(signal.Signals(signum).name)
        loop.call_soon_threadsafe(stop.set)

    previous: dict[signal.Signals, Callable[[int, FrameType | None], object] | int | None] = {}
    for sig in _stop_signals():
        previous[sig] = signal.signal(sig, request_stop)
    try:
        await run(stop)
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)
    logger.info("stop signal received", extra={"signal": received[0] if received else None})


def main() -> int:
    settings = BaseServiceSettings(service_name="worker")
    configure_logging(settings.service_name, settings.log_level)
    logger.info(
        "worker started",
        extra={"modules": list(ENABLED_MODULES), "version": __version__},
    )
    asyncio.run(_main_async())
    logger.info("worker stopped")
    logging.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
