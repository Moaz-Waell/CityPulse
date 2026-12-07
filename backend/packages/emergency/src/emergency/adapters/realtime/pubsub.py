"""The ``emergency:dispatch`` subscriber: one per emergency process (architecture.md §19.7).

It runs on its **own** Redis connection, never on the shared client and never inside
``RealtimeRedis.guard()`` (P4-01 report §10 note 6): the shared client has a 1 s socket timeout and
a quiet channel would set the "Redis down" memo every second, turning every SOS into a 503.

The connection has no socket timeout; liveness comes from ``health_check_interval``: each read
waits at most :data:`READ_WAIT_S`, and a read after the interval first sends a ``PING``, so a
dead TCP connection is noticed within about twice :data:`HEALTH_CHECK_S`. Any Redis error → close,
wait (back-off 0.5 s doubling to 10 s), reconnect and subscribe again. Messages published while
disconnected are lost (Pub/Sub has no replay); consoles re-read ``GET /active`` on reconnect.

Each parsed :class:`~emergency.domain.dispatch.DispatchMessage` goes to ``handler`` (the Feed Hub's
``deliver``, wired in ``emergency.main``). A message that does not parse is dropped and logged
without its content (it may hold SDP).
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from redis.asyncio import Redis
from redis.exceptions import RedisError

from emergency.adapters.realtime import keys
from emergency.config import Settings
from emergency.domain.dispatch import DispatchMessage

log = logging.getLogger(__name__)

HEALTH_CHECK_S = 15.0
READ_WAIT_S = 15.0
BACKOFF_START_S = 0.5
BACKOFF_MAX_S = 10.0

Handler = Callable[[DispatchMessage], Awaitable[None]]


def create_pubsub_redis(settings: Settings) -> Redis:
    """A separate client for the subscriber: connect timeout 2 s, **no** socket timeout."""
    return Redis.from_url(
        settings.redis_url(),
        decode_responses=True,
        socket_connect_timeout=2.0,
        socket_timeout=None,
        health_check_interval=HEALTH_CHECK_S,
    )


async def _pump(client: Redis, handler: Handler, on_subscribed: Callable[[], None]) -> None:
    async with client.pubsub(ignore_subscribe_messages=True) as pubsub:
        await pubsub.subscribe(keys.DISPATCH_CHANNEL)
        on_subscribed()
        while True:
            message: Any = await pubsub.get_message(timeout=READ_WAIT_S)
            if message is None or message.get("type") != "message":
                continue
            try:
                parsed = DispatchMessage.from_json(message["data"])
            except ValueError:
                log.warning("dispatch message dropped: not a dispatch message")
                continue
            try:
                await handler(parsed)
            except Exception:
                log.exception(
                    "dispatch handler failed", extra={"emergency_id": parsed.emergency_id}
                )


async def listen_dispatch(
    settings: Settings,
    handler: Handler,
    *,
    client_factory: Callable[[Settings], Redis] = create_pubsub_redis,
) -> None:
    """Subscribe forever (until cancelled), reconnecting with back-off."""
    backoff = BACKOFF_START_S
    failures = 0

    def subscribed() -> None:
        nonlocal backoff, failures
        if failures:
            log.info("dispatch subscriber reconnected", extra={"failures": failures})
        else:
            log.info("dispatch subscriber started")
        backoff, failures = BACKOFF_START_S, 0

    while True:
        client = client_factory(settings)
        try:
            await _pump(client, handler, subscribed)
        except asyncio.CancelledError:
            raise
        except (RedisError, OSError) as exc:
            failures += 1
            if failures == 1:
                log.warning(
                    "dispatch subscriber lost redis; reconnecting",
                    extra={"error": type(exc).__name__},
                )
        finally:
            await client.aclose()
        await asyncio.sleep(backoff)
        backoff = min(backoff * 2, BACKOFF_MAX_S)


__all__ = ["create_pubsub_redis", "listen_dispatch"]
