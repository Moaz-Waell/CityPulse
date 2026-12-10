"""Timer ``civic.refresh_views`` (FR-14 data freshness, architecture.md §20.5).

Every ``CIVIC_MV_REFRESH_INTERVAL_S`` (and once at start): ``REFRESH MATERIALIZED VIEW
CONCURRENTLY`` of ``civic.mv_defect_heatmap``, then ``civic.mv_response_times``, each in its own
transaction with a 60 s statement timeout. A failing view is logged (class name only) and the next
view still runs; it is retried on the next run.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Sequence
from typing import Final, Protocol

from civic.adapters.feedback_repository import VIEWS

TIMER_NAME: Final = "civic.refresh_views"

logger = logging.getLogger("worker.civic")


class ViewRefresher(Protocol):
    async def refresh(self, view: str) -> None: ...


async def refresh_views_once(
    refresher: ViewRefresher, views: Sequence[str] = VIEWS
) -> dict[str, bool]:
    """Refresh every view in order; returns ``{view: refreshed}``."""
    done: dict[str, bool] = {}
    for view in views:
        started = time.perf_counter()
        try:
            await refresher.refresh(view)
        except Exception as exc:
            # Class name only: driver messages can quote SQL or row values (CLAUDE.md §1 rule 5).
            logger.error(
                f"{TIMER_NAME} view failed",
                extra={
                    "timer": TIMER_NAME,
                    "view": view,
                    "error": type(exc).__name__,
                    "duration_ms": _ms(started),
                },
            )
            done[view] = False
            continue
        logger.info(
            f"{TIMER_NAME} view refreshed",
            extra={"timer": TIMER_NAME, "view": view, "duration_ms": _ms(started)},
        )
        done[view] = True
    return done


def _ms(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 1)


__all__ = ["TIMER_NAME", "ViewRefresher", "refresh_views_once"]
