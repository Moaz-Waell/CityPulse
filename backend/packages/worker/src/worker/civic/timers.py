"""The civic worker timers and their settings (architecture.md §20.5, §20.8).

* ``CIVIC_AUTO_CLOSE_INTERVAL_S`` (default 300): how often ``civic.auto_close`` runs.
* ``CIVIC_AUTO_CLOSE_AFTER_S`` (default 259 200 = 72 h; demo 120): how long a ticket stays RESOLVED
  before it is closed automatically.
* ``CIVIC_MV_REFRESH_INTERVAL_S`` (default 300): how often ``civic.refresh_views`` runs.

Both timers run once at start and use the worker's ``civic_svc`` pool. Anything but a number
> 0 stops the worker start.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from sqlalchemy.ext.asyncio import AsyncEngine

from civic.adapters.feedback_repository import SqlAutoCloseQueries, SqlViewRefresher
from civic.adapters.workflow_repository import SqlUnitOfWork
from civic.domain.dedup import CivicNotifier
from worker.civic import auto_close, views
from worker.civic.auto_close import AutoCloser
from worker.civic.views import refresh_views_once
from worker.runtime import Timer

AUTO_CLOSE_INTERVAL_ENV: Final = "CIVIC_AUTO_CLOSE_INTERVAL_S"
AUTO_CLOSE_AFTER_ENV: Final = "CIVIC_AUTO_CLOSE_AFTER_S"
MV_REFRESH_INTERVAL_ENV: Final = "CIVIC_MV_REFRESH_INTERVAL_S"
DEFAULT_AUTO_CLOSE_INTERVAL_S: Final = 300.0
DEFAULT_AUTO_CLOSE_AFTER_S: Final = 259_200.0
DEFAULT_MV_REFRESH_INTERVAL_S: Final = 300.0


def seconds(env: Mapping[str, str], name: str, default: float) -> float:
    """``name`` from ``env`` as a number of seconds > 0; unset → ``default``."""
    raw = env.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = float(raw.strip())
    except ValueError:
        raise ValueError(f"{name} must be a number > 0, got {raw!r}") from None
    if not value > 0 or value == float("inf"):
        raise ValueError(f"{name} must be a number > 0, got {raw!r}")
    return value


@dataclass(frozen=True, slots=True)
class TimerSettings:
    auto_close_interval_s: float = DEFAULT_AUTO_CLOSE_INTERVAL_S
    auto_close_after_s: float = DEFAULT_AUTO_CLOSE_AFTER_S
    mv_refresh_interval_s: float = DEFAULT_MV_REFRESH_INTERVAL_S

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> TimerSettings:
        return cls(
            auto_close_interval_s=seconds(
                env, AUTO_CLOSE_INTERVAL_ENV, DEFAULT_AUTO_CLOSE_INTERVAL_S
            ),
            auto_close_after_s=seconds(env, AUTO_CLOSE_AFTER_ENV, DEFAULT_AUTO_CLOSE_AFTER_S),
            mv_refresh_interval_s=seconds(
                env, MV_REFRESH_INTERVAL_ENV, DEFAULT_MV_REFRESH_INTERVAL_S
            ),
        )


def build_timers(
    engine: AsyncEngine, notifier: CivicNotifier, settings: TimerSettings
) -> list[Timer]:
    """``civic.auto_close`` and ``civic.refresh_views`` on ``engine`` (the civic pool)."""
    closer = AutoCloser(
        SqlAutoCloseQueries(engine),
        SqlUnitOfWork(engine),
        notifier,
        after_s=settings.auto_close_after_s,
    )
    refresher = SqlViewRefresher(engine)

    async def close() -> None:
        await closer.run_once()

    async def refresh() -> None:
        await refresh_views_once(refresher)

    return [
        Timer(auto_close.TIMER_NAME, settings.auto_close_interval_s, close, run_on_start=True),
        Timer(views.TIMER_NAME, settings.mv_refresh_interval_s, refresh, run_on_start=True),
    ]


__all__ = [
    "AUTO_CLOSE_AFTER_ENV",
    "AUTO_CLOSE_INTERVAL_ENV",
    "MV_REFRESH_INTERVAL_ENV",
    "TimerSettings",
    "build_timers",
    "seconds",
]
