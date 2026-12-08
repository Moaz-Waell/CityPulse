"""Ticket State Machine (SAD §3.3.1, Table 1.3; architecture.md §20.2).

Pure Python. One table holds every legal move: ``(from states, to state, allowed roles)`` plus
the timestamp flags. :func:`plan` checks the **role first** (a wrong role is ``403
AUTH_ROLE_FORBIDDEN`` in any state), then the current state (``409 TICKET_INVALID_TRANSITION``
with ``current_status``). Relation checks (the reporter, the work order's crew) belong to the use
cases and run before :func:`plan`.

Reassignment (ASSIGNED stays ASSIGNED, new work order) is **not** a transition: it writes no
history row and never calls :func:`plan`.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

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
from civic.domain.tickets import TicketStatus

SYSTEM: Final = "SYSTEM"
"""Role of the worker timers (``actor_id`` NULL in history and audit)."""

S = TicketStatus


class Action(StrEnum):
    """Every ticket move of architecture.md §20.2."""

    TRIAGE = "TRIAGE"
    REJECT = "REJECT"
    ASSIGN = "ASSIGN"
    START_TRAVEL = "START_TRAVEL"
    START_WORK = "START_WORK"
    COMPLETE = "COMPLETE"
    CONFIRM = "CONFIRM"
    DISPUTE = "DISPUTE"
    ACCEPT_DISPUTE = "ACCEPT_DISPUTE"
    REJECT_DISPUTE = "REJECT_DISPUTE"
    AUTO_CLOSE = "AUTO_CLOSE"


#: States no action leaves (Table 1.3).
FINAL_STATUSES: Final = frozenset(
    {S.CLOSED_VERIFIED, S.CLOSED_BY_MANAGER, S.CLOSED_AUTO, S.REJECTED}
)


@dataclass(frozen=True, slots=True)
class Rule:
    """One row of the transition table."""

    from_statuses: frozenset[TicketStatus]
    to_status: TicketStatus
    roles: frozenset[str]
    sets_resolved_at: bool = False
    sets_closed_at: bool = False
    clears_resolved_at: bool = False


_STAFF = frozenset({DISPATCHER, MANAGER})

TRANSITIONS: Final[Mapping[Action, Rule]] = {
    Action.TRIAGE: Rule(frozenset({S.SUBMITTED}), S.TRIAGED, _STAFF),
    Action.REJECT: Rule(
        frozenset({S.SUBMITTED, S.TRIAGED}), S.REJECTED, _STAFF, sets_closed_at=True
    ),
    Action.ASSIGN: Rule(frozenset({S.SUBMITTED, S.TRIAGED, S.REOPENED}), S.ASSIGNED, _STAFF),
    Action.START_TRAVEL: Rule(frozenset({S.ASSIGNED}), S.EN_ROUTE, frozenset({WORKER})),
    Action.START_WORK: Rule(frozenset({S.EN_ROUTE}), S.IN_PROGRESS, frozenset({WORKER})),
    Action.COMPLETE: Rule(
        frozenset({S.IN_PROGRESS}), S.RESOLVED, frozenset({WORKER}), sets_resolved_at=True
    ),
    Action.CONFIRM: Rule(
        frozenset({S.RESOLVED}), S.CLOSED_VERIFIED, frozenset({CITIZEN}), sets_closed_at=True
    ),
    Action.DISPUTE: Rule(frozenset({S.RESOLVED}), S.DISPUTED_ESCALATED, frozenset({CITIZEN})),
    Action.ACCEPT_DISPUTE: Rule(
        frozenset({S.DISPUTED_ESCALATED}),
        S.REOPENED,
        frozenset({MANAGER}),
        clears_resolved_at=True,
    ),
    Action.REJECT_DISPUTE: Rule(
        frozenset({S.DISPUTED_ESCALATED}),
        S.CLOSED_BY_MANAGER,
        frozenset({MANAGER}),
        sets_closed_at=True,
    ),
    Action.AUTO_CLOSE: Rule(
        frozenset({S.RESOLVED}), S.CLOSED_AUTO, frozenset({SYSTEM}), sets_closed_at=True
    ),
}


@dataclass(frozen=True, slots=True)
class Transition:
    """A planned legal move; :meth:`civic.domain.workflow.TicketTx.move` applies it."""

    action: Action
    from_status: TicketStatus
    to_status: TicketStatus
    sets_resolved_at: bool = False
    sets_closed_at: bool = False
    clears_resolved_at: bool = False


class InvalidTransition(ConflictError):  # noqa: N818 - name fixed by architecture.md §20.1
    """→ ``409 TICKET_INVALID_TRANSITION`` with extension member ``current_status``."""

    def __init__(self, current: TicketStatus | str) -> None:
        current = TicketStatus(current)
        super().__init__(
            TICKET_INVALID_TRANSITION,
            f"This action is not possible while the ticket is {current.value}.",
            current_status=current.value,
        )
        self.current = current


def plan(action: Action, current: TicketStatus | str, role: str) -> Transition:
    """The move ``action`` makes from ``current`` for ``role``.

    Raises :class:`~civic.domain.access.ForbiddenError` (``AUTH_ROLE_FORBIDDEN``) for a role the
    row does not allow, then :class:`InvalidTransition` for a state it does not start from.
    """
    rule = TRANSITIONS[action]
    if role not in rule.roles:
        raise ForbiddenError(AUTH_ROLE_FORBIDDEN, "Your role cannot do this to a ticket.")
    current = TicketStatus(current)
    if current not in rule.from_statuses:
        raise InvalidTransition(current)
    return Transition(
        action=action,
        from_status=current,
        to_status=rule.to_status,
        sets_resolved_at=rule.sets_resolved_at,
        sets_closed_at=rule.sets_closed_at,
        clears_resolved_at=rule.clears_resolved_at,
    )


__all__ = [
    "FINAL_STATUSES",
    "SYSTEM",
    "TRANSITIONS",
    "Action",
    "InvalidTransition",
    "Rule",
    "Transition",
    "plan",
]
