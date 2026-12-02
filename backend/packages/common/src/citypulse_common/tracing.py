"""Request tracing: one trace id per request (SAD Table 4.1 "Tracing").

The gateway sets ``X-Request-ID`` when the client did not. :class:`TraceMiddleware` reads it (or
generates one), stores it in a context variable and in ``scope["state"]["trace_id"]``, and echoes
it as the ``X-Trace-ID`` response header. Problem bodies and log lines use the same value.

The middleware is pure ASGI (not ``BaseHTTPMiddleware``) so it also covers WebSocket scopes and
leaves the id in ``scope["state"]`` for the 500 handler, which runs outside user middleware.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Awaitable, Callable, MutableMapping
from contextvars import ContextVar
from typing import Any

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]

REQUEST_ID_HEADER = "x-request-id"
TRACE_ID_HEADER = "x-trace-id"

# Accept only a safe, bounded id from the outside; anything else is replaced (no log injection).
_VALID_TRACE_ID = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")

_trace_id: ContextVar[str | None] = ContextVar("citypulse_trace_id", default=None)


def new_trace_id() -> str:
    """Return a fresh random trace id (32 hex chars)."""
    return uuid.uuid4().hex


def get_trace_id() -> str | None:
    """Return the trace id of the current request/task, if any."""
    return _trace_id.get()


def set_trace_id(trace_id: str | None) -> None:
    """Set the trace id for the current context (used by workers for stream messages)."""
    _trace_id.set(trace_id)


def sanitize_trace_id(value: str | None) -> str:
    """Return ``value`` if it is a safe trace id, else a newly generated one."""
    if value and _VALID_TRACE_ID.fullmatch(value):
        return value
    return new_trace_id()


def trace_id_from_scope(scope: Scope) -> str | None:
    """Read the trace id stored by :class:`TraceMiddleware` in the ASGI scope."""
    state = scope.get("state")
    if isinstance(state, MutableMapping):
        value = state.get("trace_id")
        if isinstance(value, str):
            return value
    return None


def _header(scope: Scope, name: bytes) -> str | None:
    headers: list[tuple[bytes, bytes]] = scope.get("headers") or []
    for key, value in headers:
        if key.lower() == name:
            return value.decode("latin-1")
    return None


class TraceMiddleware:
    """ASGI middleware that assigns and propagates the request trace id."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        trace_id = sanitize_trace_id(_header(scope, REQUEST_ID_HEADER.encode()))
        state = scope.setdefault("state", {})
        state["trace_id"] = trace_id
        token = _trace_id.set(trace_id)

        async def send_with_trace(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                if not any(k.lower() == TRACE_ID_HEADER.encode() for k, _ in headers):
                    headers.append((TRACE_ID_HEADER.encode(), trace_id.encode("latin-1")))
                message["headers"] = headers
            await send(message)

        try:
            await self.app(scope, receive, send_with_trace)
        finally:
            _trace_id.reset(token)
