"""Liveness endpoint ``GET /healthz`` (CLAUDE.md §5 "Health").

Served on port 8000 inside each container at the root path (not under ``/api``), so the gateway
never routes it. Compose healthchecks call it with ``curl -fsS http://localhost:8000/healthz``.
Kept out of the OpenAPI document: it is an operations endpoint, not part of the public API.
"""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel


class HealthStatus(BaseModel):
    status: str
    service: str
    version: str


def make_health_router(service: str, version: str) -> APIRouter:
    """Return a router exposing ``GET /healthz`` for ``service``."""
    router = APIRouter()
    body = HealthStatus(status="ok", service=service, version=version)

    @router.get("/healthz", include_in_schema=False)
    async def healthz() -> HealthStatus:
        return body

    return router


__all__ = ["HealthStatus", "make_health_router"]
