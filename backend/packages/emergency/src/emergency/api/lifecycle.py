"""Lifecycle Controller (SAD Table 3.5 / 4.5, tag ``Lifecycle``): dispatcher actions, citizen
cancel, live and archived reads (FR-06, FR-08).

Route order matters: ``/mine/active``, ``/active`` and ``/history`` come before ``/{id}``.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query, Response

from citypulse_common.problems import problem_responses
from emergency.api.deps import AlertId, Citizen, Dispatcher, Lifecycle, Supervisor
from emergency.api.schemas.lifecycle import (
    AcknowledgeIn,
    ActiveAlertOut,
    AlertDetailOut,
    AlertPageOut,
    AlertViewOut,
    CancelIn,
    FalseAlarmIn,
    MineActiveOut,
    NoteIn,
)
from emergency.domain.alerts import AlertStatus, Branch
from emergency.domain.emergency_state_machine import Action, ActionInput
from emergency.domain.intake import track_url
from emergency.domain.lifecycle import DEFAULT_LIMIT, MAX_LIMIT, HistoryFilter

router = APIRouter(tags=["Lifecycle"])

ACTION_ERRORS = problem_responses(401, 403, 404, 409, 422, 503)


# ------------------------------------------------------------------ reads
@router.get(
    "/mine/active",
    summary="My active alert (re-attach after an app restart)",
    response_model=MineActiveOut,
    responses={204: {"description": "No active alert"}, **problem_responses(401, 403, 503)},
)
async def mine_active(principal: Citizen, lifecycle: Lifecycle) -> MineActiveOut | Response:
    """CITIZEN. `200 {alert, track_url}` or `204` when there is no active alert."""
    view = await lifecycle.mine_active(str(principal.sub))
    if view is None:
        return Response(status_code=204)
    return MineActiveOut(alert=AlertViewOut.of(view), track_url=track_url(view.id))


@router.get(
    "/active",
    summary="Every active alert, newest first (console start and reconnect)",
    response_model=list[ActiveAlertOut],
    responses=problem_responses(401, 403, 503),
)
async def active(_: Dispatcher, lifecycle: Lifecycle) -> list[ActiveAlertOut]:
    """DISPATCHER. From Redis: `last_position` is the newest trail point, `signal_lost` from the
    alert, `call` = the current call or `null`. Then follow `/ws/emergency/console`."""
    return [ActiveAlertOut.of(item) for item in await lifecycle.active()]


@router.get(
    "/history",
    summary="Archived alerts, newest first (History Reader)",
    response_model=AlertPageOut,
    responses=problem_responses(401, 403, 422),
)
async def history(
    _: Supervisor,
    lifecycle: Lifecycle,
    since: Annotated[
        datetime | None, Query(alias="from", description="Default: `to` minus 7 days")
    ] = None,
    until: Annotated[datetime | None, Query(alias="to", description="Default: now")] = None,
    branch: Branch | None = None,
    status: AlertStatus | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
    cursor: Annotated[str | None, Query(description="`next_cursor` of the previous page")] = None,
) -> AlertPageOut:
    """DISPATCHER, MANAGER. `created_at` window of at most 90 days. A bad cursor or window →
    422 `VALIDATION_FAILED`. From PostgreSQL (the archive may lag a second)."""
    page = await lifecycle.search(
        HistoryFilter(
            since=since, until=until, branch=branch, status=status, limit=limit, cursor=cursor
        )
    )
    return AlertPageOut.of(page)


@router.get(
    "/{id}",
    summary="One alert with its status history, calls and audio",
    response_model=AlertDetailOut,
    responses=problem_responses(401, 403, 404, 422, 503),
)
async def detail(id: AlertId, _: Supervisor, lifecycle: Lifecycle) -> AlertDetailOut:
    """DISPATCHER, MANAGER. `alert` from Redis while live, else PostgreSQL; `history` and `calls`
    from PostgreSQL; `audio_url` = presigned GET (15 min) or `null`. Unknown → 404."""
    return AlertDetailOut.of(await lifecycle.detail(id))


# ------------------------------------------------------------------ actions
async def _act(
    lifecycle: Lifecycle, actor: str, action: Action, id: str, body: ActionInput
) -> AlertViewOut:
    return AlertViewOut.of(await lifecycle.act(actor, action, id, body))


@router.post(
    "/{id}/acknowledge",
    summary="Acknowledge (and classify) a new alert",
    response_model=AlertViewOut,
    responses=ACTION_ERRORS,
)
async def acknowledge(
    id: AlertId, principal: Dispatcher, lifecycle: Lifecycle, body: AcknowledgeIn | None = None
) -> AlertViewOut:
    """DISPATCHER; becomes the handler. RECEIVED → ACKNOWLEDGED. An UNCLASSIFIED alert needs a
    `branch` (422). 409 `ALREADY_HANDLED_BY_OTHER` / `EMERGENCY_INVALID_TRANSITION`."""
    action_input = (body or AcknowledgeIn()).to_domain()
    return await _act(lifecycle, str(principal.sub), Action.ACKNOWLEDGE, id, action_input)


@router.post(
    "/{id}/dispatch",
    summary="Help is on the way",
    response_model=AlertViewOut,
    responses=ACTION_ERRORS,
)
async def dispatch(
    id: AlertId, principal: Dispatcher, lifecycle: Lifecycle, body: NoteIn | None = None
) -> AlertViewOut:
    """DISPATCHER, handler only (403 `NOT_HANDLER`). ACKNOWLEDGED → DISPATCHED."""
    action_input = (body or NoteIn()).to_domain()
    return await _act(lifecycle, str(principal.sub), Action.DISPATCH, id, action_input)


@router.post(
    "/{id}/on-scene",
    summary="Responders reached the scene",
    response_model=AlertViewOut,
    responses=ACTION_ERRORS,
)
async def on_scene(
    id: AlertId, principal: Dispatcher, lifecycle: Lifecycle, body: NoteIn | None = None
) -> AlertViewOut:
    """DISPATCHER, handler only (403 `NOT_HANDLER`). DISPATCHED → ON_SCENE."""
    action_input = (body or NoteIn()).to_domain()
    return await _act(lifecycle, str(principal.sub), Action.ON_SCENE, id, action_input)


@router.post(
    "/{id}/close",
    summary="Close the alert",
    response_model=AlertViewOut,
    responses=ACTION_ERRORS,
)
async def close(
    id: AlertId, principal: Dispatcher, lifecycle: Lifecycle, body: NoteIn | None = None
) -> AlertViewOut:
    """DISPATCHER, handler only (403 `NOT_HANDLER`). ON_SCENE → CLOSED (final: tracking stops)."""
    action_input = (body or NoteIn()).to_domain()
    return await _act(lifecycle, str(principal.sub), Action.CLOSE, id, action_input)


@router.post(
    "/{id}/false-alarm",
    summary="Mark the alert as a false alarm",
    response_model=AlertViewOut,
    responses=ACTION_ERRORS,
)
async def false_alarm(
    id: AlertId, principal: Dispatcher, lifecycle: Lifecycle, body: FalseAlarmIn
) -> AlertViewOut:
    """DISPATCHER. RECEIVED (any dispatcher, who becomes the handler) or ACKNOWLEDGED (handler
    only) → FALSE_ALARM. `reason` required, 1 to 500 chars (else 422)."""
    return await _act(lifecycle, str(principal.sub), Action.FALSE_ALARM, id, body.to_domain())


@router.post(
    "/{id}/cancel",
    summary="Cancel my SOS before dispatch",
    response_model=AlertViewOut,
    responses=ACTION_ERRORS,
)
async def cancel(
    id: AlertId, principal: Citizen, lifecycle: Lifecycle, body: CancelIn | None = None
) -> AlertViewOut:
    """CITIZEN, reporter only (403 `NOT_ALERT_OWNER`). RECEIVED or ACKNOWLEDGED → CANCELLED,
    else 409 `EMERGENCY_INVALID_TRANSITION`."""
    action_input = (body or CancelIn()).to_domain()
    return await _act(lifecycle, str(principal.sub), Action.CANCEL, id, action_input)
