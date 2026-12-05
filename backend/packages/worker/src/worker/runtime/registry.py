"""What a worker module registers (consumers, timers) and the runtime that runs all of it."""

from __future__ import annotations

import asyncio
import logging
import os
import socket
from collections.abc import Sequence
from dataclasses import dataclass, field

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine

from worker.runtime.consumer import Consumer, ConsumerRunner, RuntimeConfig
from worker.runtime.timers import Timer, TimerRunner


@dataclass(slots=True)
class Registry:
    """One module's registrations. ``engine`` is that module's own pool and no other (§4.3)."""

    module: str
    engine: AsyncEngine
    redis: Redis
    consumers: list[Consumer] = field(default_factory=list)
    timers: list[Timer] = field(default_factory=list)

    def add_consumer(self, consumer: Consumer) -> None:
        self.consumers.append(consumer)

    def add_timer(self, timer: Timer) -> None:
        self.timers.append(timer)


class WorkerRuntime:
    """Runs every registered consumer and timer; :meth:`stop` drains them within one deadline."""

    def __init__(
        self,
        redis: Redis,
        registries: Sequence[Registry],
        *,
        timers: Sequence[Timer] = (),
        config: RuntimeConfig | None = None,
        consumer_name: str | None = None,
    ) -> None:
        self.config = config or RuntimeConfig()
        name = consumer_name or f"{socket.gethostname()}-{os.getpid()}"
        seen: set[tuple[str, str]] = set()
        self._consumers: list[ConsumerRunner] = []
        for registry in registries:
            for consumer in registry.consumers:
                key = (consumer.stream, consumer.group)
                if key in seen:
                    raise ValueError(f"consumer registered twice: {consumer.stream}")
                seen.add(key)
                self._consumers.append(
                    ConsumerRunner(
                        consumer,
                        redis=redis,
                        engine=registry.engine,
                        logger=logging.getLogger(f"worker.{registry.module}"),
                        name=name,
                        config=self.config,
                    )
                )
        all_timers = [*timers, *(t for registry in registries for t in registry.timers)]
        self._timers = [TimerRunner(timer) for timer in all_timers]

    @property
    def consumer_count(self) -> int:
        return len(self._consumers)

    @property
    def timer_names(self) -> list[str]:
        return [runner.timer.name for runner in self._timers]

    @property
    def _runners(self) -> list[ConsumerRunner | TimerRunner]:
        return [*self._consumers, *self._timers]

    def start(self) -> None:
        for runner in self._runners:
            runner.start()

    async def stop(self) -> None:
        """Stop reading, let in-flight work finish (≤ ``drain_timeout_s``), cancel the rest."""
        timeout = self.config.drain_timeout_s
        await asyncio.gather(*(r.stop(timeout) for r in self._runners))


__all__ = ["Registry", "WorkerRuntime"]
