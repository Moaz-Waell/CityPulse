"""Live Tracking Handler: ``/ws/emergency/{id}/track`` (SAD Table 3.5 / 4.6, architecture §19.8).

Order after first-frame auth: load the alert hash → ``4404`` if missing → ``4403`` if the caller is
not its reporter → final? one ``status`` frame + close ``4000`` : ``ready {status, last_seq}`` and
the socket joins the hub (it then receives the alert's ``citizen`` frames, e.g. ``status`` and
``call.incoming``).

Inbound: ``gps`` (per-socket 2 s throttle, server clock), ``gps_batch`` (≤ 50, never throttled) →
:class:`~emergency.domain.tracking.TrackStore` (one ``MULTI``; GPS never writes the alert hash);
``ack {seq}`` after every 5th stored point; a point for a final alert is not stored and the socket
gets ``status`` + ``4000``. App ``call.*`` frames → ``CallSignalling.citizen_frame`` (P4-03 checks
the sender). Coordinates, SDP and ICE candidates are never logged.
"""

from __future__ import annotations

import logging
import time
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, WebSocket

from emergency.api.ws_auth import (
    CLOSE_FORBIDDEN,
    CLOSE_NOT_FOUND,
    CLOSE_TRY_AGAIN,
    authenticate,
    close,
)
from emergency.api.ws_hub import TRACK, WsHub, log_closed, serve
from emergency.config import Settings
from emergency.domain.dispatch import CLOSE_ALERT_FINAL, status_frame
from emergency.domain.frames import (
    CallFrame,
    GpsBatchFrame,
    GpsFrame,
    InboundFrame,
    parse_track,
)
from emergency.domain.ports import AlertStore, CallSignalling, RealtimeUnavailable
from emergency.domain.tracking import (
    AckCounter,
    GpsThrottle,
    TrackStore,
    trail_point,
)

log = logging.getLogger(__name__)

router = APIRouter()


@router.websocket("/ws/emergency/{alert_id}/track")
async def track_socket(websocket: WebSocket, alert_id: str) -> None:
    state = websocket.app.state
    settings: Settings = state.settings
    principal = await authenticate(websocket, settings, channel=TRACK, alert_id=alert_id)
    if principal is None:
        return
    store: AlertStore = state.alert_store
    tracks: TrackStore = state.track_store
    hub: WsHub = state.ws_hub

    try:
        alert = await store.get(str(UUID(alert_id)))
        last_seq = await tracks.last_seq(alert_id) if alert is not None else 0
    except ValueError:  # not a UUID, or an unreadable hash
        alert = None
        last_seq = 0
    except RealtimeUnavailable:
        await close(websocket, CLOSE_TRY_AGAIN, channel=TRACK, alert_id=alert_id)
        return
    if alert is None:
        await close(websocket, CLOSE_NOT_FOUND, channel=TRACK, alert_id=alert_id)
        return
    if alert.reporter_id != str(principal.sub):
        await close(websocket, CLOSE_FORBIDDEN, channel=TRACK, alert_id=alert_id)
        return

    user_id = str(principal.sub)
    conn = hub.connection(websocket, channel=TRACK, user_id=user_id, alert_id=alert_id)
    if alert.is_final:
        conn.offer_frame(status_frame(alert.status, alert.closed_at or datetime.now(UTC)))
        conn.request_close(CLOSE_ALERT_FINAL)
    else:
        conn.offer_frame({"type": "ready", "status": alert.status.value, "last_seq": last_seq})
        hub.add(conn)
    log.info("ws connected", extra={"channel": TRACK, "emergency_id": alert_id})

    throttle = GpsThrottle(settings.gps_min_interval_s)
    acks = AckCounter()

    async def on_frame(frame: InboundFrame) -> None:
        if isinstance(frame, CallFrame):
            signalling: CallSignalling = state.call_signalling
            await signalling.citizen_frame(alert_id, user_id, frame.frame)
            return
        if isinstance(frame, GpsFrame):
            if not throttle.accept(time.monotonic()):
                conn.frames_dropped += 1
                return
            points = [frame.point]
        elif isinstance(frame, GpsBatchFrame):
            points = list(frame.points)
        else:
            return
        try:
            result = await tracks.append(alert_id, [trail_point(p) for p in points])
        except RealtimeUnavailable:
            return  # nothing stored, no ack: the app keeps the points and resends
        if result.stored:
            seq = acks.add(points)
            if seq is not None:
                conn.offer_frame({"type": "ack", "seq": seq})
        elif result.busy:
            return
        elif result.status is None:
            conn.request_close(CLOSE_NOT_FOUND)
        else:
            conn.offer_frame(status_frame(result.status, result.closed_at or datetime.now(UTC)))
            conn.request_close(CLOSE_ALERT_FINAL)

    try:
        await serve(
            conn,
            parse_track,
            on_frame,
            ping_interval_s=settings.ws_ping_interval_s,
            max_frame_bytes=settings.ws_max_frame_bytes,
        )
    finally:
        hub.remove(conn)
        log_closed(conn)


__all__ = ["router"]
