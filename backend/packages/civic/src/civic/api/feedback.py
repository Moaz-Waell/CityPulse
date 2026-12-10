"""Feedback Controller (SAD Table 3.4 / 4.4, tag ``Feedback``; FR-11, FR-12).

Confirm + rate, dispute with a fresh photo, the managers' dispute list and decision, in the check
order of architecture.md §20.4 (the first failure answers; ranges are checked after 404/403).
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from citypulse_common.auth import Principal, require_roles
from citypulse_common.problems import problem_responses
from civic.api.deps import caller_of, get_feedback_service
from civic.api.schemas.feedback import (
    ConfirmationIn,
    DecisionIn,
    DisputeIn,
    DisputeItem,
    DisputeOut,
    DisputePage,
)
from civic.api.schemas.intake import TicketDetailOut
from civic.domain.access import CITIZEN, MANAGER
from civic.domain.feedback_service import DisputeStatus, FeedbackService
from civic.domain.ticket_reads import DEFAULT_LIMIT, MAX_LIMIT

router = APIRouter(tags=["Feedback"])

Citizen = Annotated[Principal, Depends(require_roles(CITIZEN))]
Manager = Annotated[Principal, Depends(require_roles(MANAGER))]
Feedback = Annotated[FeedbackService, Depends(get_feedback_service)]


@router.post(
    "/tickets/{ticket_id}/confirmation",
    summary="Confirm the repair and rate speed and quality (RESOLVED → CLOSED_VERIFIED)",
    status_code=status.HTTP_201_CREATED,
    response_model=TicketDetailOut,
    responses=problem_responses(401, 403, 404, 409, 422),
)
async def confirm(
    ticket_id: UUID, body: ConfirmationIn, principal: Citizen, service: Feedback
) -> TicketDetailOut:
    """CITIZEN, the reporter. Ticket not visible to you → 404 `TICKET_NOT_FOUND`; visible but you
    are not the reporter → 403 `NOT_TICKET_REPORTER`; ratings 1 to 5 and `comment` ≤ 500 (422);
    not RESOLVED, or the repair is already rated → 409 `TICKET_INVALID_TRANSITION` with
    `current_status`. The upvoters get `TICKET_UPDATED`. Answers with your ticket detail."""
    detail = await service.confirm(
        caller_of(principal),
        ticket_id,
        speed_rating=body.speed_rating,
        quality_rating=body.quality_rating,
        comment=body.comment,
    )
    return TicketDetailOut.of(detail)


@router.post(
    "/tickets/{ticket_id}/disputes",
    summary="Dispute the repair with a fresh photo (RESOLVED → DISPUTED_ESCALATED)",
    status_code=status.HTTP_201_CREATED,
    response_model=DisputeOut,
    responses=problem_responses(401, 403, 404, 409, 422),
)
async def dispute(
    ticket_id: UUID, body: DisputeIn, principal: Citizen, service: Feedback
) -> DisputeOut:
    """CITIZEN, the reporter (404 / 403 as for the confirmation). `reason` 1 to 500 after
    trimming (422); `media_key` malformed → 422, someone else's → 403 `MEDIA_KEY_NOT_OWNED`;
    the repair already disputed → 409 `DISPUTE_EXISTS` (checked before the status); not RESOLVED
    → 409 `TICKET_INVALID_TRANSITION`; key already used → 422 (`media_key`). No push: managers
    see the console's dispute badge."""
    result = await service.dispute(
        caller_of(principal), ticket_id, reason=body.reason, media_key=body.media_key
    )
    return DisputeOut.of(result)


@router.get(
    "/disputes",
    summary="Disputes with before, after and dispute photos, newest first",
    response_model=DisputePage,
    responses=problem_responses(401, 403, 422),
)
async def list_disputes(
    _: Manager,
    service: Feedback,
    status: Annotated[DisputeStatus, Query()] = DisputeStatus.OPEN,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
    cursor: Annotated[str | None, Query(description="next_cursor of the previous page")] = None,
) -> DisputePage:
    """MANAGER. `before` = the ticket's INITIAL photos, `after` = the resolving work order's
    COMPLETION photo, `dispute` = the dispute photo; each a presigned GET (15 min). A bad
    `cursor` → 422 `VALIDATION_FAILED`."""
    page = await service.list_disputes(status, limit=limit, cursor=cursor)
    return DisputePage(
        items=[DisputeItem.of_item(i) for i in page.items], next_cursor=page.next_cursor
    )


@router.post(
    "/disputes/{dispute_id}/decision",
    summary="Decide a dispute: accept (→ REOPENED) or reject (→ CLOSED_BY_MANAGER)",
    response_model=DisputeOut,
    responses=problem_responses(401, 403, 404, 409, 422),
)
async def decide(
    dispute_id: UUID, body: DecisionIn, principal: Manager, service: Feedback
) -> DisputeOut:
    """MANAGER. Unknown dispute → 404 `NOT_FOUND`; `reason` 1 to 500 after trimming (422);
    already decided → 409 `DISPUTE_ALREADY_DECIDED`; ticket not DISPUTED_ESCALATED → 409
    `TICKET_INVALID_TRANSITION`. The reporter gets `DISPUTE_DECIDED`, upvoters
    `TICKET_UPDATED`."""
    result = await service.decide(caller_of(principal), dispute_id, body.decision, body.reason)
    return DisputeOut.of(result)
