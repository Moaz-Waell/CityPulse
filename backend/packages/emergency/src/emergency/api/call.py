"""Call Controller (SAD Table 3.5 / 4.5, tag ``Call``, ADR-011): ``POST /{id}/call`` and the 1 s
call-deadline background task (FR-13, architecture.md §19.8).

The signalling itself runs on the WebSockets (P4-02 transport); :class:`CallService` is installed
as ``app.state.call_signalling`` and ``app.state.call_service`` by ``emergency.main``.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Annotated, Any

from fastapi import APIRouter, Depends, FastAPI, Request
from pydantic import BaseModel, Field

from citypulse_common.problems import ProblemException, problem_responses
from emergency.api.deps import AlertId, Dispatcher
from emergency.domain.call_service import CallService, CallStarted

log = logging.getLogger(__name__)

router = APIRouter(tags=["Call"])

CALL_SERVICE_ATTR = "call_service"
#: How often the deadline task runs (§19.8 "every 1 s").
TICK_INTERVAL_S = 1.0
#: A failing tick is logged at most this often.
TICK_ERROR_LOG_EVERY_S = 60.0


class CallStartedOut(BaseModel):
    call_id: str = Field(description="Id of the new call (UUID); every `call.*` frame carries it.")
    status: str = Field(description="Always `QUEUED`.", examples=["QUEUED"])
    ice_servers: list[dict[str, Any]] = Field(
        description="`RTCPeerConnection` `iceServers` (`WEBRTC_ICE_SERVERS`).",
        examples=[[{"urls": "stun:stun.l.google.com:19302"}]],
    )

    @classmethod
    def of(cls, started: CallStarted) -> CallStartedOut:
        return cls(
            call_id=started.call_id, status=started.status.value, ice_servers=started.ice_servers
        )


def get_call_service(request: Request) -> CallService:
    service = getattr(request.app.state, CALL_SERVICE_ATTR, None)
    if not isinstance(service, CallService):  # app built without its lifespan
        raise ProblemException(
            code="SERVICE_UNAVAILABLE",
            status=503,
            title="Service starting",
            detail="The emergency service is not ready yet.",
            retryable=True,
            headers={"Retry-After": "5"},
        )
    return service


Calls = Annotated[CallService, Depends(get_call_service)]


@router.post(
    "/{id}/call",
    status_code=202,
    summary="Start an in-app voice call with the reporter (FR-13, ADR-011)",
    response_model=CallStartedOut,
    responses=problem_responses(401, 403, 404, 409, 422, 503),
)
async def start_call(id: AlertId, principal: Dispatcher, calls: Calls) -> CallStartedOut:
    """DISPATCHER. Unknown alert → 404 `EMERGENCY_NOT_FOUND`; final → 409 `ALERT_FINAL`; a call
    QUEUED/RINGING/IN_PROGRESS → 409 `CALL_IN_PROGRESS`. Then send `call.offer` on
    `/ws/emergency/console`; the status arrives as `call.updated` frames."""
    return CallStartedOut.of(await calls.request(id, str(principal.sub)))


async def call_deadlines(app: FastAPI) -> None:
    """Background task: :meth:`CallService.tick` every second, forever (errors rate-limited)."""
    last_logged: float | None = None
    while True:
        try:
            service: CallService = getattr(app.state, CALL_SERVICE_ATTR)
            await service.tick()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            now = time.monotonic()
            if last_logged is None or now - last_logged >= TICK_ERROR_LOG_EVERY_S:
                last_logged = now
                log.warning("call tick failed", extra={"error": type(exc).__name__})
        await asyncio.sleep(TICK_INTERVAL_S)


__all__ = ["CALL_SERVICE_ATTR", "CallStartedOut", "call_deadlines", "router"]
