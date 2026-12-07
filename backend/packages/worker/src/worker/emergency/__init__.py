"""Worker module owned by the emergency service (P4-03): the ``emergency.archive`` consumer and
the 90-day phone purge timer, both on the ``emergency_archive`` pool (D8-5).

May import only ``emergency.domain``, ``emergency.adapters``, ``citypulse_common`` and
``worker.runtime`` (import-linter contract 5).
"""

from __future__ import annotations

import os
from collections.abc import Mapping

from citypulse_common.settings import BaseServiceSettings
from emergency.adapters.archive_repository import SqlArchiveRepository
from worker.emergency.archive import DEFAULT_CONCURRENCY, build_archive_consumer
from worker.emergency.purge import build_purge_timer, purge_interval
from worker.runtime import Registry

CONCURRENCY_ENV = "EMERGENCY_ARCHIVE_CONCURRENCY"


def archive_concurrency(env: Mapping[str, str]) -> int:
    """``EMERGENCY_ARCHIVE_CONCURRENCY``: unset → 4; anything but an integer ≥ 1 stops the start."""
    raw = env.get(CONCURRENCY_ENV)
    if raw is None:
        return DEFAULT_CONCURRENCY
    try:
        value = int(raw.strip())
    except ValueError:
        raise ValueError(f"{CONCURRENCY_ENV} must be an integer >= 1, got {raw!r}") from None
    if value < 1:
        raise ValueError(f"{CONCURRENCY_ENV} must be an integer >= 1, got {raw!r}")
    return value


def register(registry: Registry, settings: BaseServiceSettings) -> None:
    """Add this module's consumer and timer to ``registry`` (``registry.engine`` = the
    ``emergency_archive`` pool)."""
    repository = SqlArchiveRepository(registry.engine)
    registry.add_consumer(
        build_archive_consumer(concurrency=archive_concurrency(os.environ), repository=repository)
    )
    registry.add_timer(build_purge_timer(repository, interval_s=purge_interval(os.environ)))


__all__ = ["CONCURRENCY_ENV", "archive_concurrency", "register"]
