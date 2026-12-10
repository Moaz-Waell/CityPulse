"""Worker module owned by the civic service: the ``civic.intake`` consumer (P3-02) and the
timers ``civic.auto_close`` and ``civic.refresh_views`` (P5-02), all on the ``civic_svc`` pool.

May import only ``civic.domain``, ``civic.adapters``, ``citypulse_common`` and
``worker.runtime`` (import-linter contract 5).
"""

from __future__ import annotations

import os
from collections.abc import Mapping

from citypulse_common.presign import storage_client
from citypulse_common.settings import BaseServiceSettings
from civic.adapters.intake_repository import SqlIntakeRepository
from civic.adapters.media_inspector import S3MediaInspector
from civic.adapters.notify_publisher import RedisCivicNotifier
from civic.adapters.receipt_store import RedisReceiptStore
from worker.civic.intake import DEFAULT_CONCURRENCY, IntakeDeps, build_intake_consumer
from worker.civic.timers import TimerSettings, build_timers
from worker.runtime import Registry

CONCURRENCY_ENV = "CIVIC_INTAKE_CONCURRENCY"


def intake_concurrency(env: Mapping[str, str]) -> int:
    """``CIVIC_INTAKE_CONCURRENCY``: unset → 4; anything but an integer ≥ 1 stops the start."""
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
    """Add this module's consumers and timers to ``registry``."""
    notifier = RedisCivicNotifier(registry.redis)
    deps = IntakeDeps(
        receipts=RedisReceiptStore(registry.redis),
        media=S3MediaInspector(storage_client(settings), settings.media_bucket),
        notifier=notifier,
    )
    registry.add_consumer(
        build_intake_consumer(
            deps,
            concurrency=intake_concurrency(os.environ),
            repository=SqlIntakeRepository(registry.engine),
        )
    )
    for timer in build_timers(registry.engine, notifier, TimerSettings.from_env(os.environ)):
        registry.add_timer(timer)


__all__ = ["CONCURRENCY_ENV", "intake_concurrency", "register"]
