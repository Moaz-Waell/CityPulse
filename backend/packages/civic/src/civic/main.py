"""Composition root of the Civic service: builds the FastAPI app and wires adapters into ports.

Run with ``uvicorn civic.main:app``. OpenAPI 3.1 at ``/api/civic/openapi.json``.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI

from citypulse_common.auth import jwks_lifespan
from citypulse_common.logging import configure_logging
from citypulse_common.problems import install_problem_handlers
from citypulse_common.tracing import TraceMiddleware
from civic import __version__
from civic.api import health
from civic.config import Settings, get_settings

API_PREFIX = "/api/civic"

# One tag per L3 controller (SAD Table 3.4, CLAUDE.md §4.1).
OPENAPI_TAGS: list[dict[str, Any]] = [
    {
        "name": "Intake",
        "description": (
            "Intake Controller (SAD Table 3.4): nearby check, queued report/upvote (202 + "
            "receipt), receipts (FR-03, FR-05)."
        ),
    },
    {
        "name": "Workflow",
        "description": (
            "Workflow Controller (SAD Table 3.4): triage, crew assignment, crew status, "
            "completion-photo check (FR-09, FR-10)."
        ),
    },
    {
        "name": "Feedback",
        "description": (
            "Feedback Controller (SAD Table 3.4): confirm + rate, dispute with photo, manager "
            "decision (FR-11, FR-12)."
        ),
    },
    {
        "name": "Admin & Analytics",
        "description": (
            "Admin & Analytics Controller (SAD Table 3.4): departments, categories, zones, crews; "
            "heatmap and response-time analytics (FR-14)."
        ),
    },
    {
        "name": "Media",
        "description": (
            "Media Controller (SAD Table 3.4): presigned upload/download URLs, signed locally "
            "(FR-04, ADR-005)."
        ),
    },
]


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the Civic API application."""
    settings = settings or get_settings()
    configure_logging(settings.service_name, settings.log_level)

    app = FastAPI(
        title="CityPulse Civic API",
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
