"""``RedisTrackStore``: the trail / live-position writes of the Live Tracking Handler (§19.8).

One accepted ``gps`` point or one ``gps_batch`` = one ``MULTI``:

* ``RPUSH emergency:trail:{id}`` every point in ``seq`` order, then ``LTRIM -2000 -1``;
* for the newest point only: ``GEOADD emergency:live``, ``SET emergency:pos:{id} … EX 15`` and
  ``PUBLISH emergency:dispatch`` a ``position`` frame for the consoles.

The status check (``HMGET status closed_at``) runs under ``WATCH`` of the alert hash, so a point
racing a final transition can never put the alert back into ``emergency:live`` after the final
``MULTI`` removed it. GPS never writes the alert hash (§19.3): ``mutate`` is not disturbed by GPS,
only the other way round (a status change makes this ``EXEC`` fail and it re-checks).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import datetime
from typing import Any

from redis.asyncio.client import Pipeline
from redis.exceptions import WatchError

from emergency.adapters.realtime import keys
from emergency.adapters.realtime.alert_store import GEO_MAX_LAT
from emergency.adapters.realtime.codec import decode_point, encode_point
from emergency.adapters.realtime.redis_client import RealtimeRedis
from emergency.domain import dispatch
from emergency.domain.alerts import FINAL_STATUSES, AlertStatus, TrailPoint
from emergency.domain.tracking import TrackResult

#: ``WatchError`` retries of one append (a status change landed in between).
APPEND_RETRIES = 3


def _begin_multi(pipe: Pipeline) -> None:
    begin: Callable[[], object] = pipe.multi
    begin()


def _status(raw: Any) -> AlertStatus | None:
    try:
        return AlertStatus(raw) if raw else None
    except ValueError:
        return None


def _time(raw: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(raw) if raw else None
    except ValueError:
        return None


class RedisTrackStore:
    """:class:`emergency.domain.tracking.TrackStore` on Redis."""

    def __init__(self, realtime: RealtimeRedis) -> None:
        self._rt = realtime

    async def append(self, alert_id: str, points: Sequence[TrailPoint]) -> TrackResult:
        if not points:
            raise ValueError("append needs at least one point")
        alert_key = keys.alert_key(alert_id)
        newest = points[-1]
        for _ in range(1 + APPEND_RETRIES):
            try:
                async with self._rt.guard() as redis, redis.pipeline(transaction=True) as pipe:
                    await pipe.watch(alert_key)
                    raw: Any = await pipe.hmget(alert_key, ["status", "closed_at"])
                    status = _status(raw[0])
                    if status is None or status in FINAL_STATUSES:
                        return TrackResult(stored=False, status=status, closed_at=_time(raw[1]))
                    _begin_multi(pipe)
                    trail = keys.trail_key(alert_id)
                    pipe.rpush(trail, *(encode_point(p) for p in points))
                    pipe.ltrim(trail, -keys.TRAIL_MAX_POINTS, -1)
                    lat = max(-GEO_MAX_LAT, min(GEO_MAX_LAT, newest.lat))
                    pipe.geoadd(keys.LIVE, [newest.lng, lat, alert_id])
                    pipe.set(keys.pos_key(alert_id), encode_point(newest), ex=keys.POS_TTL_S)
                    message = dispatch.position(alert_id, newest)
                    pipe.publish(keys.DISPATCH_CHANNEL, message.to_json())
                    await pipe.execute()
                    return TrackResult(stored=True, status=status)
            except WatchError:
                continue
        # the alert kept changing: nothing stored, no ack, so the app keeps the points and resends
        return TrackResult(stored=False, status=None, busy=True)

    async def last_seq(self, alert_id: str) -> int:
        async with self._rt.guard() as redis:
            raw: Any = await redis.lindex(keys.trail_key(alert_id), -1)
        if raw is None:
            return 0
        try:
            return decode_point(raw).seq
        except ValueError:
            return 0


__all__ = ["APPEND_RETRIES", "RedisTrackStore"]
