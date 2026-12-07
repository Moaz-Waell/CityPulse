"""Workflow Controller (SAD Table 3.4 / 4.4, tag ``Workflow``).

P3-01 builds only ``GET /tickets`` (triage queue and civic map, FR-09); P5-01 adds the actions.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from citypulse_common.auth import Principal, require_roles
from citypulse_common.problems import problem_responses
from civic.api.deps import get_ticket_reads
from civic.api.schemas.workflow import TicketListItem, TicketPage
from civic.domain.access import DISPATCHER, MANAGER
from civic.domain.ticket_reads import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    TicketFilter,
    TicketReadService,
    parse_bbox,
)
from civic.domain.tickets import TicketStatus

router = APIRouter(tags=["Workflow"])

Staff = Annotated[Principal, Depends(require_roles(DISPATCHER, MANAGER))]
Reads = Annotated[TicketReadService, Depends(get_ticket_reads)]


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
