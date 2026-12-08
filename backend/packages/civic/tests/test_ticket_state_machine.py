"""P5-01 R1: the Ticket State Machine, every (action, state) pair (architecture.md §20.2)."""

from __future__ import annotations

import pytest

from civic.domain.access import (
    AUTH_ROLE_FORBIDDEN,
    CITIZEN,
    DISPATCHER,
    MANAGER,
    TICKET_INVALID_TRANSITION,
    WORKER,
    ConflictError,
    ForbiddenError,
)
from civic.domain.ticket_state_machine import (
    FINAL_STATUSES,
    SYSTEM,
    TRANSITIONS,
    Action,
    InvalidTransition,
    plan,
)
from civic.domain.tickets import TicketStatus as S

# The contract table of §20.2, written out independently of TRANSITIONS:
# action -> (legal from-states, to-state, a role that may do it, flags).
EXPECTED: dict[Action, tuple[set[S], S, str, tuple[bool, bool, bool]]] = {
    Action.TRIAGE: ({S.SUBMITTED}, S.TRIAGED, MANAGER, (False, False, False)),
    Action.REJECT: ({S.SUBMITTED, S.TRIAGED}, S.REJECTED, DISPATCHER, (False, True, False)),
    Action.ASSIGN: ({S.SUBMITTED, S.TRIAGED, S.REOPENED}, S.ASSIGNED, MANAGER, (False,) * 3),
    Action.START_TRAVEL: ({S.ASSIGNED}, S.EN_ROUTE, WORKER, (False, False, False)),
    Action.START_WORK: ({S.EN_ROUTE}, S.IN_PROGRESS, WORKER, (False, False, False)),
    Action.COMPLETE: ({S.IN_PROGRESS}, S.RESOLVED, WORKER, (True, False, False)),
    Action.CONFIRM: ({S.RESOLVED}, S.CLOSED_VERIFIED, CITIZEN, (False, True, False)),
    Action.DISPUTE: ({S.RESOLVED}, S.DISPUTED_ESCALATED, CITIZEN, (False, False, False)),
    Action.ACCEPT_DISPUTE: ({S.DISPUTED_ESCALATED}, S.REOPENED, MANAGER, (False, False, True)),
    Action.REJECT_DISPUTE: (
        {S.DISPUTED_ESCALATED},
        S.CLOSED_BY_MANAGER,
        MANAGER,
        (False, True, False),
    ),
    Action.AUTO_CLOSE: ({S.RESOLVED}, S.CLOSED_AUTO, SYSTEM, (False, True, False)),
}

ALLOWED_ROLES: dict[Action, set[str]] = {
    Action.TRIAGE: {DISPATCHER, MANAGER},
    Action.REJECT: {DISPATCHER, MANAGER},
    Action.ASSIGN: {DISPATCHER, MANAGER},
    Action.START_TRAVEL: {WORKER},
    Action.START_WORK: {WORKER},
    Action.COMPLETE: {WORKER},
    Action.CONFIRM: {CITIZEN},
    Action.DISPUTE: {CITIZEN},
    Action.ACCEPT_DISPUTE: {MANAGER},
    Action.REJECT_DISPUTE: {MANAGER},
    Action.AUTO_CLOSE: {SYSTEM},
}
ALL_ROLES = (CITIZEN, WORKER, DISPATCHER, MANAGER, SYSTEM)

PAIRS = [(action, state) for action in Action for state in S]


def test_table_covers_every_action_and_all_12_states() -> None:
    assert set(TRANSITIONS) == set(Action) == set(EXPECTED)
    assert len(list(Action)) == 11
    assert len(list(S)) == 12
    assert len(PAIRS) == 132


@pytest.mark.parametrize(("action", "state"), PAIRS, ids=lambda v: str(v))
def test_every_action_state_pair(action: Action, state: S) -> None:
    legal, target, role, (resolved, closed, clears) = EXPECTED[action]
    if state in legal:
        t = plan(action, state, role)
        assert (t.action, t.from_status, t.to_status) == (action, state, target)
        assert (t.sets_resolved_at, t.sets_closed_at, t.clears_resolved_at) == (
            resolved,
            closed,
            clears,
        )
    else:
        with pytest.raises(InvalidTransition) as info:
            plan(action, state, role)
        assert info.value.code == TICKET_INVALID_TRANSITION
        assert info.value.current is state
        assert info.value.extensions == {"current_status": state.value}


@pytest.mark.parametrize("action", list(Action))
@pytest.mark.parametrize("role", ALL_ROLES)
def test_roles(action: Action, role: str) -> None:
    state = next(iter(EXPECTED[action][0]))
    if role in ALLOWED_ROLES[action]:
        assert plan(action, state, role).to_status is EXPECTED[action][1]
    else:
        with pytest.raises(ForbiddenError) as info:
            plan(action, state, role)
        assert info.value.code == AUTH_ROLE_FORBIDDEN


def test_role_is_checked_before_state() -> None:
    """A wrong role is 403 even in a state the action cannot start from (spec reading)."""
    with pytest.raises(ForbiddenError):
        plan(Action.TRIAGE, S.CLOSED_AUTO, CITIZEN)


def test_final_statuses_are_left_by_no_action() -> None:
    assert {S.CLOSED_VERIFIED, S.CLOSED_BY_MANAGER, S.CLOSED_AUTO, S.REJECTED} == FINAL_STATUSES
    for action, rule in TRANSITIONS.items():
        assert not (rule.from_statuses & FINAL_STATUSES), action


def test_plan_accepts_the_status_as_text() -> None:
    assert plan(Action.TRIAGE, "SUBMITTED", MANAGER).to_status is S.TRIAGED


def test_invalid_transition_is_a_409_conflict() -> None:
    err = InvalidTransition("RESOLVED")
    assert isinstance(err, ConflictError)
    assert err.detail == "This action is not possible while the ticket is RESOLVED."


# ---------------------------------------------------------------- R4: problem+json mapping
async def test_conflict_and_extension_members_become_problem_json() -> None:
    import httpx
    from fastapi import FastAPI

    from citypulse_common.problems import install_problem_handlers
    from civic.api.deps import civic_error_handler
    from civic.domain.access import OUTSIDE_GEOFENCE, CivicError, InvalidInputError

    app = FastAPI()
    install_problem_handlers(app)
    app.add_exception_handler(CivicError, civic_error_handler)

    @app.post("/conflict")
    async def conflict() -> None:
        raise InvalidTransition(S.RESOLVED)

    @app.post("/geofence")
    async def geofence() -> None:
        raise InvalidInputError(
            "capture_location",
            "The completion photo was taken 63.4 m from the ticket location (limit 50 m).",
            code=OUTSIDE_GEOFENCE,
            extensions={"distance_m": 63.4},
        )

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
        conflict_r = await client.post("/conflict")
        geofence_r = await client.post("/geofence")

    assert conflict_r.status_code == 409
    assert conflict_r.headers["content-type"] == "application/problem+json"
    body = conflict_r.json()
    assert body["code"] == "TICKET_INVALID_TRANSITION"
    assert body["type"] == "https://citypulse.local/problems/ticket-invalid-transition"
    assert body["title"] == "Not possible in the ticket's current status"
    assert body["current_status"] == "RESOLVED"
    assert body["retryable"] is False

    assert geofence_r.status_code == 422
    body = geofence_r.json()
    assert body["code"] == "OUTSIDE_GEOFENCE"
    assert body["title"] == "Photo taken outside the work site"
    assert body["distance_m"] == 63.4
    assert body["errors"][0]["field"] == "capture_location"
