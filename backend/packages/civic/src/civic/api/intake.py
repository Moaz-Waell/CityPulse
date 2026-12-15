"""Intake Controller (SAD Table 3.4 / 4.4, tag ``Intake``): nearby pre-check, queued report or
upvote (202 + receipt), receipts, my tickets, one ticket (FR-03, FR-05, FR-11, ASR-05).

Route order matters: ``/tickets/nearby`` and ``/tickets/mine`` are declared before
``/tickets/{ticket_id}``.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query

from citypulse_common.auth import Principal, current_principal, require_roles
from citypulse_common.problems import problem_responses
from civic.api.deps import (
    caller_of,
    get_intake_service,
    get_receipt_service,
    get_ticket_reads,
    verified_citizen,
)
from civic.api.schemas.intake import (
    MyTicketItem,
    MyTicketPage,
    NearbyMatchOut,
    NearbyOut,
    QueuedOut,
    ReceiptOut,
    TicketDetailOut,
    TicketSubmissionIn,
)
from civic.domain.access import CITIZEN
from civic.domain.intake_service import IntakeService, ReceiptQueryService
from civic.domain.ticket_reads import DEFAULT_LIMIT, MAX_LIMIT, TicketReadService

router = APIRouter(tags=["Intake"])

API_PREFIX = "/api/civic"

VerifiedCitizen = Annotated[Principal, Depends(verified_citizen)]
Citizen = Annotated[Principal, Depends(require_roles(CITIZEN))]
AnyRole = Annotated[Principal, Depends(current_principal)]
Intake = Annotated[IntakeService, Depends(get_intake_service)]
Receipts = Annotated[ReceiptQueryService, Depends(get_receipt_service)]
Reads = Annotated[TicketReadService, Depends(get_ticket_reads)]
Limit = Annotated[int, Query(ge=1, le=MAX_LIMIT)]


@router.get(
    "/tickets/nearby",
    summary="Closest open ticket of a category within 30 m (FR-05 pre-check)",
    response_model=NearbyOut,
    responses=problem_responses(401, 403, 422),
)
async def nearby(
    _: VerifiedCitizen,
    reads: Reads,
    lat: Annotated[float, Query(ge=-90, le=90, examples=[30.0444])],
    lng: Annotated[float, Query(ge=-180, le=180, examples=[31.2357])],
    category_id: Annotated[int, Query(ge=1, examples=[1])],
) -> NearbyOut:
    """CITIZEN with `kyc_status = VERIFIED` (else 403 `KYC_REQUIRED`). `{match: null}` when no
    open ticket of the category is within 30 m. Outside Egypt or an unknown/inactive
    `category_id` → 422 `VALIDATION_FAILED`. `photo_url` is a presigned GET (15 min)."""
    match = await reads.nearby(lat, lng, category_id)
    return NearbyOut(match=None if match is None else NearbyMatchOut.of(match))


@router.post(
    "/tickets",
    status_code=202,
    summary="Queue a new report or an upvote (FR-03, FR-05, ASR-05)",
    response_model=QueuedOut,
    responses=problem_responses(401, 403, 422, 503),
)
async def submit(
    body: TicketSubmissionIn,
    principal: VerifiedCitizen,
    intake: Intake,
    idempotency_key: Annotated[
        UUID,
        Header(
            alias="Idempotency-Key",
            description="UUID; the same key + body within 24 h returns the first receipt.",
        ),
    ],
) -> QueuedOut:
    """CITIZEN with `kyc_status = VERIFIED`. Report: `category_id` + 1-3 `media_keys`; upvote:
    `upvote_ticket_id` + 0-3. Errors: 403 `KYC_REQUIRED`, 403 `MEDIA_KEY_NOT_OWNED`,
    422 `VALIDATION_FAILED`, 422 `IDEMPOTENCY_KEY_REUSED`, 503 `INTAKE_UNAVAILABLE`
    (retryable, `Retry-After: 5`). Poll the receipt for the result."""
    queued = await intake.submit(caller_of(principal), body.to_domain(), idempotency_key)
    return QueuedOut(
        receipt_id=queued.receipt_id,
        status="QUEUED",
        poll=f"{API_PREFIX}/receipts/{queued.receipt_id}",
    )


@router.get(
    "/receipts/{receipt_id}",
    summary="Result of a queued submission",
    response_model=ReceiptOut,
    responses=problem_responses(401, 403, 404, 422, 503),
)
async def receipt(receipt_id: UUID, principal: Citizen, receipts: Receipts) -> ReceiptOut:
    """CITIZEN (owner). `QUEUED` → `ACCEPTED` | `MERGED` (with `ticket_id`) | `FAILED` (with
    `failure_code`). Not yours, unknown or older than 24 h → 404 `RECEIPT_NOT_FOUND`."""
    return ReceiptOut.of(await receipts.get(caller_of(principal), receipt_id))


@router.get(
    "/tickets/mine",
    summary="Tickets I reported or upvoted, newest first",
    response_model=MyTicketPage,
    responses=problem_responses(401, 403, 422),
)
async def mine(
    principal: Citizen,
    reads: Reads,
    limit: Limit = DEFAULT_LIMIT,
    cursor: Annotated[str | None, Query(description="next_cursor of the previous page")] = None,
) -> MyTicketPage:
    """CITIZEN. `source` = `REPORTER` or `UPVOTE`. A bad cursor → 422 `VALIDATION_FAILED`."""
    page = await reads.mine(caller_of(principal), limit=limit, cursor=cursor)
    return MyTicketPage(
        items=[MyTicketItem.of(t) for t in page.items], next_cursor=page.next_cursor
    )


@router.get(
    "/tickets/{ticket_id}",
    summary="One ticket with its status history and photos",
    response_model=TicketDetailOut,
    responses=problem_responses(401, 403, 404, 422),
)
async def ticket(ticket_id: UUID, principal: AnyRole, reads: Reads) -> TicketDetailOut:
    """CITIZEN (only tickets they reported or upvoted), DISPATCHER, MANAGER (all), WORKER
    (tickets with a work order of their crew). Otherwise 404 `TICKET_NOT_FOUND`. Photos are
    presigned GETs (15 min); `history` is ordered by `changed_at`."""
    return TicketDetailOut.of(await reads.detail(caller_of(principal), ticket_id))
