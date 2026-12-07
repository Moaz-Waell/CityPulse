"""Request-scoped access to the emergency use cases, the caller, and the domain-error mapping.

``emergency.main`` puts the use cases on ``app.state`` (attribute names below); no adapter is
imported here. Every :class:`EmergencyError` becomes problem+json (:func:`emergency_error_handler`):
``code``/``status`` from the error, ``current_status`` on ``409 EMERGENCY_INVALID_TRANSITION``,
``errors[]`` on ``422``, and ``retryable: true`` + ``Retry-After: 5`` on every ``503``.
"""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import Depends, Path, Request
from fastapi.responses import JSONResponse

from citypulse_common.auth import Principal, require_roles
from citypulse_common.problems import FieldError, ProblemException, problem_response
from emergency.domain.alerts import EmergencyError
from emergency.domain.emergency_state_machine import InvalidInput
from emergency.domain.intake import Reporter, SosService
from emergency.domain.lifecycle import LifecycleService
from emergency.domain.ports import AlertNotFound

SOS_SERVICE_ATTR = "sos_service"
LIFECYCLE_SERVICE_ATTR = "lifecycle_service"

CITIZEN = "CITIZEN"
DISPATCHER = "DISPATCHER"
MANAGER = "MANAGER"

RETRY_AFTER_S = 5

TITLES = {
    "SOS_PAYLOAD_TOO_LARGE": "SOS body too large",
    "SOS_UNAVAILABLE": "SOS service temporarily unavailable",
    "SERVICE_UNAVAILABLE": "Service temporarily unavailable",
    "IDEMPOTENCY_KEY_REUSED": "Idempotency key already used",
    "VALIDATION_FAILED": "Request validation failed",
    "EMERGENCY_NOT_FOUND": "Emergency not found",
    "EMERGENCY_INVALID_TRANSITION": "Illegal emergency state change",
    "ALREADY_HANDLED_BY_OTHER": "Another dispatcher is handling this alert",
    "NOT_HANDLER": "Only the handling dispatcher can do this",
    "NOT_ALERT_OWNER": "Only the reporter can do this",
    "ALERT_FINAL": "The alert is already closed",
    "CALL_IN_PROGRESS": "A call is already in progress",
}


# ---------------------------------------------------------------- services
def _get(request: Request, attr: str) -> Any:
    service = getattr(request.app.state, attr, None)
    if service is None:  # app built without its lifespan (e.g. the OpenAPI export)
        raise ProblemException(
            code="SERVICE_UNAVAILABLE",
            status=503,
            title="Service starting",
            detail="The emergency service is not ready yet.",
            retryable=True,
            headers={"Retry-After": str(RETRY_AFTER_S)},
        )
    return service


def get_sos_service(request: Request) -> SosService:
    service: SosService = _get(request, SOS_SERVICE_ATTR)
    return service


def get_lifecycle_service(request: Request) -> LifecycleService:
    service: LifecycleService = _get(request, LIFECYCLE_SERVICE_ATTR)
    return service


# ---------------------------------------------------------------- caller / path
def reporter_of(principal: Principal) -> Reporter:
    return Reporter(
        user_id=str(principal.sub), phone=principal.phone or None, kyc_status=principal.kyc_status
    )


def alert_id(
    id: Annotated[str, Path(description="Emergency id (UUID).", examples=["0b6e…"])],
) -> str:
    """A path ``{id}`` that is not a UUID → ``404 EMERGENCY_NOT_FOUND`` (no 422 leak, R9)."""
    try:
        return str(UUID(id))
    except ValueError:
        raise AlertNotFound("Emergency not found.") from None


AlertId = Annotated[str, Depends(alert_id)]
Citizen = Annotated[Principal, Depends(require_roles(CITIZEN))]
Dispatcher = Annotated[Principal, Depends(require_roles(DISPATCHER))]
Supervisor = Annotated[Principal, Depends(require_roles(DISPATCHER, MANAGER))]
Sos = Annotated[SosService, Depends(get_sos_service)]
Lifecycle = Annotated[LifecycleService, Depends(get_lifecycle_service)]


# ---------------------------------------------------------------- errors
async def emergency_error_handler(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, EmergencyError):  # pragma: no cover - registration guarantees it
        raise exc
    unavailable = exc.status == 503
    errors = None
    extensions: dict[str, Any] = {}
    if isinstance(exc, InvalidInput):
        errors = [FieldError(field=exc.field, code=exc.reason, message=exc.detail)]
    else:
        extensions = exc.extras()
    return problem_response(
        request,
        code=exc.code,
        status=exc.status,
        title=TITLES.get(exc.code),
        detail=exc.detail or None,
        retryable=unavailable,
        headers={"Retry-After": str(RETRY_AFTER_S)} if unavailable else None,
        errors=errors,
        **extensions,
    )
