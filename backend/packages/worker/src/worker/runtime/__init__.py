"""Worker runtime: consumer loop, retries, dead letters, timers, per-module pools, shutdown.

Service-neutral plumbing shared by ``worker.civic``, ``worker.identity`` and ``worker.emergency``;
it must not import any service package (import-linter contract 5d).
"""

from worker.runtime.consumer import (
    Consumer,
    HandlerContext,
    PermanentError,
    RuntimeConfig,
    Scrubber,
)
from worker.runtime.registry import Registry, WorkerRuntime
from worker.runtime.timers import Timer

__all__ = [
    "Consumer",
    "HandlerContext",
    "PermanentError",
    "Registry",
    "RuntimeConfig",
    "Scrubber",
    "Timer",
    "WorkerRuntime",
]
