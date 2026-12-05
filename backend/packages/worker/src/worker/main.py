"""Worker entry point: ``python -m worker.main``.

Builds one pool per module, lets each module register its consumers and timers, runs them until
SIGTERM/SIGINT (SIGBREAK on Windows), drains in-flight work, logs ``worker stopped`` and exits 0.
"""

from __future__ import annotations

import asyncio
import logging
import sys
from collections.abc import Callable, Mapping
from types import MappingProxyType

from citypulse_common.logging import configure_logging
from citypulse_common.settings import BaseServiceSettings
from citypulse_common.streams import GROUPS
from worker import __version__, civic, emergency, identity
from worker.runtime.dlq import trim_expired
from worker.runtime.pools import create_module_engine, create_redis
from worker.runtime.registry import Registry, WorkerRuntime
from worker.runtime.shutdown import stop_on_signals
from worker.runtime.timers import Timer

logger = logging.getLogger("worker")

MODULES: Mapping[str, Callable[[Registry, BaseServiceSettings], None]] = MappingProxyType(
    {"civic": civic.register, "identity": identity.register, "emergency": emergency.register}
)
_DAY_S = 24 * 3600


async def run(settings: BaseServiceSettings) -> None:
    redis = create_redis(settings)
    registries: list[Registry] = []
    try:
        for name, register in MODULES.items():
            registry = Registry(name, create_module_engine(name, settings), redis)
            registries.append(registry)
            register(registry, settings)

        async def trim_dead_letters() -> None:
            removed = await trim_expired(redis, GROUPS)
            logger.info("dead letters trimmed", extra={"removed": removed})

        # run_on_start: a worker restarted more than once a day would otherwise never trim.
        trim = Timer("dlq-trim", _DAY_S, trim_dead_letters, run_on_start=True)
        runtime = WorkerRuntime(redis, registries, timers=[trim])
        with stop_on_signals() as stop:
            runtime.start()
            logger.info(
                "worker started",
                extra={
                    "modules": list(MODULES),
                    "consumers": runtime.consumer_count,
                    "timers": runtime.timer_names,
                    "version": __version__,
                },
            )
            await stop.wait()
            logger.info("stop signal received", extra={"signal": stop.name})
            await runtime.stop()
    finally:
        for registry in registries:
            await registry.engine.dispose()
        await redis.aclose()


def main() -> int:
    settings = BaseServiceSettings(service_name="worker")
    configure_logging(settings.service_name, settings.log_level)
    asyncio.run(run(settings))
    logger.info("worker stopped")
    logging.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
