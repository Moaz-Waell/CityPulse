"""Emergency lifecycle (SAD Table 1.4, architecture.md §19.5). Pure: ``apply`` → :class:`Change`.

=============  ===================================  =====================================
Action         From → to                            Who
=============  ===================================  =====================================
ACKNOWLEDGE    RECEIVED → ACKNOWLEDGED              DISPATCHER (becomes the handler)
DISPATCH       ACKNOWLEDGED → DISPATCHED            handler only
ON_SCENE       DISPATCHED → ON_SCENE                handler only
CLOSE          ON_SCENE → CLOSED                    handler only
FALSE_ALARM    RECEIVED | ACKNOWLEDGED → FALSE_A.   RECEIVED: any dispatcher; ACK.: handler
CANCEL         RECEIVED | ACKNOWLEDGED → CANCELLED  the reporter
=============  ===================================  =====================================

Roles are enforced by the API (``require_roles``); this module enforces handler/owner rules.
A final transition (CLOSED, CANCELLED, FALSE_ALARM) emits ``STATUS_CHANGED``, then the active
call's ``CALL_STATUS`` (if any), then ``ALERT_CLOSED``; its messages are the call ones first and
``alert.updated`` + citizen ``status`` + ``close_citizen: 4000`` last.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any, ClassVar

from emergency.domain import call_state, dispatch, events
from emergency.domain.alerts import (
    Alert,
    AlertStatus,
    Branch,
    EmergencyError,
    Priority,
    default_priority,
    sub_type_fits,
)
from emergency.domain.events import ActorRole
from emergency.domain.ports import Change

MAX_TEXT = 500


class Action(StrEnum):
    ACKNOWLEDGE = "ACKNOWLEDGE"
    DISPATCH = "DISPATCH"
    ON_SCENE = "ON_SCENE"
    CLOSE = "CLOSE"
    FALSE_ALARM = "FALSE_ALARM"
    CANCEL = "CANCEL"


#: action → (allowed from-states, to-state)
TRANSITIONS: dict[Action, tuple[frozenset[AlertStatus], AlertStatus]] = {
    Action.ACKNOWLEDGE: (frozenset({AlertStatus.RECEIVED}), AlertStatus.ACKNOWLEDGED),
    Action.DISPATCH: (frozenset({AlertStatus.ACKNOWLEDGED}), AlertStatus.DISPATCHED),
    Action.ON_SCENE: (frozenset({AlertStatus.DISPATCHED}), AlertStatus.ON_SCENE),
    Action.CLOSE: (frozenset({AlertStatus.ON_SCENE}), AlertStatus.CLOSED),
    Action.FALSE_ALARM: (
        frozenset({AlertStatus.RECEIVED, AlertStatus.ACKNOWLEDGED}),
        AlertStatus.FALSE_ALARM,
    ),
    Action.CANCEL: (
        frozenset({AlertStatus.RECEIVED, AlertStatus.ACKNOWLEDGED}),
        AlertStatus.CANCELLED,
    ),
}

_TIMESTAMP: dict[AlertStatus, str] = {
    AlertStatus.ACKNOWLEDGED: "acknowledged_at",
    AlertStatus.DISPATCHED: "dispatched_at",
    AlertStatus.ON_SCENE: "on_scene_at",
    AlertStatus.CLOSED: "closed_at",
    AlertStatus.CANCELLED: "closed_at",
    AlertStatus.FALSE_ALARM: "closed_at",
}


# ------------------------------------------------------------------ errors (SAD Table 4.10)
class InvalidTransition(EmergencyError):  # noqa: N818 - name fixed by the P4-01 task (§19 kernel contract)
    code: ClassVar[str] = "EMERGENCY_INVALID_TRANSITION"
    status: ClassVar[int] = 409

    def __init__(self, current_status: AlertStatus, action: Action) -> None:
        super().__init__(
            f"Action {action.value} is not allowed when the alert is {current_status.value}."
        )
        self.current_status = current_status

    def extras(self) -> dict[str, Any]:
        return {"current_status": self.current_status.value}


class AlreadyHandledByOther(EmergencyError):  # noqa: N818 - name fixed by the P4-01 task (§19 kernel contract)
    code: ClassVar[str] = "ALREADY_HANDLED_BY_OTHER"
    status: ClassVar[int] = 409


class NotHandler(EmergencyError):  # noqa: N818 - name fixed by the P4-01 task (§19 kernel contract)
    code: ClassVar[str] = "NOT_HANDLER"
    status: ClassVar[int] = 403


class NotAlertOwner(EmergencyError):  # noqa: N818 - name fixed by the P4-01 task (§19 kernel contract)
    code: ClassVar[str] = "NOT_ALERT_OWNER"
    status: ClassVar[int] = 403


class InvalidInput(EmergencyError):  # noqa: N818 - name fixed by the P4-01 task (§19 kernel contract)
    """A business-rule failure on one body field (``422 VALIDATION_FAILED`` + ``errors[]``)."""

    code: ClassVar[str] = "VALIDATION_FAILED"
    status: ClassVar[int] = 422

    def __init__(self, field: str, reason: str, message: str) -> None:
        super().__init__(message)
        self.field = field
        self.reason = reason

    def extras(self) -> dict[str, Any]:
        return {"errors": [{"field": self.field, "code": self.reason, "message": self.detail}]}


# ------------------------------------------------------------------ input
@dataclass(frozen=True, slots=True)
class ActionInput:
    """Request bodies of §19.5 (only the fields the action reads are looked at)."""

    branch: Branch | None = None
    sub_type: str | None = None
    priority: Priority | None = None
    note: str | None = None
    reason: str | None = None


def _check_text(field: str, value: str | None, *, required: bool) -> str | None:
    if value is None or not value.strip():
        if required:
            raise InvalidInput(field, "REQUIRED", f"'{field}' is required (1 to {MAX_TEXT} chars).")
        return None
    if len(value) > MAX_TEXT:
        raise InvalidInput(field, "TOO_LONG", f"'{field}' must be at most {MAX_TEXT} chars.")
    return value


def _classification(alert: Alert, body: ActionInput) -> dict[str, Any]:
    """New ``branch``/``sub_type``/``priority`` for ACKNOWLEDGE."""
    branch = body.branch or alert.branch
    if branch is Branch.UNCLASSIFIED:
        raise InvalidInput("branch", "REQUIRED", "An unclassified alert needs a branch.")
    if body.sub_type is not None:
        if not sub_type_fits(branch, body.sub_type):
            raise InvalidInput(
                "sub_type", "BRANCH_MISMATCH", "The sub-type does not belong to the branch."
            )
        sub_type: str | None = body.sub_type
    else:
        # keep the old sub-type only while it still fits the branch
        sub_type = alert.sub_type if sub_type_fits(branch, alert.sub_type) else None
    if body.priority is not None:
        priority = body.priority
    elif (branch, sub_type) != (alert.branch, alert.sub_type):
        priority = default_priority(branch, sub_type)
    else:
        priority = alert.priority
    return {"branch": branch, "sub_type": sub_type, "priority": priority}


def apply(
    alert: Alert,
    action: Action,
    actor_id: str,
    actor_role: ActorRole,
    body: ActionInput,
    now: datetime,
) -> Change:
    """The change for ``action`` by ``actor_id``. Raises a domain error if not allowed."""
    allowed_from, to_status = TRANSITIONS[action]

    # --- who / from which state (owner first: a stranger learns nothing about the state)
    if action is Action.CANCEL and actor_id != alert.reporter_id:
        raise NotAlertOwner("Only the reporter can cancel this alert.")
    if alert.status not in allowed_from:
        if (
            action is Action.ACKNOWLEDGE
            and alert.handled_by is not None
            and alert.handled_by != actor_id
        ):
            raise AlreadyHandledByOther("Another dispatcher is handling this alert.")
        raise InvalidTransition(alert.status, action)
    needs_handler = action in {Action.DISPATCH, Action.ON_SCENE, Action.CLOSE} or (
        action is Action.FALSE_ALARM and alert.status is AlertStatus.ACKNOWLEDGED
    )
    if needs_handler and alert.handled_by != actor_id:
        raise NotHandler("Only the dispatcher handling this alert can do this.")

    # --- body
    note = reason = None
    fields: dict[str, Any] = {"status": to_status, _TIMESTAMP[to_status]: now}
    if action is Action.ACKNOWLEDGE:
        fields.update(_classification(alert, body))
        fields["handled_by"] = actor_id
    elif action in {Action.DISPATCH, Action.ON_SCENE, Action.CLOSE}:
        note = _check_text("note", body.note, required=False)
    elif action is Action.FALSE_ALARM:
        reason = _check_text("reason", body.reason, required=True)
        if alert.status is AlertStatus.RECEIVED:
            fields["handled_by"] = actor_id
    else:  # CANCEL
        reason = _check_text("reason", body.reason, required=False)

    status_event = events.status_changed(
        alert.status, to_status, actor_id, actor_role, note=note, reason=reason
    )
    change = Change(fields=fields, events=(status_event,))
    final = to_status in {AlertStatus.CLOSED, AlertStatus.CANCELLED, AlertStatus.FALSE_ALARM}
    if final:
        change = change.then(call_state.end_for_final(alert, now)).then(
            Change(events=(events.alert_closed(to_status),), final=True)
        )
    after = change.applied_to(alert)
    return change.then(Change(messages=(dispatch.alert_updated(after, status_at=now),)))


__all__ = [
    "MAX_TEXT",
    "TRANSITIONS",
    "Action",
    "ActionInput",
    "AlreadyHandledByOther",
    "InvalidInput",
    "InvalidTransition",
    "NotAlertOwner",
    "NotHandler",
    "apply",
]
