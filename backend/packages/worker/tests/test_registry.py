"""Registration: identity registers notify.outbound, the others nothing yet; duplicates are
refused."""

from __future__ import annotations

from typing import Any
from unittest.mock import Mock

import pytest

from citypulse_common.settings import BaseServiceSettings
from citypulse_common.streams import Envelope
from worker.main import MODULES
from worker.runtime import Consumer, HandlerContext, Registry, Timer, WorkerRuntime


async def handle(envelope: Envelope, ctx: HandlerContext) -> None: ...


async def tick() -> None: ...


def registry(module: str = "civic") -> Registry:
    anything: Any = Mock()
    return Registry(module, engine=anything, redis=anything)


@pytest.mark.parametrize("module", ["civic", "emergency"])
def test_modules_register_nothing_yet(module: str) -> None:
    reg = registry(module)
    MODULES[module](reg, BaseServiceSettings(service_name="worker"))
    assert reg.consumers == []
    assert reg.timers == []


def test_identity_registers_the_notify_consumer() -> None:
    reg = registry("identity")
    MODULES["identity"](reg, BaseServiceSettings(service_name="worker"))
    assert [(c.stream, c.group, c.concurrency) for c in reg.consumers] == [
        ("notify.outbound", "notify-workers", 4)
    ]
    assert reg.consumers[0].scrub is not None
    assert reg.timers == []


def test_runtime_collects_consumers_and_timers() -> None:
    reg = registry()
    reg.add_consumer(Consumer("civic.intake", "civic-workers", handle))
    reg.add_timer(Timer("refresh", 300, tick))
    runtime = WorkerRuntime(reg.redis, [reg], timers=[Timer("dlq-trim", 60, tick)])
    assert runtime.consumer_count == 1
    assert runtime.timer_names == ["dlq-trim", "refresh"]


def test_the_same_consumer_twice_is_refused() -> None:
    regs = [registry("civic"), registry("identity")]
    for reg in regs:
        reg.add_consumer(Consumer("civic.intake", "civic-workers", handle))
    with pytest.raises(ValueError, match=r"civic\.intake"):
        WorkerRuntime(regs[0].redis, regs)
