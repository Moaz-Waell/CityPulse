"""Composition root of the Emergency service: builds the FastAPI app and wires adapters into ports.

Run with ``uvicorn emergency.main:app``. OpenAPI 3.1 at ``/api/emergency/openapi.json``.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI

from citypulse_common.auth import jwks_lifespan
from citypulse_common.logging import configure_logging
from citypulse_common.problems import install_problem_handlers
from citypulse_common.tracing import TraceMiddleware
from emergency import __version__
from emergency.api import health
from emergency.config import Settings, get_settings

API_PREFIX = "/api/emergency"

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


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the Emergency API application."""
    settings = settings or get_settings()
    configure_logging(settings.service_name, settings.log_level)

    app = FastAPI(
        title="CityPulse Emergency API",
        version=__version__,
        openapi_url=f"{API_PREFIX}/openapi.json",
        docs_url=f"{API_PREFIX}/docs",
        redoc_url=None,
        openapi_tags=OPENAPI_TAGS,
        lifespan=jwks_lifespan(),  # cached JWKS from Identity (ADR-008, P1-03)
    )
    install_problem_handlers(app)
    app.add_middleware(TraceMiddleware)
    app.include_router(health.router)
    return app


app = create_app()
