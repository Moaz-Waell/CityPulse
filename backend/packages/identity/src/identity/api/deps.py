"""Request-scoped access to the use cases wired by ``identity.main`` (no adapters imported here)."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from citypulse_common.problems import ProblemException
from identity.domain.session import SessionService

SESSION_SERVICE_ATTR = "session_service"


def get_session_service(request: Request) -> SessionService:
    service: SessionService | None = getattr(request.app.state, SESSION_SERVICE_ATTR, None)
    if service is None:  # app built without its lifespan (e.g. OpenAPI export)
        raise ProblemException(
            code="SERVICE_UNAVAILABLE",
            status=503,
            title="Service starting",
            detail="The identity service is not ready yet.",
            retryable=True,
        )
    return service


Sessions = Annotated[SessionService, Depends(get_session_service)]
