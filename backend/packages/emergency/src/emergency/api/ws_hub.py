"""In-process WebSocket registry (Dispatcher Feed Hub + Live Tracking sockets) and the socket loop.

:class:`WsHub` keeps console sockets by user id and track sockets by alert id, and turns each
``emergency:dispatch`` message into queued frames (architecture.md §19.7):

* ``console`` → every console socket, or only the sockets of ``console_to``;
* ``citizen`` → every track socket of ``emergency_id``;
* ``close_citizen`` → a close marker queued **after** that frame (``deliver`` never closes a
  socket itself; each socket's writer task sends the frame, then closes with the code).

Every socket (:class:`Conn`) has one writer task: the only code that sends on that socket. Its
queue holds at most ``max_queue`` (100) frames; a socket that falls that far behind is closed with
``1013`` (queue dropped) instead of slowing the hub. After the writer **sent** ``call.incoming`` on
a track socket, the hub calls ``CallSignalling.delivered(alert_id, call_id)`` once per call.

The hub also knows whether this process is subscribed to ``emergency:dispatch`` (P6-07). It starts
``down``. When the feed is lost, every console socket is closed with ``1013``: whatever is published
until the next subscribe never reaches this process, so a console must reconnect and re-read
``GET /active``. Track sockets stay open.

:func:`serve` is the per-socket loop shared by both channels: reader (16 KB limit → ``1009``;
malformed or unknown frames dropped and counted, > 20 in a minute → ``1008``; ``pong`` resets the
missed-ping count), pinger (``{"type":"ping"}`` every 20 s, 3 unanswered → ``1001``) and writer.

Logs carry channel, alert id, close code and frame counts only — never a token, coordinates, SDP,
ICE candidates or a phone number.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
from collections import OrderedDict, deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from fastapi import WebSocket

from emergency.domain.dispatch import DispatchMessage, Frame
from emergency.domain.frames import InboundFrame, PongFrame
from emergency.domain.ports import CallSignalling

log = logging.getLogger(__name__)

TRACK = "track"
CONSOLE = "console"

#: RFC 6455 / IANA close codes used here.
CLOSE_GOING_AWAY = 1001  # 3 unanswered pings
CLOSE_POLICY = 1008  # > 20 malformed frames in a minute
CLOSE_TOO_BIG = 1009  # frame > 16 KB
CLOSE_TRY_AGAIN = 1013  # slow consumer (queue full) or a dependency is down

MAX_QUEUE = 100
MAX_BAD_FRAMES = 20
BAD_FRAME_WINDOW_S = 60.0
MAX_MISSED_PINGS = 3
#: How long a socket may take to flush its queue and close after a close was requested.
CLOSE_FLUSH_S = 5.0
_DELIVERED_MEMORY = 1024
FEED_LOST_REASON = "dispatch feed lost"

PING_TEXT = json.dumps({"type": "ping"})


def dumps(frame: Frame) -> str:
    return json.dumps(frame, ensure_ascii=False, separators=(",", ":"))


@dataclass(frozen=True, slots=True)
class _Out:
    text: str
    kind: str
    call_id: str | None = None  # set for call.incoming only


@dataclass(frozen=True, slots=True)
class _Close:
    code: int
    reason: str | None = None


class Conn:
    """One accepted, authenticated socket."""

    def __init__(
        self,
        ws: WebSocket,
        *,
        channel: str,
        user_id: str,
        alert_id: str | None = None,
        max_queue: int = MAX_QUEUE,
        on_call_incoming: Callable[[str, str], Awaitable[None]] | None = None,
    ) -> None:
        self.ws = ws
        self.channel = channel
        self.user_id = user_id
        self.alert_id = alert_id
        self._max = max_queue
        self._on_call_incoming = on_call_incoming
        # unbounded on purpose: the cap is enforced in offer(), so a close marker always fits
        self._queue: asyncio.Queue[_Out | _Close] = asyncio.Queue()
        self._bad: deque[float] = deque()
        self.closing: int | None = None  # close code requested (set once)
        self.close_code: int | None = None  # close code sent, or the client's
        self.frames_in = 0
        self.frames_dropped = 0
        self.missed_pings = 0

    # ------------------------------------------------------------------ queueing
    def offer(self, text: str, kind: str, call_id: str | None = None) -> bool:
        """Queue one frame. A full queue closes the socket with ``1013``."""
        if self.closing is not None:
            return False
        if self._queue.qsize() >= self._max:
            log.warning(
                "ws slow consumer closed",
                extra={"channel": self.channel, "emergency_id": self.alert_id, "close_code": 1013},
            )
            self.request_close(CLOSE_TRY_AGAIN, flush=False)
            return False
        self._queue.put_nowait(_Out(text, kind, call_id))
        return True

    def offer_frame(self, frame: Frame) -> bool:
        return self.offer(dumps(frame), str(frame.get("type", "")))

    def request_close(self, code: int, *, flush: bool = True, reason: str | None = None) -> None:
        """Queue a close marker: queued frames go first (``flush``) or are dropped."""
        if self.closing is not None:
            return
        self.closing = code
        if not flush:
            while not self._queue.empty():
                self._queue.get_nowait()
        self._queue.put_nowait(_Close(code, reason))

    def bad_frame(self, now: float) -> bool:
        """Count a malformed/unknown frame. ``True`` when the socket must close (``1008``)."""
        self.frames_dropped += 1
        self._bad.append(now)
        while self._bad and now - self._bad[0] > BAD_FRAME_WINDOW_S:
            self._bad.popleft()
        return len(self._bad) > MAX_BAD_FRAMES

    # ------------------------------------------------------------------ the one sender
    async def run_writer(self) -> None:
        while True:
            item = await self._queue.get()
            if isinstance(item, _Close):
                with contextlib.suppress(Exception):
                    if item.reason is None:
                        await self.ws.close(item.code)
                    else:
                        await self.ws.close(item.code, item.reason)
                self.close_code = item.code
                return
            try:
                await self.ws.send_text(item.text)
            except Exception:
                return  # the peer is gone; the reader sees the disconnect
            if item.call_id is not None and self._on_call_incoming is not None and self.alert_id:
                await self._on_call_incoming(self.alert_id, item.call_id)


class WsHub:
    """Registry + :meth:`deliver` (the ``emergency:dispatch`` handler)."""

    def __init__(
        self,
        signalling: Callable[[], CallSignalling],
        *,
        max_queue: int = MAX_QUEUE,
    ) -> None:
        self._signalling = signalling
        self.max_queue = max_queue
        self.consoles: dict[str, set[Conn]] = {}
        self.tracks: dict[str, set[Conn]] = {}
        self._delivered: OrderedDict[tuple[str, str], None] = OrderedDict()
        self._feed_up = False

    # ------------------------------------------------------------------ registry
    def connection(
        self, ws: WebSocket, *, channel: str, user_id: str, alert_id: str | None = None
    ) -> Conn:
        """A new (not yet registered) :class:`Conn` wired to this hub."""
        return Conn(
            ws,
            channel=channel,
            user_id=user_id,
            alert_id=alert_id,
            max_queue=self.max_queue,
            on_call_incoming=self.call_incoming_sent if channel == TRACK else None,
        )

    def add(self, conn: Conn) -> None:
        if conn.channel == TRACK and conn.alert_id is not None:
            self.tracks.setdefault(conn.alert_id, set()).add(conn)
        else:
            self.consoles.setdefault(conn.user_id, set()).add(conn)

    def remove(self, conn: Conn) -> None:
        group = self.tracks if conn.channel == TRACK else self.consoles
        key = conn.alert_id if conn.channel == TRACK else conn.user_id
        if key is None:
            return
        members = group.get(key)
        if members is not None:
            members.discard(conn)
            if not members:
                group.pop(key, None)

    # ------------------------------------------------------------------ feed state (P6-07)
    @property
    def feed_is_up(self) -> bool:
        """Is this process subscribed to ``emergency:dispatch``?"""
        return self._feed_up

    def feed_up(self) -> None:
        self._feed_up = True

    def feed_lost(self) -> None:
        """Closes the consoles on the first call after :meth:`feed_up`; later calls do nothing."""
        if not self._feed_up:
            return
        self._feed_up = False
        self.close_consoles(CLOSE_TRY_AGAIN, FEED_LOST_REASON)

    def close_consoles(self, code: int, reason: str) -> None:
        conns = [conn for members in self.consoles.values() for conn in members]
        for conn in conns:
            conn.request_close(code, reason=reason)
        log.warning("consoles closed", extra={"close_code": code, "sockets": len(conns)})

    # ------------------------------------------------------------------ fan-out (§19.7)
    async def deliver(self, message: DispatchMessage) -> None:
        if message.console is not None:
            text, kind = dumps(message.console), str(message.console.get("type", ""))
            if message.console_to is not None:
                targets = list(self.consoles.get(message.console_to, ()))
            else:
                targets = [c for members in self.consoles.values() for c in members]
            for conn in targets:
                conn.offer(text, kind)
        if message.citizen is None and message.close_citizen is None:
            return
        tracks = list(self.tracks.get(message.emergency_id, ()))
        if message.citizen is not None:
            kind = str(message.citizen.get("type", ""))
            call_id = message.citizen.get("call_id") if kind == "call.incoming" else None
            text = dumps(message.citizen)
            for conn in tracks:
                conn.offer(text, kind, call_id if isinstance(call_id, str) else None)
        if message.close_citizen is not None:
            for conn in tracks:
                conn.request_close(message.close_citizen)

    async def call_incoming_sent(self, alert_id: str, call_id: str) -> None:
        """A writer sent ``call.incoming``: tell P4-03 once per ``(alert, call)``."""
        key = (alert_id, call_id)
        if key in self._delivered:
            return
        self._delivered[key] = None
        while len(self._delivered) > _DELIVERED_MEMORY:
            self._delivered.popitem(last=False)
        try:
            await self._signalling().delivered(alert_id, call_id)
        except Exception:
            log.exception("call delivered hook failed", extra={"emergency_id": alert_id})


# ------------------------------------------------------------------ the socket loop
FrameHandler = Callable[[InboundFrame], Awaitable[None]]
Parser = Callable[[str], InboundFrame | None]


async def _reader(conn: Conn, parse: Parser, on_frame: FrameHandler, max_bytes: int) -> None:
    ws = conn.ws
    while conn.closing is None:
        try:
            message: Any = await ws.receive()
        except Exception:
            return
        if message.get("type") == "websocket.disconnect":
            conn.close_code = conn.close_code or message.get("code", 1005)
            return
        text = message.get("text")
        data = text.encode("utf-8") if isinstance(text, str) else message.get("bytes") or b""
        conn.frames_in += 1
        if len(data) > max_bytes:
            conn.request_close(CLOSE_TOO_BIG, flush=False)
            return
        frame = parse(text) if isinstance(text, str) else None
        if frame is None:
            if conn.bad_frame(time.monotonic()):
                conn.request_close(CLOSE_POLICY, flush=False)
                return
            continue
        if isinstance(frame, PongFrame):
            conn.missed_pings = 0
            continue
        try:
            await on_frame(frame)
        except Exception:
            # frame content (coordinates, SDP) never goes into the log line
            log.exception(
                "ws frame handler failed",
                extra={"channel": conn.channel, "emergency_id": conn.alert_id},
            )


async def _pinger(conn: Conn, interval_s: float) -> None:
    while conn.closing is None:
        await asyncio.sleep(interval_s)
        if conn.missed_pings >= MAX_MISSED_PINGS:
            conn.request_close(CLOSE_GOING_AWAY)
            return
        conn.missed_pings += 1
        conn.offer(PING_TEXT, "ping")


async def serve(
    conn: Conn,
    parse: Parser,
    on_frame: FrameHandler,
    *,
    ping_interval_s: float,
    max_frame_bytes: int,
) -> None:
    """Run reader, pinger and writer until the socket is closed by either side."""
    writer = asyncio.create_task(conn.run_writer())
    reader = asyncio.create_task(_reader(conn, parse, on_frame, max_frame_bytes))
    pinger = asyncio.create_task(_pinger(conn, ping_interval_s))
    try:
        await asyncio.wait({writer, reader}, return_when=asyncio.FIRST_COMPLETED)
        if not writer.done():
            if conn.closing is None:
                writer.cancel()  # the client left; nothing more to send
            else:
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(asyncio.shield(writer), CLOSE_FLUSH_S)
    finally:
        for task in (writer, reader, pinger):
            task.cancel()
        await asyncio.gather(writer, reader, pinger, return_exceptions=True)


def log_closed(conn: Conn) -> None:
    log.info(
        "ws closed",
        extra={
            "channel": conn.channel,
            "emergency_id": conn.alert_id,
            "close_code": conn.close_code,
            "frames_in": conn.frames_in,
            "frames_dropped": conn.frames_dropped,
        },
    )


__all__ = [
    "CLOSE_GOING_AWAY",
    "CLOSE_POLICY",
    "CLOSE_TOO_BIG",
    "CLOSE_TRY_AGAIN",
    "CONSOLE",
    "MAX_QUEUE",
    "TRACK",
    "Conn",
    "WsHub",
    "dumps",
    "log_closed",
    "serve",
]
