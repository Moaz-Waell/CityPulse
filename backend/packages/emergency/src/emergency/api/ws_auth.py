"""First-frame authentication of both emergency WebSockets (D6-5, SAD Tables 4.6/4.7, §19.8).

Accept, then wait at most ``WS_AUTH_TIMEOUT_S`` (5 s) for ``{"type":"auth","token":"…"}``:

* nothing in time → close ``4408``;
* any other first frame, or a token that fails ``verify_access_token`` (invalid, expired) →
  ``4401``;
* a first frame over 16 KB → ``1009``;
* the token-signing keys are not loaded yet (Identity unreachable since startup) → ``1013``
  (try again later), not ``4401``: the token may well be good.

The token is never read from the URL and never logged.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from typing import Any

from fastapi import WebSocket

from citypulse_common.auth import AuthError, Principal, get_key_source, verify_access_token
from emergency.config import Settings
from emergency.domain.frames import parse_auth

log = logging.getLogger(__name__)

CLOSE_AUTH_INVALID = 4401
CLOSE_FORBIDDEN = 4403
CLOSE_NOT_FOUND = 4404
CLOSE_AUTH_TIMEOUT = 4408
CLOSE_TOO_BIG = 1009
CLOSE_TRY_AGAIN = 1013

#: Roles allowed on ``/ws/emergency/console`` (SAD Table 4.7).
CONSOLE_ROLES = frozenset({"DISPATCHER", "MANAGER"})


async def close(ws: WebSocket, code: int, *, channel: str, alert_id: str | None = None) -> None:
    """Close before the socket loop started (auth / access checks) and log the line."""
    with contextlib.suppress(Exception):
        await ws.close(code)
    log.info(
        "ws closed",
        extra={"channel": channel, "emergency_id": alert_id, "close_code": code, "frames_in": 1},
    )


async def authenticate(
    ws: WebSocket, settings: Settings, *, channel: str, alert_id: str | None = None
) -> Principal | None:
    """Accept and authenticate; ``None`` means the socket is already closed."""
    await ws.accept()
    try:
        message: Any = await asyncio.wait_for(ws.receive(), settings.ws_auth_timeout_s)
    except TimeoutError:
        await close(ws, CLOSE_AUTH_TIMEOUT, channel=channel, alert_id=alert_id)
        return None
    except Exception:
        return None
    if message.get("type") == "websocket.disconnect":
        return None
    text = message.get("text")
    if not isinstance(text, str):
        await close(ws, CLOSE_AUTH_INVALID, channel=channel, alert_id=alert_id)
        return None
    if len(text.encode("utf-8")) > settings.ws_max_frame_bytes:
        await close(ws, CLOSE_TOO_BIG, channel=channel, alert_id=alert_id)
        return None
    frame = parse_auth(text)
    keys = get_key_source(ws.app)
    if frame is None:
        await close(ws, CLOSE_AUTH_INVALID, channel=channel, alert_id=alert_id)
        return None
    if keys is None:
        await close(ws, CLOSE_TRY_AGAIN, channel=channel, alert_id=alert_id)
        return None
    try:
        return await verify_access_token(frame.token, keys)
    except AuthError as error:
        code = CLOSE_TRY_AGAIN if error.status == 503 else CLOSE_AUTH_INVALID
        await close(ws, code, channel=channel, alert_id=alert_id)
        return None


__all__ = [
    "CLOSE_AUTH_INVALID",
    "CLOSE_AUTH_TIMEOUT",
    "CLOSE_FORBIDDEN",
    "CLOSE_NOT_FOUND",
    "CLOSE_TOO_BIG",
    "CLOSE_TRY_AGAIN",
    "CONSOLE_ROLES",
    "authenticate",
    "close",
]
