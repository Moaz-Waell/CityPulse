"""Workflow Controller (SAD Table 3.4 / 4.4, tag ``Workflow``).

P3-01 built ``GET /tickets`` (triage queue and civic map, FR-09). P5-01 adds triage, reject,
assign / reassign, the crew's work orders, status actions and the geofenced completion (FR-10),
with the check order of architecture.md §20.3 (the first failure answers).
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from citypulse_common.auth import Principal, require_roles
from citypulse_common.problems import problem_responses
from civic.api.deps import (
    caller_of,
    get_assignment_service,
    get_ticket_reads,
    get_work_order_service,
)
from civic.api.schemas.intake import TicketDetailOut
from civic.api.schemas.workflow import (
    AssignmentIn,
    CompletionIn,
    RejectIn,
    StatusActionIn,
    TicketListItem,
    TicketPage,
    TriageIn,
    WorkOrderItem,
    WorkOrderOut,
    WorkOrderPage,
)
from civic.domain.access import DISPATCHER, MANAGER, WORKER
from civic.domain.assignment_service import AssignmentService
from civic.domain.geo import LatLng as DomainLatLng
from civic.domain.ticket_reads import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    TicketFilter,
    TicketReadService,
    parse_bbox,
)
from civic.domain.ticket_state_machine import Action
from civic.domain.tickets import TicketStatus
from civic.domain.work_orders import CompletionPhoto, WorkOrderService

router = APIRouter(tags=["Workflow"])

Staff = Annotated[Principal, Depends(require_roles(DISPATCHER, MANAGER))]
Crew = Annotated[Principal, Depends(require_roles(WORKER))]
Reads = Annotated[TicketReadService, Depends(get_ticket_reads)]
Assignments = Annotated[AssignmentService, Depends(get_assignment_service)]
WorkOrders = Annotated[WorkOrderService, Depends(get_work_order_service)]


@router.get(
    "/tickets",
    summary="Tickets for the triage queue and the civic map, newest first",
    response_model=TicketPage,
    responses=problem_responses(401, 403, 422),
)
async def list_tickets(
    _: Staff,
    reads: Reads,
    status: Annotated[
        list[TicketStatus] | None, Query(description="Repeatable: ?status=A&status=B")
    ] = None,
    zone_id: Annotated[int | None, Query(ge=1)] = None,
    category_id: Annotated[int | None, Query(ge=1)] = None,
    bbox: Annotated[
        str | None,
        Query(description="min_lng,min_lat,max_lng,max_lat", examples=["31.2,30.0,31.3,30.1"]),
    ] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
    cursor: Annotated[str | None, Query(description="next_cursor of the previous page")] = None,
) -> TicketPage:
    """DISPATCHER, MANAGER. Filters combine with AND. A bad `bbox` or `cursor` → 422
    `VALIDATION_FAILED`."""
    filters = TicketFilter(
        statuses=tuple(dict.fromkeys(status or ())),
        zone_id=zone_id,
        category_id=category_id,
        bbox=None if bbox is None else parse_bbox(bbox),
    )
    page = await reads.list(filters, limit=limit, cursor=cursor)
    return TicketPage(
        items=[TicketListItem.of(t) for t in page.items], next_cursor=page.next_cursor
    )


# ---------------------------------------------------------------- P5-01 staff actions
@router.post(
    "/tickets/{ticket_id}/triage",
    summary="Triage a new ticket: set its severity (SUBMITTED → TRIAGED)",
    response_model=TicketDetailOut,
    responses=problem_responses(401, 403, 404, 409, 422),
)
async def triage(
    ticket_id: UUID, body: TriageIn, principal: Staff, service: Assignments
) -> TicketDetailOut:
    """DISPATCHER, MANAGER. `note` is trimmed (≤ 500, empty → null) and kept as the history
    reason. Unknown ticket → 404 `TICKET_NOT_FOUND`; not SUBMITTED → 409
    `TICKET_INVALID_TRANSITION` with `current_status`."""
    detail = await service.triage(caller_of(principal), ticket_id, body.severity, body.note)
    return TicketDetailOut.of(detail)


@router.post(
    "/tickets/{ticket_id}/reject",
    summary="Reject a ticket (SUBMITTED or TRIAGED → REJECTED)",
    response_model=TicketDetailOut,
    responses=problem_responses(401, 403, 404, 409, 422),
)
async def reject(
    ticket_id: UUID, body: RejectIn, principal: Staff, service: Assignments
) -> TicketDetailOut:
    """DISPATCHER, MANAGER. `reason` 1 to 500 characters after trimming (else 422). Every
    subscriber gets the `TICKET_REJECTED` push after the commit."""
    detail = await service.reject(caller_of(principal), ticket_id, body.reason)
    return TicketDetailOut.of(detail)


@router.post(
    "/tickets/{ticket_id}/assignments",
    summary="Assign a crew, or reassign an ASSIGNED ticket to another crew",
    status_code=status.HTTP_201_CREATED,
    response_model=WorkOrderOut,
    responses=problem_responses(401, 403, 404, 409, 422),
)
async def assign(
    ticket_id: UUID, body: AssignmentIn, principal: Staff, service: Assignments
) -> WorkOrderOut:
    """DISPATCHER, MANAGER. Unknown or inactive crew → 422 `CREW_INACTIVE`; unknown ticket →
    404 `TICKET_NOT_FOUND`. SUBMITTED / TRIAGED / REOPENED → new ACTIVE work order, ticket
    ASSIGNED. ASSIGNED with another crew → reassign (old work order CANCELLED, ticket stays
    ASSIGNED). Same crew, EN_ROUTE or IN_PROGRESS → 409 `ACTIVE_WORK_ORDER_EXISTS`; any other
    state → 409 `TICKET_INVALID_TRANSITION`. The crew members get `WORK_ORDER_ASSIGNED`."""
    view = await service.assign(caller_of(principal), ticket_id, body.crew_id)
    return WorkOrderOut.of(view)


# ---------------------------------------------------------------- P5-01 crew actions
@router.get(
    "/work-orders/mine",
    summary="The caller's crews' active work orders, nearest first when a position is given",
    response_model=WorkOrderPage,
    responses=problem_responses(401, 403, 422),
)
async def my_work_orders(
    principal: Crew,
    service: WorkOrders,
    lat: Annotated[float | None, Query(ge=-90, le=90)] = None,
    lng: Annotated[float | None, Query(ge=-180, le=180)] = None,
) -> WorkOrderPage:
    """WORKER. Send `lat` and `lng` together (one alone → 422): items are then ordered by
    distance and carry `distance_m` (0.1 m); without them, by `assigned_at` with `distance_m:
    null`. At most 100 items, no cursor."""
    items = await service.mine(caller_of(principal), lat, lng)
    return WorkOrderPage(items=[WorkOrderItem.of_item(i) for i in items])


@router.post(
    "/work-orders/{work_order_id}/status",
    summary="Start travel (ASSIGNED → EN_ROUTE) or start work (EN_ROUTE → IN_PROGRESS)",
    response_model=WorkOrderOut,
    responses=problem_responses(401, 403, 409, 422),
)
async def change_status(
    work_order_id: UUID, body: StatusActionIn, principal: Crew, service: WorkOrders
) -> WorkOrderOut:
    """WORKER in the work order's crew (else, or unknown id → 403 `NOT_ASSIGNED_CREW`). Work
    order not ACTIVE or ticket not in the action's from-state → 409
    `TICKET_INVALID_TRANSITION` with `current_status`."""
    view = await service.change_status(caller_of(principal), work_order_id, Action(body.action))
    return WorkOrderOut.of(view)


@router.post(
    "/work-orders/{work_order_id}/completion",
    summary="Complete the work with a live photo taken at the site (IN_PROGRESS → RESOLVED)",
    response_model=WorkOrderOut,
    responses=problem_responses(401, 403, 409, 422),
)
async def complete(
    work_order_id: UUID, body: CompletionIn, principal: Crew, service: WorkOrders
) -> WorkOrderOut:
    """WORKER in the work order's crew (403 `NOT_ASSIGNED_CREW`). Then: ACTIVE + IN_PROGRESS
    (409); `media_key` = `uploads/{your sub}/{uuid}.jpg` (malformed → 422, someone else's →
    403 `MEDIA_KEY_NOT_OWNED`); `captured_at` more than 60 s ahead → 422 `VALIDATION_FAILED`;
    older than 10 min → 422 `PHOTO_TOO_OLD`; more than 50 m from the ticket → 422
    `OUTSIDE_GEOFENCE` with `distance_m`; key already used → 422 (`media_key`). The reporter
    gets `TICKET_RESOLVED`, upvoters `TICKET_UPDATED`."""
    where = body.capture_location
    photo = CompletionPhoto(
        media_key=body.media_key,
        location=DomainLatLng(lat=where.lat, lng=where.lng),
        accuracy_m=where.accuracy_m,
        captured_at=body.captured_at,
    )
    view = await service.complete(caller_of(principal), work_order_id, photo)
    return WorkOrderOut.of(view)
