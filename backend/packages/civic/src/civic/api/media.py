"""Media Controller (SAD Table 3.4 / 4.4, tag ``Media``): presigned upload URLs, signed locally
(FR-04, FR-10, FR-12, ADR-005, D5-1). Never logs a URL."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from citypulse_common.auth import Principal, require_roles
from citypulse_common.problems import problem_responses
from civic.api.deps import caller_of, get_media_service
from civic.api.schemas.media import UploadItem, UploadUrlsRequest, UploadUrlsResponse
from civic.domain.access import CITIZEN, WORKER
from civic.domain.media_rules import MediaUploadService

router = APIRouter(tags=["Media"])

Uploader = Annotated[Principal, Depends(require_roles(CITIZEN, WORKER))]
Media = Annotated[MediaUploadService, Depends(get_media_service)]


@router.post(
    "/media/upload-urls",
    summary="Presigned PUT URLs for 1-3 photos (report, dispute or completion)",
    response_model=UploadUrlsResponse,
    responses=problem_responses(401, 403, 422),
)
async def upload_urls(
    body: UploadUrlsRequest, principal: Uploader, media: Media
) -> UploadUrlsResponse:
    """`INITIAL`: CITIZEN with `kyc_status = VERIFIED` (403 `KYC_REQUIRED`). `DISPUTE`: the
    ticket's reporter (403 `NOT_TICKET_REPORTER`). `COMPLETION`: a WORKER of the crew holding
    the ticket's ACTIVE work order (403 `NOT_ASSIGNED_CREW`). Another role for the type → 403
    `AUTH_ROLE_FORBIDDEN`. `ticket_id` is required for DISPUTE/COMPLETION (422). Keys are
    `uploads/{sub}/{uuid}.jpg`; PUT each photo (JPEG, at most `max_bytes`) with exactly
    `headers` and no Authorization header before the URL expires (15 min)."""
    urls = await media.upload_urls(
        caller_of(principal), body.media_type, body.count, body.ticket_id
    )
    return UploadUrlsResponse(items=[UploadItem.of(u) for u in urls])
