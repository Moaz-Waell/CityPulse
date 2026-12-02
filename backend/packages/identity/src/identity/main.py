"""Composition root of the Identity service: builds the FastAPI app and wires adapters into ports.

Run with ``uvicorn identity.main:app``. OpenAPI 3.1 at ``/api/identity/openapi.json``.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI

from citypulse_common.logging import configure_logging
from citypulse_common.problems import install_problem_handlers
from citypulse_common.tracing import TraceMiddleware
from identity import __version__
from identity.api import health
from identity.config import Settings, get_settings

API_PREFIX = "/api/identity"

# One tag per L3 controller (SAD Table 3.6, CLAUDE.md §4.1).
OPENAPI_TAGS: list[dict[str, Any]] = [
    {
        "name": "Onboarding",
        "description": (
            "Onboarding Controller (SAD Table 3.6): sign-up, OTP request + verify, kyc-private "
            "upload URLs, KYC submission and status (FR-01, FR-02)."
        ),
    },
    {
        "name": "Address",
        "description": ("Address Controller (SAD Table 3.6): home pin + manual details (FR-01)."),
    },
    {
        "name": "Session",
        "description": (
            "Session Controller (SAD Table 3.6): login, refresh, logout, JWKS public keys "
            "(ADR-008)."
        ),
    },
    {
        "name": "Profile",
        "description": (
            "Profile Controller (SAD Table 3.6): profile, FCM device tokens, staff accounts and "
            "roles."
        ),
    },
]


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the Identity API application."""
    settings = settings or get_settings()
    configure_logging(settings.service_name, settings.log_level)

    app = FastAPI(
        title="CityPulse Identity API",
        version=__version__,
        openapi_url=f"{API_PREFIX}/openapi.json",
        docs_url=f"{API_PREFIX}/docs",
        redoc_url=None,
        openapi_tags=OPENAPI_TAGS,
    )
    install_problem_handlers(app)
    app.add_middleware(TraceMiddleware)
    app.include_router(health.router)
    return app


app = create_app()
