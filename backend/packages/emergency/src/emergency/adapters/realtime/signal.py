"""``RedisSignalStore``: reads/writes of the 5 s signal-lost sweep (D6-9, architecture.md §19.8).

* :meth:`scan`: ``ZRANGE emergency:live 0 -1``, then one pipeline of ``EXISTS emergency:pos:{id}``
  and ``HGET emergency:alert:{id} signal_lost`` per member.
* :meth:`set_signal`: compare-and-set of the ``signal_lost`` field (§19.3, the one hash field the
  sweep owns): ``WATCH`` the hash, re-read ``status`` / ``signal_lost`` (and ``LINDEX trail -1`` for
  ``last_ts``), then one ``MULTI`` with ``HSET signal_lost`` and the ``PUBLISH`` of
  ``signal.lost`` / ``signal.back`` on ``emergency:dispatch``. A change is therefore published
  exactly once, even when two emergency processes sweep at the same time; a concurrent
  ``AlertStore.mutate`` only sees an ordinary ``WatchError`` and retries.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from redis.asyncio.client import Pipeline
from redis.exceptions import WatchError

from emergency.adapters.realtime import keys
from emergency.adapters.realtime.codec import decode_point
from emergency.adapters.realtime.redis_client import RealtimeRedis
from emergency.domain import dispatch
from emergency.domain.alerts import FINAL_STATUSES, AlertStatus
from emergency.domain.tracking import SignalState

_FLAG = "signal_lost"


def _begin_multi(pipe: Pipeline) -> None:
    begin: Callable[[], object] = pipe.multi
    begin()


def _is_final(raw: Any) -> bool:
    try:
        return AlertStatus(raw) in FINAL_STATUSES
    except ValueError:
        return True  # unreadable status: leave the hash alone


class RedisSignalStore:
    """:class:`emergency.domain.tracking.SignalStore` on Redis."""

    def __init__(self, realtime: RealtimeRedis) -> None:
        self._rt = realtime

    async def scan(self) -> list[SignalState]:
        async with self._rt.guard() as redis:
            members: Any = await redis.zrange(keys.LIVE, 0, -1)
            ids = [str(m) for m in members]
            if not ids:
                return []
            async with redis.pipeline(transaction=False) as pipe:
                for alert_id in ids:
                    pipe.exists(keys.pos_key(alert_id))
                    pipe.hget(keys.alert_key(alert_id), _FLAG)
                replies: list[Any] = await pipe.execute()
        return [
            SignalState(alert_id, bool(replies[2 * i]), replies[2 * i + 1] == "1")
            for i, alert_id in enumerate(ids)
        ]

    async def set_signal(self, alert_id: str, lost: bool) -> bool:
        alert_key = keys.alert_key(alert_id)
        target = "1" if lost else "0"
        try:
            async with self._rt.guard() as redis, redis.pipeline(transaction=True) as pipe:
                await pipe.watch(alert_key)
                raw: Any = await pipe.hmget(alert_key, ["status", _FLAG])
                status, flag = raw[0], raw[1] or "0"
                if not status or _is_final(status) or flag == target:
                    return False  # gone, final (never re-create or touch a final hash) or no change
                if lost:
                    last: Any = await pipe.lindex(keys.trail_key(alert_id), -1)
                    last_ts = None
                    if last is not None:
                        try:
                            last_ts = decode_point(last).ts
                        except ValueError:
                            last_ts = None
                    message = dispatch.signal_lost(alert_id, last_ts)
                else:
                    message = dispatch.signal_back(alert_id)
                _begin_multi(pipe)
                pipe.hset(alert_key, _FLAG, target)
                pipe.publish(keys.DISPATCH_CHANNEL, message.to_json())
                await pipe.execute()
                return True
        except WatchError:
            return False  # the alert changed meanwhile; the next sweep looks again


__all__ = ["RedisSignalStore"]
