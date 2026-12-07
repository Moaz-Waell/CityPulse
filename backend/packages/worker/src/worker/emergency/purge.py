"""Timer ``emergency.purge_phone`` (D4-7, architecture.md §19.9, QA 5.3): every
``EMERGENCY_PURGE_INTERVAL_S`` (default 3600 s; also once at start) set
``emergencies.reporter_phone = NULL`` where ``closed_at`` is more than 90 days ago. Logs the row
count only."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Protocol

from worker.runtime import Timer

TIMER_NAME = "emergency.purge_phone"
INTERVAL_ENV = "EMERGENCY_PURGE_INTERVAL_S"
DEFAULT_INTERVAL_S = 3600.0

logger = logging.getLogger("worker.emergency")


class PhonePurger(Protocol):
    async def purge_phones(self) -> int: ...


def purge_interval(env: Mapping[str, str]) -> float:
    """``EMERGENCY_PURGE_INTERVAL_S``: unset → 3600; anything but a number > 0 stops the start."""
    raw = env.get(INTERVAL_ENV)
    if raw is None:
        return DEFAULT_INTERVAL_S
    try:
        value = float(raw.strip())
    except ValueError:
        raise ValueError(f"{INTERVAL_ENV} must be a number > 0, got {raw!r}") from None
    if not value > 0:
        raise ValueError(f"{INTERVAL_ENV} must be a number > 0, got {raw!r}")
    return value


async def purge_once(purger: PhonePurger) -> int:
    rows = await purger.purge_phones()
    logger.info("emergency phones purged", extra={"rows": rows})
    return rows


def build_purge_timer(purger: PhonePurger, *, interval_s: float = DEFAULT_INTERVAL_S) -> Timer:
    async def run() -> None:
        await purge_once(purger)

    # run_on_start: a worker restarted more often than hourly would otherwise never purge.
    return Timer(TIMER_NAME, interval_s, run, run_on_start=True)


__all__ = [
    "DEFAULT_INTERVAL_S",
    "INTERVAL_ENV",
    "TIMER_NAME",
    "PhonePurger",
    "build_purge_timer",
    "purge_interval",
    "purge_once",
]
