"""The dispatch feed state (P6-07 R1-R3, R5): a console is connected only while this process is
subscribed to ``emergency:dispatch``.

Losing the subscription closes every console with ``1013`` (it reconnects and re-reads
``GET /active``), a console that authenticates meanwhile gets ``1013`` too, and track sockets are
left alone.
"""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import pytest
from redis.exceptions import ConnectionError as RedisConnectionError

from emergency.adapters.realtime import pubsub
from emergency.api.ws_hub import CONSOLE, TRACK, WsHub
from emergency.config import Settings
from emergency.domain import dispatch
from emergency.domain.ports import NullCallSignalling

Env = Any
ALERT = "5743a1c2-7f3e-4c55-9f0a-1b2c3d4e5f60"


# ------------------------------------------------------------------ over a real Redis
def lose_feed(env: Env) -> None:
    """Cut the subscriber's connection, as a Redis restart does, and wait until the hub knows."""
    assert env.redis.client_kill_filter(_type="pubsub") >= 1
    deadline = time.monotonic() + 1.5
    while env.app.state.ws_hub.feed_is_up:
        assert time.monotonic() < deadline, "the hub did not notice the loss"
        time.sleep(0.01)


def test_losing_the_feed_closes_every_console_1013_and_no_track_socket(
    ws_env: Callable[..., Env], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pubsub, "BACKOFF_START_S", 1.0)
    env = ws_env()
    alert = env.alert()
    consoles = [env.console("dina"), env.console("dina"), env.console("karim")]
    track, _ = env.track(alert.id)

    lose_feed(env)

    assert [env.close_code(ws)[0] for ws in consoles] == [1013, 1013, 1013]
    env.subscribed(timeout=10)
    env.publish(dispatch.call_incoming(alert.id, "c1", []))
    assert env.recv_type(track, "call.incoming")["call_id"] == "c1"  # still open, still fed


def test_a_console_is_refused_while_down_and_accepted_after_the_resubscribe(
    ws_env: Callable[..., Env], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pubsub, "BACKOFF_START_S", 3.0)
    env = ws_env()
    lose_feed(env)

    refused = env.connect("/ws/emergency/console")
    refused.send_json({"type": "auth", "token": env.token("dina")})
    assert env.close_code(refused) == (1013, [])
    # the auth and role answers stay the same while the feed is down
    for token, code in ((env.token("sara"), 4403), ("eyJ.not.valid", 4401)):
        ws = env.connect("/ws/emergency/console")
        ws.send_json({"type": "auth", "token": token})
        assert env.close_code(ws)[0] == code
    assert not env.app.state.ws_hub.feed_is_up, "the feed came back too early for this test"

    env.subscribed(timeout=10)
    console = env.console("dina")
    alert = env.alert()
    assert env.recv_type(console, "alert.new")["alert"]["id"] == alert.id


# ------------------------------------------------------------------ the hub alone
@dataclass
class FakeWs:
    closed: list[tuple[int, str | None]] = field(default_factory=list)

    async def close(self, code: int = 1000, reason: str | None = None) -> None:
        self.closed.append((code, reason))


class CountingHub(WsHub):
    """Counts :meth:`close_consoles` calls."""

    def __init__(self) -> None:
        super().__init__(NullCallSignalling)
        self.closings = 0

    def close_consoles(self, code: int, reason: str) -> None:
        self.closings += 1
        super().close_consoles(code, reason)


async def test_the_feed_starts_down_and_each_loss_closes_the_consoles_once() -> None:
    hub = CountingHub()
    assert not hub.feed_is_up
    hub.feed_lost()  # never was up: nothing to close
    assert hub.closings == 0

    hub.feed_up()
    assert hub.feed_is_up
    console, track = FakeWs(), FakeWs()
    conns = [
        hub.connection(console, channel=CONSOLE, user_id="dina"),
        hub.connection(track, channel=TRACK, user_id="sara", alert_id=ALERT),
    ]
    for conn in conns:
        hub.add(conn)
    writers = [asyncio.create_task(conn.run_writer()) for conn in conns]

    hub.feed_lost()
    hub.feed_lost()
    await asyncio.wait_for(writers[0], 1)
    assert not hub.feed_is_up
    assert hub.closings == 1
    assert console.closed == [(1013, "dispatch feed lost")]
    assert track.closed == []

    hub.feed_up()
    hub.feed_lost()  # a second loss counts again
    assert hub.closings == 2
    writers[1].cancel()


# ------------------------------------------------------------------ the listener alone
class ScriptedRedis:
    """A client whose only subscription replays ``replies``: a message, ``None`` (nothing within
    the read time) or an error. After the last one it waits forever."""

    def __init__(self, *replies: Any) -> None:
        self._replies = list(replies)

    def pubsub(self, **_: Any) -> ScriptedRedis:
        return self

    async def __aenter__(self) -> ScriptedRedis:
        return self

    async def __aexit__(self, *_: object) -> None: ...

    async def aclose(self) -> None: ...

    async def subscribe(self, channel: str) -> None: ...

    async def get_message(self, **_: Any) -> Any:
        if not self._replies:
            await asyncio.Event().wait()
        reply = self._replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


SUBSCRIBED = {"type": "subscribe", "pattern": None, "channel": "emergency:dispatch", "data": 1}


async def run_listener(*clients: ScriptedRedis, until: Callable[[], bool], **on: Any) -> None:
    """Run ``listen_dispatch`` over ``clients`` (one per connection) until ``until()``."""
    left = list(clients)

    async def handler(_: Any) -> None: ...

    task = asyncio.create_task(
        pubsub.listen_dispatch(
            Settings(),
            handler,
            client_factory=lambda _: left.pop(0) if left else ScriptedRedis(),  # type: ignore[arg-type,return-value]
            **on,
        )
    )
    try:
        async with asyncio.timeout(3):
            while not until() and not task.done():
                await asyncio.wait({task}, timeout=0.005)
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


async def test_the_feed_is_up_only_after_redis_confirmed_the_subscribe() -> None:
    log: list[str] = []
    unconfirmed = ScriptedRedis(None)  # SUBSCRIBE sent, no reply yet
    with pytest.raises(TimeoutError):
        await run_listener(unconfirmed, until=lambda: bool(log), on_up=lambda: log.append("up"))
    assert log == []
    await run_listener(
        ScriptedRedis(None, SUBSCRIBED), until=lambda: bool(log), on_up=lambda: log.append("up")
    )
    assert log == ["up"]


async def test_retries_during_one_loss_close_the_consoles_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(pubsub, "BACKOFF_START_S", 0.01)
    hub = CountingHub()
    ups: list[int] = []

    def up() -> None:
        hub.feed_up()
        ups.append(hub.closings)

    gone = RedisConnectionError("gone")
    await run_listener(
        ScriptedRedis(SUBSCRIBED, gone),
        ScriptedRedis(gone),
        ScriptedRedis(gone),
        ScriptedRedis(gone),
        ScriptedRedis(SUBSCRIBED),
        until=lambda: len(ups) == 2,
        on_up=up,
        on_down=hub.feed_lost,
    )
    assert ups == [0, 1]  # four failures between the two subscriptions, one closing
    assert hub.feed_is_up


async def test_a_crashed_listener_never_leaves_the_feed_up() -> None:
    hub = CountingHub()
    with pytest.raises(RuntimeError):
        await run_listener(
            ScriptedRedis(SUBSCRIBED, RuntimeError("bug")),
            until=lambda: False,
            on_up=hub.feed_up,
            on_down=hub.feed_lost,
        )
    assert not hub.feed_is_up
    assert hub.closings == 1


def test_the_subscriber_client_never_reconnects_by_itself() -> None:
    """redis-py would subscribe again inside ``get_message`` and hide the gap from the hub."""
    connection = pubsub.create_pubsub_redis(Settings()).connection_pool.make_connection()
    assert connection.retry.get_retries() == 0
