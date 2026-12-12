"""Request-scoped access to the civic use cases, the caller, and the domain-error mapping.

``civic.main`` wires the use cases into ``app.state`` (attribute names below); no adapter is
imported here. Domain refusals (:class:`civic.domain.access.CivicError`) become problem+json via
:func:`civic_error_handler`.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import Depends, Request
from fastapi.responses import JSONResponse

from citypulse_common.auth import Principal, require_kyc_verified, require_roles
from citypulse_common.problems import FieldError, ProblemException, problem_response
from civic.domain import access
from civic.domain.access import (
    CITIZEN,
    Caller,
    CivicError,
    ConflictError,
    ForbiddenError,
    InvalidInputError,
    NotFoundError,
    UnavailableError,
)
from civic.domain.admin_config import AdminConfigService
from civic.domain.analytics import AnalyticsService
from civic.domain.assignment_service import AssignmentService
from civic.domain.categories import CategoryService, ZoneReader
from civic.domain.feedback_service import FeedbackService
from civic.domain.intake_service import IntakeService, ReceiptQueryService
from civic.domain.media_rules import MediaUploadService
from civic.domain.ticket_reads import TicketReadService
from civic.domain.work_orders import CrewReader, WorkOrderService

CATEGORY_SERVICE_ATTR = "civic_categories"
ZONE_READER_ATTR = "civic_zones"
INTAKE_SERVICE_ATTR = "civic_intake"
RECEIPT_SERVICE_ATTR = "civic_receipts"
TICKET_READS_ATTR = "civic_ticket_reads"
MEDIA_SERVICE_ATTR = "civic_media"
ASSIGNMENT_SERVICE_ATTR = "civic_assignments"  # P5-01
WORK_ORDER_SERVICE_ATTR = "civic_work_orders"  # P5-01
CREW_READER_ATTR = "civic_crews"  # P5-01
FEEDBACK_SERVICE_ATTR = "civic_feedback"  # P5-02
ADMIN_CONFIG_ATTR = "civic_admin_config"  # P6-01
ANALYTICS_ATTR = "civic_analytics"  # P6-01

TITLES = {
    access.AUTH_ROLE_FORBIDDEN: "Not allowed for your role",
    access.KYC_REQUIRED: "Identity verification required",
    access.NOT_TICKET_REPORTER: "Only the reporter can do this",
    access.NOT_ASSIGNED_CREW: "Your crew is not assigned to this ticket",
    access.MEDIA_KEY_NOT_OWNED: "Photo does not belong to you",
    access.VALIDATION_FAILED: "Request validation failed",
    access.IDEMPOTENCY_KEY_REUSED: "Idempotency key already used",
    access.INTAKE_UNAVAILABLE: "Reporting is temporarily unavailable",
    access.SERVICE_UNAVAILABLE: "Service temporarily unavailable",
    access.RECEIPT_NOT_FOUND: "Receipt not found",
    access.TICKET_NOT_FOUND: "Ticket not found",
    access.NOT_FOUND: "Not found",
    access.TICKET_INVALID_TRANSITION: "Not possible in the ticket's current status",
    access.ACTIVE_WORK_ORDER_EXISTS: "The ticket already has an active work order",
    access.CREW_INACTIVE: "Crew not available",
    access.OUTSIDE_GEOFENCE: "Photo taken outside the work site",
    access.PHOTO_TOO_OLD: "Photo is too old",
    access.DISPUTE_EXISTS: "A dispute already exists",
    access.DISPUTE_ALREADY_DECIDED: "Dispute already decided",
    access.CODE_ALREADY_EXISTS: "Code already in use",  # P6-01
    access.INVALID_GEOMETRY: "Invalid zone boundary",  # P6-01
}


# ---------------------------------------------------------------- services
def _not_ready() -> ProblemException:
    return ProblemException(
        code=access.SERVICE_UNAVAILABLE,
        status=503,
        title="Service starting",
        detail="The civic service is not ready yet.",
        retryable=True,
        headers={"Retry-After": "5"},
    )


def _get(request: Request, attr: str) -> Any:
    service = getattr(request.app.state, attr, None)
    if service is None:  # app built without its lifespan (e.g. the OpenAPI export)
        raise _not_ready()
    return service


def get_category_service(request: Request) -> CategoryService:
    service: CategoryService = _get(request, CATEGORY_SERVICE_ATTR)
    return service


def get_zone_reader(request: Request) -> ZoneReader:
    service: ZoneReader = _get(request, ZONE_READER_ATTR)
    return service


def get_intake_service(request: Request) -> IntakeService:
    service: IntakeService = _get(request, INTAKE_SERVICE_ATTR)
    return service


def get_receipt_service(request: Request) -> ReceiptQueryService:
    service: ReceiptQueryService = _get(request, RECEIPT_SERVICE_ATTR)
    return service


def get_ticket_reads(request: Request) -> TicketReadService:
    service: TicketReadService = _get(request, TICKET_READS_ATTR)
    return service


def get_media_service(request: Request) -> MediaUploadService:
    service: MediaUploadService = _get(request, MEDIA_SERVICE_ATTR)
    return service


def get_assignment_service(request: Request) -> AssignmentService:
    service: AssignmentService = _get(request, ASSIGNMENT_SERVICE_ATTR)
    return service


def get_work_order_service(request: Request) -> WorkOrderService:
    service: WorkOrderService = _get(request, WORK_ORDER_SERVICE_ATTR)
    return service


def get_crew_reader(request: Request) -> CrewReader:
    service: CrewReader = _get(request, CREW_READER_ATTR)
    return service


def get_feedback_service(request: Request) -> FeedbackService:
    service: FeedbackService = _get(request, FEEDBACK_SERVICE_ATTR)
    return service


def get_admin_config(request: Request) -> AdminConfigService:  # P6-01
    service: AdminConfigService = _get(request, ADMIN_CONFIG_ATTR)
    return service


def get_analytics(request: Request) -> AnalyticsService:  # P6-01
    service: AnalyticsService = _get(request, ANALYTICS_ATTR)
    return service


# ---------------------------------------------------------------- caller
def caller_of(principal: Principal) -> Caller:
    return Caller(sub=principal.sub, role=principal.role, kyc_status=principal.kyc_status)


_citizen = require_roles(CITIZEN)


async def verified_citizen(principal: Annotated[Principal, Depends(_citizen)]) -> Principal:
    """CITIZEN (else 403 ``AUTH_ROLE_FORBIDDEN``) with ``kyc_status = VERIFIED`` (else 403
    ``KYC_REQUIRED``)."""
    return await require_kyc_verified(principal)


# ---------------------------------------------------------------- errors
def _status(exc: CivicError) -> int:
    if isinstance(exc, ForbiddenError):
        return 403
    if isinstance(exc, NotFoundError):
        return 404
    if isinstance(exc, ConflictError):
        return 409
    if isinstance(exc, InvalidInputError):
        return 422
    if isinstance(exc, UnavailableError):
        return 503
    return 400  # pragma: no cover - every CivicError is one of the above


async def civic_error_handler(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, CivicError):  # pragma: no cover - registration guarantees the type
        raise exc
    headers: dict[str, str] = {}
    errors = None
    if isinstance(exc, UnavailableError):
        headers["Retry-After"] = str(exc.retry_after_s)
    if isinstance(exc, InvalidInputError):
        reason = "INVALID" if exc.code == access.VALIDATION_FAILED else exc.code
        errors = [FieldError(field=exc.field, code=reason, message=exc.detail)]
    return problem_response(
        request,
        code=exc.code,
        status=_status(exc),
        title=TITLES.get(exc.code),
        detail=exc.detail,
        retryable=isinstance(exc, UnavailableError),
        headers=headers,
        errors=errors,
        **exc.extensions,
    )
