"""Composition root of the Emergency service: builds the FastAPI app and wires adapters into ports.

Run with ``uvicorn emergency.main:app``. OpenAPI 3.1 at ``/api/emergency/openapi.json``.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AsyncExitStack, asynccontextmanager
from typing import Any

from fastapi import FastAPI
from redis.asyncio import Redis

from citypulse_common.auth import KeySource, jwks_lifespan, set_key_source
from citypulse_common.logging import configure_logging
from citypulse_common.problems import install_problem_handlers
from citypulse_common.tracing import TraceMiddleware
from emergency import __version__
from emergency.adapters.audio_signer import PresignAudioSigner
from emergency.adapters.history_reader import SqlHistoryReader
from emergency.adapters.realtime.alert_store import RedisAlertStore, RedisDispatchBus
from emergency.adapters.realtime.pubsub import listen_dispatch
from emergency.adapters.realtime.redis_client import RealtimeRedis, create_redis
from emergency.adapters.realtime.signal import RedisSignalStore
from emergency.adapters.realtime.tracking import RedisTrackStore
from emergency.adapters.voice_fake import FakeVoice
from emergency.api import call, console_ws, health, lifecycle, sos, track_ws
from emergency.api.deps import (
    LIFECYCLE_SERVICE_ATTR,
    SOS_SERVICE_ATTR,
    emergency_error_handler,
)
from emergency.api.ws_hub import WsHub
from emergency.config import Settings, get_settings
from emergency.domain.alerts import EmergencyError
from emergency.domain.call_service import CallService, VoiceMode, parse_ice_servers
from emergency.domain.intake import AudioSigner, SosService
from emergency.domain.lifecycle import LifecycleService
from emergency.domain.ports import HistoryReader, NullCallSignalling

API_PREFIX = "/api/emergency"

log = logging.getLogger(__name__)

#: Long-running tasks started by the lifespan and cancelled on shutdown. Each receives the app
#: (read ``app.state.*``). Later Phase 4 tasks append **one line each** (P4-02 signal sweep,
#: P4-03 call timer); nothing else in this module changes for them.
BACKGROUND_TASKS: list[Callable[[FastAPI], Awaitable[None]]] = []


async def dispatch_listener(app: FastAPI) -> None:
    """P4-02: the ``emergency:dispatch`` subscriber feeding the WebSocket hub (§19.7)."""
    hub: WsHub = app.state.ws_hub
    await listen_dispatch(app.state.settings, hub.deliver, on_up=hub.feed_up, on_down=hub.feed_lost)


BACKGROUND_TASKS.append(dispatch_listener)  # P4-02
BACKGROUND_TASKS.append(console_ws.signal_sweep)  # P4-02
BACKGROUND_TASKS.append(call.call_deadlines)  # P4-03

# One tag per L3 controller (SAD Table 3.5, CLAUDE.md §4.1).
OPENAPI_TAGS: list[dict[str, Any]] = [
    {
        "name": "SOS Intake",
        "description": (
            "SOS Intake Handler (SAD Table 3.5): POST /sos, idempotent, receipt < 500 ms, panic-"
            "audio upload URL (FR-06)."
        ),
    },
    {
        "name": "Lifecycle",
        "description": (
            "Lifecycle Controller (SAD Table 3.5): acknowledge, classify, dispatch, on scene, "
            "close, false alarm, cancel, history (FR-06, FR-08)."
        ),
    },
    {
        "name": "Call",
        "description": (
            "Call Controller (SAD Table 3.5, ADR-011): dispatcher-initiated in-app WebRTC call, "
            "signalling over the emergency WebSockets (FR-13)."
        ),
    },
]


async def _run_background(app: FastAPI, task: Callable[[FastAPI], Awaitable[None]]) -> None:
    """Run one background task; a crash is logged (name only) and never stops the service."""
    try:
        await task(app)
    except asyncio.CancelledError:
        raise
    except Exception:
        log.exception("background task failed", extra={"task": getattr(task, "__name__", "?")})


def install_realtime(app: FastAPI, settings: Settings, redis: Redis) -> RealtimeRedis:
    """Attach the realtime adapters to ``app.state`` (lifespan and tests).

    ``app.state``: ``settings``, ``realtime`` (:class:`RealtimeRedis`, shared memo),
    ``alert_store``, ``dispatch_bus``, ``call_signalling`` (P4-03 replaces the null one).
    """
    realtime = RealtimeRedis(redis, memo_s=settings.redis_down_memo_s)
    app.state.settings = settings
    app.state.realtime = realtime
    app.state.alert_store = RedisAlertStore(realtime)
    app.state.dispatch_bus = RedisDispatchBus(realtime)
    app.state.call_signalling = NullCallSignalling()
    return realtime


def install_websockets(app: FastAPI, realtime: RealtimeRedis) -> None:
    """P4-02: ``app.state.ws_hub``, ``track_store``, ``signal_store`` (WebSocket handlers)."""
    app.state.ws_hub = WsHub(lambda: app.state.call_signalling)
    app.state.track_store = RedisTrackStore(realtime)
    app.state.signal_store = RedisSignalStore(realtime)


def install_services(
    app: FastAPI,
    store: RedisAlertStore,
    history: HistoryReader,
    signer: AudioSigner,
    *,
    voice_fake: bool = False,
) -> None:
    """P4-01 Part B use cases (``app.state.sos_service``, ``app.state.lifecycle_service``).
    ``voice_fake``: final actions send only ``call.updated`` for an ended call (P4-06)."""
    setattr(app.state, SOS_SERVICE_ATTR, SosService(store, signer))
    lifecycle_service = LifecycleService(store, history, signer, voice_fake=voice_fake)
    setattr(app.state, LIFECYCLE_SERVICE_ATTR, lifecycle_service)


def install_calls(app: FastAPI, settings: Settings, ice_servers: list[dict[str, Any]]) -> None:
    """P4-03: the FR-13 :class:`CallService` as ``call_service`` and ``call_signalling``."""
    mode = VoiceMode(settings.voice_provider.value)
    service = CallService(
        app.state.alert_store,
        app.state.dispatch_bus,
        mode=mode,
        ice_servers=ice_servers,
        delivery_timeout_s=settings.call_delivery_timeout_s,
        ring_timeout_s=settings.call_ring_timeout_s,
        fake_voice=FakeVoice() if mode is VoiceMode.FAKE else None,
    )
    setattr(app.state, call.CALL_SERVICE_ATTR, service)
    app.state.call_signalling = service


def create_app(
    settings: Settings | None = None,
    *,
    redis: Redis | None = None,
    keys: KeySource | None = None,
    history: HistoryReader | None = None,
    signer: AudioSigner | None = None,
) -> FastAPI:
    """Build the Emergency API application.

    No side effects here: the Redis client is created in the lifespan, lazily (no ``PING``), so
    the service starts and answers ``503`` while Redis is down (AC6), and the OpenAPI export needs
    no secrets. Tests pass ``redis`` (not closed by the app) and ``keys`` (skips the JWKS fetch),
    and may pass ``history`` / ``signer``. The PostgreSQL engine is created on the first history
    read, never at startup.
    """
    settings = settings or get_settings()
    configure_logging(settings.service_name, settings.log_level)
    ice_servers = parse_ice_servers(settings.webrtc_ice_servers)  # P4-03: fail fast at startup

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        client = redis if redis is not None else create_redis(settings)
        realtime = install_realtime(app, settings, client)
        install_websockets(app, realtime)  # P4-02
        reader = history or SqlHistoryReader(settings.database_url)
        install_services(
            app,
            app.state.alert_store,
            reader,
            signer or PresignAudioSigner(settings),
            voice_fake=settings.voice_provider.value == VoiceMode.FAKE.value,  # P4-06
        )
        install_calls(app, settings, ice_servers)  # P4-03
        async with AsyncExitStack() as stack:
            if keys is not None:
                set_key_source(app, keys)
            else:
                # cached JWKS from Identity (ADR-008, P1-03)
                await stack.enter_async_context(jwks_lifespan()(app))
            tasks = [asyncio.create_task(_run_background(app, t)) for t in BACKGROUND_TASKS]
            try:
                yield
            finally:
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
                if redis is None:
                    await realtime.aclose()
                if history is None and isinstance(reader, SqlHistoryReader):
                    await reader.aclose()

    app = FastAPI(
        title="CityPulse Emergency API",
        version=__version__,
        openapi_url=f"{API_PREFIX}/openapi.json",
        docs_url=f"{API_PREFIX}/docs",
        redoc_url=None,
        openapi_tags=OPENAPI_TAGS,
        lifespan=lifespan,
    )
    install_problem_handlers(app)
    app.add_exception_handler(EmergencyError, emergency_error_handler)
    app.add_middleware(TraceMiddleware)
    app.include_router(health.router)
    app.include_router(sos.router, prefix=API_PREFIX)  # P4-01: before lifecycle (static paths)
    app.include_router(lifecycle.router, prefix=API_PREFIX)  # P4-01
    app.include_router(call.router, prefix=API_PREFIX)  # P4-03: POST /{id}/call
    app.include_router(track_ws.router)  # P4-02: /ws/emergency/{id}/track
    app.include_router(console_ws.router)  # P4-02: /ws/emergency/console
    return app


app = create_app()
