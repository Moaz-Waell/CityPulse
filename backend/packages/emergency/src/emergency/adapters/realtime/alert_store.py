"""``RedisAlertStore`` and ``RedisDispatchBus`` (architecture.md §19.3 to §19.5, D7-1).

The alert hash, the active/idempotency keys, ``emergency.archive`` ``XADD`` and
``emergency:dispatch`` ``PUBLISH`` for state changes are written **only** here (CLAUDE.md §14).
See :mod:`emergency.domain.ports` for the ``mutate`` contract.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import Any

from redis.asyncio.client import Pipeline
from redis.exceptions import WatchError

from citypulse_common.idempotency import IDEMPOTENCY_TTL_S, IdempotencyRecord
from citypulse_common.streams import EMERGENCY_ARCHIVE, Envelope, default_maxlen
from emergency.adapters.realtime import keys
from emergency.adapters.realtime.codec import (
    decode_alert,
    decode_point,
    encode_alert,
    encode_fields,
    encode_point,
)
from emergency.adapters.realtime.redis_client import RealtimeRedis
from emergency.domain import dispatch, events
from emergency.domain.alerts import Alert, TrailPoint
from emergency.domain.dispatch import DispatchMessage
from emergency.domain.ports import (
    AlertNotFound,
    Change,
    CreateOutcome,
    CreateResult,
    StoreBusy,
)

#: ``WatchError`` retries of ``mutate`` (§19.5: "retry up to 5 times" → 6 attempts).
MUTATE_RETRIES = 5
#: ``WatchError`` retries of ``create`` (§19.4: "retry once" → 2 attempts).
CREATE_RETRIES = 1
#: Redis GEO accepts latitudes within ±85.05112878°. An SOS is never refused (§19.4), so only the
#: ``emergency:live`` entry is clamped; the hash, trail and archive keep the real latitude.
GEO_MAX_LAT = 85.05112878
IDEM_ID_FIELD = "emergency_id"


def _geo_lat(lat: float) -> float:
    return max(-GEO_MAX_LAT, min(GEO_MAX_LAT, lat))


def _redis_mapping(fields: dict[str, str]) -> dict[Any, Any]:
    """redis-py's stubs want ``dict[EncodableT, EncodableT]`` (invariant keys)."""
    return dict(fields)


def _begin_multi(pipe: Pipeline) -> None:
    """``MULTI``: redis-py ships ``Pipeline.multi`` unannotated, so call it via a typed alias."""
    begin: Callable[[], object] = pipe.multi
    begin()


def _queue_event(pipe: Pipeline, envelope: Envelope) -> None:
    pipe.xadd(
        EMERGENCY_ARCHIVE,
        _redis_mapping(envelope.to_fields()),
        maxlen=default_maxlen(EMERGENCY_ARCHIVE),
        approximate=True,
    )


def _queue_message(pipe: Pipeline, message: DispatchMessage) -> None:
    pipe.publish(keys.DISPATCH_CHANNEL, message.to_json())


class RedisAlertStore:
    """:class:`emergency.domain.ports.AlertStore` on Redis."""

    def __init__(self, realtime: RealtimeRedis) -> None:
        self._rt = realtime

    # ------------------------------------------------------------------ intake (§19.4)
    async def create(self, alert: Alert, idem_key: str, body_hash: str) -> CreateResult:
        alert = replace(alert, seq=1)
        idem = keys.idem_key(alert.reporter_id, idem_key)
        active = keys.active_key(alert.reporter_id)
        for _ in range(1 + CREATE_RETRIES):
            try:
                async with self._rt.guard() as redis, redis.pipeline(transaction=True) as pipe:
                    await pipe.watch(idem, active)
                    decided = await self._existing(pipe, idem, active, body_hash)
                    if decided is not None:
                        return decided
                    _begin_multi(pipe)
                    self._queue_create(pipe, alert, idem, body_hash)
                    await pipe.execute()
                    return CreateResult(CreateOutcome.NEW, alert.id, alert)
            except WatchError:
                continue
        raise StoreBusy("The alert store is busy; retry.")

    async def _existing(
        self, pipe: Pipeline, idem: str, active: str, body_hash: str
    ) -> CreateResult | None:
        """§19.4 step 3: the idempotency record first, then the citizen's active alert."""
        raw: Any = await pipe.get(idem)
        if raw:
            try:
                record = IdempotencyRecord.loads(raw, IDEM_ID_FIELD)
            except ValueError:
                record = None  # unreadable record: treat the key as new
            if record is not None:
                if record.body_hash != body_hash:
                    return CreateResult(CreateOutcome.KEY_REUSED, None, None)
                first: Any = await pipe.hgetall(keys.alert_key(record.resource_id))
                return CreateResult(CreateOutcome.REPLAY, record.resource_id, decode_alert(first))
        active_id: Any = await pipe.get(active)
        if active_id:
            current = decode_alert(await pipe.hgetall(keys.alert_key(active_id)))
            if current is not None and not current.is_final:
                return CreateResult(CreateOutcome.ACTIVE_EXISTS, current.id, current)
        return None

    @staticmethod
    def _queue_create(pipe: Pipeline, alert: Alert, idem: str, body_hash: str) -> None:
        """The one ``MULTI`` of §19.4 step 4 (D7-1)."""
        point = encode_point(
            TrailPoint(
                seq=0, lat=alert.lat, lng=alert.lng, acc=alert.accuracy_m, ts=alert.created_at
            )
        )
        record = IdempotencyRecord(alert.id, body_hash).dumps(IDEM_ID_FIELD)
        pipe.set(idem, record, ex=IDEMPOTENCY_TTL_S)
        pipe.set(keys.active_key(alert.reporter_id), alert.id)
        pipe.hset(keys.alert_key(alert.id), mapping=_redis_mapping(encode_alert(alert)))
        pipe.set(keys.pos_key(alert.id), point, ex=keys.POS_TTL_S)
        pipe.rpush(keys.trail_key(alert.id), point)
        pipe.geoadd(keys.LIVE, [alert.lng, _geo_lat(alert.lat), alert.id])
        received = events.received(alert)
        _queue_event(pipe, events.build_event(received.type, alert, 1, received.detail))
        _queue_message(pipe, dispatch.alert_new(alert))

    # ------------------------------------------------------------------ reads
    async def get(self, alert_id: str) -> Alert | None:
        async with self._rt.guard() as redis:
            raw: Any = await redis.hgetall(keys.alert_key(alert_id))
        return decode_alert(raw)

    async def get_active_for(self, user_id: str) -> Alert | None:
        async with self._rt.guard() as redis:
            alert_id: Any = await redis.get(keys.active_key(user_id))
            if not alert_id:
                return None
            raw: Any = await redis.hgetall(keys.alert_key(alert_id))
        alert = decode_alert(raw)
        return alert if alert is not None and not alert.is_final else None

    async def active_ids(self) -> list[str]:
        async with self._rt.guard() as redis:
            members: Any = await redis.zrange(keys.LIVE, 0, -1)
        return [str(m) for m in members]

    async def last_point(self, alert_id: str) -> TrailPoint | None:
        async with self._rt.guard() as redis:
            raw: Any = await redis.lindex(keys.trail_key(alert_id), -1)
        if raw is None:
            return None
        try:
            return decode_point(raw)
        except ValueError:
            return None

    # ------------------------------------------------------------------ the write path (§19.5)
    async def mutate(self, alert_id: str, fn: Callable[[Alert], Change]) -> Alert:
        key = keys.alert_key(alert_id)
        for _ in range(1 + MUTATE_RETRIES):
            try:
                async with self._rt.guard() as redis, redis.pipeline(transaction=True) as pipe:
                    await pipe.watch(key)
                    current = decode_alert(await pipe.hgetall(key))
                    if current is None:
                        raise AlertNotFound("Emergency not found.")
                    change = fn(current)
                    if change.is_empty:
                        return current
                    after = change.applied_to(current)
                    owns_active = False
                    if change.final:
                        active = keys.active_key(current.reporter_id)
                        await pipe.watch(active)
                        owns_active = await pipe.get(active) == current.id
                    _begin_multi(pipe)
                    self._queue_change(pipe, current, after, change, owns_active=owns_active)
                    await pipe.execute()
                    return after
            except WatchError:
                continue
        raise StoreBusy("The alert changed concurrently too often; retry.")

    @staticmethod
    def _queue_change(
        pipe: Pipeline, current: Alert, after: Alert, change: Change, *, owns_active: bool
    ) -> None:
        pipe.hset(
            keys.alert_key(after.id),
            mapping=_redis_mapping(encode_fields({**change.fields, "seq": after.seq})),
        )
        for offset, event in enumerate(change.events, start=1):
            _queue_event(
                pipe, events.build_event(event.type, after, current.seq + offset, event.detail)
            )
        for message in change.messages:
            _queue_message(pipe, message)
        if change.final:
            pipe.zrem(keys.LIVE, after.id)
            pipe.delete(keys.pos_key(after.id))
            if owns_active:
                pipe.delete(keys.active_key(after.reporter_id))
            pipe.expire(keys.alert_key(after.id), keys.FINAL_ALERT_TTL_S)
            pipe.expire(keys.trail_key(after.id), keys.FINAL_TRAIL_TTL_S)


class RedisDispatchBus:
    """:class:`emergency.domain.ports.DispatchBus`: one ``PUBLISH emergency:dispatch``."""

    def __init__(self, realtime: RealtimeRedis) -> None:
        self._rt = realtime

    async def publish(self, message: DispatchMessage) -> None:
        async with self._rt.guard() as redis:
            await redis.publish(keys.DISPATCH_CHANNEL, message.to_json())


__all__ = [
    "CREATE_RETRIES",
    "GEO_MAX_LAT",
    "MUTATE_RETRIES",
    "RedisAlertStore",
    "RedisDispatchBus",
]
