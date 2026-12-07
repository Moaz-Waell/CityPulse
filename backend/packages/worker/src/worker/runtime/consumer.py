"""Consumer-group loop: at-least-once delivery with retries and dead letters (CLAUDE.md §4.5).

Life of an entry:

1. ``XREADGROUP`` delivers it (delivery 1). It is *held* until its handler ends.
2. The handler commits its own transaction and returns → ``XACK``.
3. The handler raises → no ACK. The entry stays pending; once idle for ``min_idle_ms`` the
   reclaimer takes it with ``XAUTOCLAIM`` (delivery 2, 3, …), whichever worker it belonged to.
4. Delivery ``max_deliveries`` fails → dead letter + ACK, then ``on_dead``. Malformed entries,
   unknown schema versions and handlers raising :class:`PermanentError` are dead-lettered at once,
   because a retry cannot fix them (SAD §4.6).

A consumer may pass ``scrub``: it gets the raw fields before the dead-letter copy and returns the
fields to keep plus whether the original entry must also be deleted (D6-8: no OTP code may stay
in ``notify.outbound`` or its ``.dlq``). Without ``scrub`` the entry is copied unchanged.

Entries being held are kept fresh with ``XCLAIM … 0 <ids> JUSTID`` (resets the idle time, leaves
the delivery count alone), so a handler slower than ``min_idle_ms`` is not run a second time.

Handlers must be idempotent and must not block the event loop: CPU-bound work goes through
``asyncio.to_thread`` or a process pool, otherwise the heartbeat cannot run.

Log lines carry the entry id and the error class, never the payload or the exception message.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any

from redis.asyncio import Redis
from redis.exceptions import RedisError, ResponseError
from sqlalchemy.ext.asyncio import AsyncEngine

from citypulse_common.streams import Envelope, EnvelopeError
from citypulse_common.tracing import sanitize_trace_id, set_trace_id
from worker.runtime.dlq import dead_letter
from worker.runtime.shutdown import cancel_and_wait, drain


@dataclass(frozen=True, slots=True)
class HandlerContext:
    """What a handler may use: its module's own pool, Redis, a logger, and the entry id."""

    engine: AsyncEngine
    redis: Redis
    logger: logging.Logger
    entry_id: str


Handler = Callable[[Envelope, HandlerContext], Awaitable[None]]
DeadHook = Callable[[Envelope], Awaitable[None]]
#: ``scrub(fields) -> (fields to dead-letter, delete the original entry?)``. If it raises, the
#: dead letter keeps no ``data`` and the original is deleted (fail closed).
Scrubber = Callable[[Mapping[str, str]], tuple[Mapping[str, str], bool]]


class PermanentError(Exception):
    """Raised by a handler when no retry can succeed: the entry is dead-lettered at once."""


@dataclass(frozen=True, slots=True)
class Consumer:
    stream: str
    group: str
    handler: Handler
    concurrency: int = 1
    #: Entries taken per read. Use 1 if a handler can crash the whole process (native code):
    #: a crash also costs one delivery for every entry taken but not yet handled.
    batch: int = 10
    versions: frozenset[int] = frozenset({1})
    #: Called once after the entry was dead-lettered, if its envelope could be parsed.
    on_dead: DeadHook | None = None
    #: Optional redaction of the dead-letter copy (see the module docstring).
    scrub: Scrubber | None = None

    def __post_init__(self) -> None:
        if self.concurrency < 1 or self.batch < 1:
            raise ValueError("concurrency and batch must be at least 1")


@dataclass(frozen=True, slots=True)
class RuntimeConfig:
    """Production values by default; tests shorten them."""

    block_ms: int = 5_000
    reclaim_interval_s: float = 30.0
    min_idle_ms: int = 60_000
    heartbeat_interval_s: float = 20.0
    max_deliveries: int = 5
    drain_timeout_s: float = 20.0
    error_backoff_s: float = 2.0

    def __post_init__(self) -> None:
        if self.heartbeat_interval_s * 1000 >= self.min_idle_ms:
            raise ValueError("heartbeat_interval_s must be shorter than min_idle_ms")


class UnsupportedVersionError(Exception):
    """The envelope's ``v`` is not one the consumer declared."""


class WorkerLostError(Exception):
    """The worker died while handling the last allowed delivery."""


@dataclass(slots=True)
class _Held:
    entry_id: str
    fields: Mapping[str, str]
    deliveries: int
    started: bool = False
    task: asyncio.Task[None] | None = None


class ConsumerRunner:
    """Runs one :class:`Consumer`."""

    def __init__(
        self,
        consumer: Consumer,
        *,
        redis: Redis,
        engine: AsyncEngine,
        logger: logging.Logger,
        name: str,
        config: RuntimeConfig,
    ) -> None:
        self.consumer = consumer
        self._redis = redis
        self._engine = engine
        self._logger = logger
        self._name = name
        self._config = config
        self._slots = asyncio.Semaphore(consumer.concurrency)
        self._held: dict[str, _Held] = {}
        self._released = asyncio.Event()  # pulsed whenever a held entry ends
        self._loops: list[asyncio.Task[None]] = []
        self._heartbeat: asyncio.Task[None] | None = None

    # ------------------------------------------------------------------ lifecycle
    def start(self) -> None:
        stream = self.consumer.stream
        self._loops = [
            asyncio.create_task(self._read_loop(), name=f"read:{stream}"),
            asyncio.create_task(self._reclaim_loop(), name=f"reclaim:{stream}"),
        ]
        self._heartbeat = asyncio.create_task(self._heartbeat_loop(), name=f"heartbeat:{stream}")

    async def stop(self, timeout_s: float) -> None:
        """Stop reading, hand back entries not started yet, let running handlers finish."""
        await cancel_and_wait(self._loops)
        waiting = [h for h in self._held.values() if not h.started]
        await cancel_and_wait([h.task for h in waiting if h.task])
        running = [h.task for h in self._held.values() if h.task]
        _, cancelled = await asyncio.gather(self._hand_back(waiting), drain(running, timeout_s))
        if cancelled:
            # Not ACKed: another delivery will run them again.
            self._log(logging.WARNING, "handlers cancelled at shutdown", count=cancelled)
        if self._heartbeat is not None:  # last: running handlers still need it while draining
            await cancel_and_wait([self._heartbeat])

    async def _hand_back(self, waiting: list[_Held]) -> None:
        """Undo the delivery of entries whose handler never ran, so it does not count as one."""
        for held in waiting:
            try:
                await self._redis.xclaim(
                    self.consumer.stream,
                    self.consumer.group,
                    self._name,
                    0,
                    [held.entry_id],
                    idle=self._config.min_idle_ms,
                    retrycount=held.deliveries - 1,
                    justid=True,
                )
            except RedisError as exc:
                self._log(
                    logging.WARNING, "entry not handed back", entry_id=held.entry_id, error=exc
                )

    # ------------------------------------------------------------------ loops
    async def _ensure_group(self) -> None:
        # From "0", not "$": entries published before the first worker start must be delivered.
        try:
            await self._redis.xgroup_create(
                self.consumer.stream, self.consumer.group, id="0", mkstream=True
            )
        except ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    async def _read_loop(self) -> None:
        group_ready = False
        while True:
            try:
                if not group_ready:
                    await self._ensure_group()
                    group_ready = True
                await self._wait_for_room()
                reply: Any = await self._redis.xreadgroup(
                    self.consumer.group,
                    self._name,
                    {self.consumer.stream: ">"},
                    count=self.consumer.batch,
                    block=self._config.block_ms,
                )
                for _stream, entries in reply or []:
                    for entry_id, fields in entries:
                        self._hold(entry_id, fields, deliveries=1)
            except Exception as exc:
                group_ready = False  # e.g. NOGROUP after Redis lost its data
                self._log(logging.ERROR, "stream read failed", error=exc)
                await asyncio.sleep(self._config.error_backoff_s)

    async def _wait_for_room(self) -> None:
        while len(self._held) >= self.consumer.concurrency:
            self._released.clear()
            await self._released.wait()

    async def _reclaim_loop(self) -> None:
        while True:
            await asyncio.sleep(self._config.reclaim_interval_s)
            try:
                await self._reclaim()
            except Exception as exc:
                self._log(logging.ERROR, "reclaim failed", error=exc)

    async def _reclaim(self) -> None:
        stream, group = self.consumer.stream, self.consumer.group
        cursor = "0-0"
        while True:
            await self._wait_for_room()
            cursor, entries, deleted = await self._redis.xautoclaim(
                stream,
                group,
                self._name,
                self._config.min_idle_ms,
                start_id=cursor,
                count=self.consumer.batch,
            )
            if deleted:  # trimmed by MAXLEN while pending; Redis already dropped them (R-08)
                self._log(logging.ERROR, "pending entries lost to trimming", count=len(deleted))
            if entries:
                async with self._redis.pipeline(transaction=False) as pipe:
                    for entry_id, _fields in entries:
                        pipe.xpending_range(stream, group, min=entry_id, max=entry_id, count=1)
                    pending = await pipe.execute()
                for (entry_id, fields), info in zip(entries, pending, strict=True):
                    if info and entry_id not in self._held:
                        self._hold(entry_id, fields, deliveries=info[0]["times_delivered"])
            if cursor == "0-0":
                return

    async def _heartbeat_loop(self) -> None:
        while True:
            await asyncio.sleep(self._config.heartbeat_interval_s)
            if not self._held:
                continue
            try:
                await self._redis.xclaim(
                    self.consumer.stream,
                    self.consumer.group,
                    self._name,
                    0,
                    list(self._held),
                    justid=True,
                )
            except Exception as exc:
                self._log(logging.ERROR, "heartbeat failed", error=exc)

    # ------------------------------------------------------------------ one entry
    def _hold(self, entry_id: str, fields: Mapping[str, str], deliveries: int) -> None:
        held = _Held(entry_id, fields, deliveries)
        self._held[entry_id] = held
        held.task = asyncio.create_task(self._run(held), name=f"entry:{entry_id}")
        held.task.add_done_callback(lambda _task: self._drop(entry_id))

    def _drop(self, entry_id: str) -> None:
        self._held.pop(entry_id, None)
        self._released.set()

    async def _run(self, held: _Held) -> None:
        async with self._slots:
            held.started = True
            try:
                await self._process(held)
            except Exception as exc:
                # Redis failed while ACKing or dead-lettering: still pending, so it comes back.
                self._log(logging.ERROR, "entry not settled", entry_id=held.entry_id, error=exc)

    async def _process(self, held: _Held) -> None:
        try:
            envelope = Envelope.from_fields(held.fields)
        except EnvelopeError as exc:
            await self._bury(held, None, exc, held.deliveries)
            return
        set_trace_id(sanitize_trace_id(envelope.trace_id))  # this task's context only
        if envelope.v not in self.consumer.versions:
            await self._bury(held, envelope, UnsupportedVersionError(), held.deliveries)
            return
        if held.deliveries > self._config.max_deliveries:
            # The worker died during the last allowed delivery: do not run it once more.
            await self._bury(held, envelope, WorkerLostError(), held.deliveries - 1)
            return
        context = HandlerContext(self._engine, self._redis, self._logger, held.entry_id)
        try:
            await self.consumer.handler(envelope, context)
        except Exception as exc:
            self._log(
                logging.WARNING,
                "handler failed",
                entry_id=held.entry_id,
                error=exc,
                deliveries=held.deliveries,
            )
            if isinstance(exc, PermanentError) or held.deliveries >= self._config.max_deliveries:
                await self._bury(held, envelope, exc, held.deliveries)
            return
        await self._redis.xack(self.consumer.stream, self.consumer.group, held.entry_id)

    async def _bury(
        self, held: _Held, envelope: Envelope | None, error: Exception, deliveries: int
    ) -> None:
        fields, delete_source = self._scrubbed(held)
        await dead_letter(
            self._redis,
            stream=self.consumer.stream,
            group=self.consumer.group,
            entry_id=held.entry_id,
            fields=fields,
            error=type(error).__name__,
            deliveries=deliveries,
            delete_source=delete_source,
        )
        self._log(
            logging.ERROR,
            "entry dead-lettered",
            entry_id=held.entry_id,
            error=error,
            deliveries=deliveries,
        )
        if envelope is None or self.consumer.on_dead is None:
            return
        try:
            await self.consumer.on_dead(envelope)
        except Exception as exc:
            self._log(logging.ERROR, "on_dead failed", entry_id=held.entry_id, error=exc)

    def _scrubbed(self, held: _Held) -> tuple[Mapping[str, str], bool]:
        if self.consumer.scrub is None:
            return held.fields, False
        try:
            return self.consumer.scrub(held.fields)
        except Exception as exc:
            self._log(logging.ERROR, "scrub failed", entry_id=held.entry_id, error=exc)
            return {k: v for k, v in held.fields.items() if k != "data"}, True

    def _log(
        self, level: int, message: str, *, error: Exception | None = None, **extra: Any
    ) -> None:
        if error is not None:
            extra["error"] = type(error).__name__
        self._logger.log(level, message, extra={"stream": self.consumer.stream, **extra})


__all__ = [
    "Consumer",
    "ConsumerRunner",
    "DeadHook",
    "Handler",
    "HandlerContext",
    "PermanentError",
    "RuntimeConfig",
    "Scrubber",
    "UnsupportedVersionError",
    "WorkerLostError",
]
