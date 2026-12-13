"""Dispatcher Feed Hub: ``/ws/emergency/console`` (SAD Table 3.5 / 4.7, architecture §19.8) and
the 5 s signal-lost sweep (D6-9).

After first-frame auth the caller must be a DISPATCHER or MANAGER (else close ``4403``). While this
process is not subscribed to ``emergency:dispatch``, it closes the socket with ``1013`` (P6-07).
There is no ``ready`` frame (SAD has none; the console calls ``GET /active`` first). The socket then
gets every ``console`` frame of ``emergency:dispatch`` (or only those whose ``console_to`` is this
user).
Console ``call.*`` frames → ``CallSignalling.console_frame(alert_id=frame.id, …)``; P4-03 owns the
sender checks. SDP and ICE candidates are never logged.

:func:`signal_sweep` is a background task (``emergency.main.BACKGROUND_TASKS``): every
``SIGNAL_SWEEP_INTERVAL_S`` it compares each live alert's ``emergency:pos:{id}`` key with the
hash's ``signal_lost`` flag and flips the flag with one compare-and-set that also publishes
``signal.lost {id, last_ts}`` / ``signal.back {id}`` on ``emergency:dispatch`` (so every process
and console sees it, once). Redis errors are logged at most once a minute; the loop never stops.
"""

from __future__ import annotations

import asyncio
import logging
import time

from fastapi import APIRouter, FastAPI, WebSocket

from emergency.api.ws_auth import (
    CLOSE_FORBIDDEN,
    CLOSE_TRY_AGAIN,
    CONSOLE_ROLES,
    authenticate,
    close,
)
from emergency.api.ws_hub import CONSOLE, WsHub, log_closed, serve
from emergency.config import Settings
from emergency.domain.frames import CallFrame, InboundFrame, parse_console
from emergency.domain.ports import CallSignalling
from emergency.domain.tracking import SignalChange, SignalStore, signal_change

log = logging.getLogger(__name__)

router = APIRouter()

#: The sweep logs a Redis failure at most this often (R6).
SWEEP_ERROR_LOG_EVERY_S = 60.0


@router.websocket("/ws/emergency/console")
async def console_socket(websocket: WebSocket) -> None:
    state = websocket.app.state
    settings: Settings = state.settings
    principal = await authenticate(websocket, settings, channel=CONSOLE)
    if principal is None:
        return
    if principal.role not in CONSOLE_ROLES:
        await close(websocket, CLOSE_FORBIDDEN, channel=CONSOLE)
        return
    hub: WsHub = state.ws_hub
    if not hub.feed_is_up:
        await close(websocket, CLOSE_TRY_AGAIN, channel=CONSOLE)
        return
    # No await from the check above to hub.add(): a loss in between would miss this socket.
    user_id = str(principal.sub)
    conn = hub.connection(websocket, channel=CONSOLE, user_id=user_id)
    hub.add(conn)
    log.info("ws connected", extra={"channel": CONSOLE})

    async def on_frame(frame: InboundFrame) -> None:
        if isinstance(frame, CallFrame) and frame.alert_id is not None:
            signalling: CallSignalling = state.call_signalling
            await signalling.console_frame(frame.alert_id, user_id, frame.frame)

    try:
        await serve(
            conn,
            parse_console,
            on_frame,
            ping_interval_s=settings.ws_ping_interval_s,
            max_frame_bytes=settings.ws_max_frame_bytes,
        )
    finally:
        hub.remove(conn)
        log_closed(conn)


# ------------------------------------------------------------------ signal-lost sweep (D6-9)
async def sweep_once(store: SignalStore) -> int:
    """One pass over ``emergency:live``. Returns how many flags this pass flipped."""
    flipped = 0
    for state in await store.scan():
        change = signal_change(pos_present=state.pos_present, signal_lost=state.signal_lost)
        if change is None:
            continue
        if await store.set_signal(state.alert_id, change is SignalChange.LOST):
            flipped += 1
            log.info(
                "signal lost" if change is SignalChange.LOST else "signal back",
                extra={"emergency_id": state.alert_id},
            )
    return flipped


async def signal_sweep(app: FastAPI) -> None:
    """Background task: :func:`sweep_once` every ``SIGNAL_SWEEP_INTERVAL_S`` (5 s), forever."""
    settings: Settings = app.state.settings
    store: SignalStore = app.state.signal_store
    last_logged: float | None = None
    while True:
        try:
            await sweep_once(store)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            now = time.monotonic()
            if last_logged is None or now - last_logged >= SWEEP_ERROR_LOG_EVERY_S:
                last_logged = now
                log.warning("signal sweep failed", extra={"error": type(exc).__name__})
        await asyncio.sleep(settings.signal_sweep_interval_s)


__all__ = ["router", "signal_sweep", "sweep_once"]
