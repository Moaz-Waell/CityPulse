"""SOS Intake Handler (SAD Table 3.5 / 4.5, tag ``SOS Intake``): ``POST /sos`` (QA 5.1 receipt
< 500 ms, no PostgreSQL on the path), panic-audio upload URL and attach (FR-06, C-07).

The 10 KB limit is checked on the raw body **before** JSON parsing (§19.4 step 1) by
:class:`SizeLimitedRoute`; Nginx caps every body at 16 KB in front of it.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Coroutine
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Header, Request, Response
from fastapi.routing import APIRoute

from citypulse_common.problems import problem_responses
from emergency.api.deps import AlertId, Citizen, Sos, reporter_of
from emergency.api.schemas.sos import AudioAttachIn, AudioUploadOut, SosIn, SosReceiptOut
from emergency.config import get_settings
from emergency.domain.intake import check_payload_size

log = logging.getLogger(__name__)


def _max_body_bytes(request: Request) -> int:
    settings = getattr(request.app.state, "settings", None) or get_settings()
    limit: int = settings.sos_max_body_bytes
    return limit


class SizeLimitedRoute(APIRoute):
    """Reads the raw body first (Starlette caches it for the handler) and refuses one over
    ``SOS_MAX_BODY_BYTES`` with ``413 SOS_PAYLOAD_TOO_LARGE`` before FastAPI parses it."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def limited(request: Request) -> Response:
            if request.method == "POST":
                check_payload_size(len(await request.body()), _max_body_bytes(request))
            return await handler(request)

        return limited


router = APIRouter(tags=["SOS Intake"], route_class=SizeLimitedRoute)


@router.post(
    "/sos",
    status_code=201,
    summary="Send an SOS (receipt < 500 ms; FR-06, QA 5.1)",
    response_model=SosReceiptOut,
    responses={
        200: {"model": SosReceiptOut, "description": "An active alert exists: re-attach to it"},
        **problem_responses(401, 403, 413, 422, 503),
    },
)
async def submit_sos(
    body: SosIn,
    principal: Citizen,
    sos: Sos,
    response: Response,
    idempotency_key: Annotated[
        UUID,
        Header(
            alias="Idempotency-Key",
            description="UUID, new per SOS attempt and reused on its retries (24 h).",
        ),
    ],
) -> SosReceiptOut:
    """CITIZEN with **any** `kyc_status` (D6-3). `201` new alert, or the first `201` body again
    for the same key + body. `200` = the citizen already has an active alert (re-attach).
    Errors: 413 `SOS_PAYLOAD_TOO_LARGE` (> 10 240 bytes), 422 `VALIDATION_FAILED`,
    422 `IDEMPOTENCY_KEY_REUSED`, 503 `SOS_UNAVAILABLE` (retryable, `Retry-After: 5`) → show the
    direct-dial screen (122 Police, 123 Ambulance, 180 Fire)."""
    started = time.perf_counter()
    receipt = await sos.submit(reporter_of(principal), body.to_domain(), str(idempotency_key))
    if not receipt.created:
        response.status_code = 200
    log.info(
        "sos received",
        extra={
            "emergency_id": receipt.emergency_id,
            "branch": body.branch.value,
            "priority": receipt.priority.value,
            "outcome": receipt.outcome.value,
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
        },
    )
    return SosReceiptOut.of(receipt)


@router.post(
    "/{id}/audio-url",
    summary="Presigned upload URL for the panic audio clip (C-07)",
    response_model=AudioUploadOut,
    responses=problem_responses(401, 403, 404, 409, 422, 503),
)
async def audio_url(id: AlertId, principal: Citizen, sos: Sos) -> AudioUploadOut:
    """CITIZEN, reporter only (403 `NOT_ALERT_OWNER`). Final alert → 409 `ALERT_FINAL`.
    `PUT` the clip to `url` within 15 min with exactly `headers`, then call `POST /{id}/audio`."""
    return AudioUploadOut.of(await sos.audio_upload_url(str(principal.sub), id))


@router.post(
    "/{id}/audio",
    status_code=204,
    summary="Attach the uploaded panic audio clip (emits AUDIO_ATTACHED)",
    responses=problem_responses(401, 403, 404, 422, 503),
)
async def attach_audio(id: AlertId, body: AudioAttachIn, principal: Citizen, sos: Sos) -> Response:
    """CITIZEN, reporter only (403 `NOT_ALERT_OWNER`). `key` must be the issued key (else 422).
    Allowed on a final alert. Nobody checks the object (D7-3)."""
    await sos.attach_audio(str(principal.sub), id, body.key)
    return Response(status_code=204)
