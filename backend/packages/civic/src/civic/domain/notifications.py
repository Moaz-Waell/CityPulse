"""Civic push notifications: intake (architecture.md §17) and workflow (§20.6).

Names only: the texts live in the worker's one template registry
(``worker/identity/notify/templates.py``). ``ticket_ref`` = ``civic.domain.tickets.ticket_ref``.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Final, Protocol
from uuid import UUID

from civic.domain.receipts import ReceiptStatus
from civic.domain.tickets import TicketSource, TicketStatus, ticket_ref

REPORT_ACCEPTED: Final = "REPORT_ACCEPTED"
REPORT_MERGED: Final = "REPORT_MERGED"
REPORT_FAILED: Final = "REPORT_FAILED"

# Phase 5 workflow / feedback (architecture.md §20.6).
WORK_ORDER_ASSIGNED: Final = "WORK_ORDER_ASSIGNED"
WORK_ORDER_CANCELLED: Final = "WORK_ORDER_CANCELLED"
TICKET_RESOLVED: Final = "TICKET_RESOLVED"
TICKET_REJECTED: Final = "TICKET_REJECTED"
TICKET_UPDATED: Final = "TICKET_UPDATED"
DISPUTE_DECIDED: Final = "DISPUTE_DECIDED"

TEMPLATES: Final = frozenset({REPORT_ACCEPTED, REPORT_MERGED, REPORT_FAILED})

#: Phase 5 names, kept apart from :data:`TEMPLATES` until the worker registry has their texts
#: (P5-02); the P3-02 worker test requires a text for every name in :data:`TEMPLATES`.
WORKFLOW_TEMPLATES: Final[frozenset[str]] = frozenset(
    {
        WORK_ORDER_ASSIGNED,
        WORK_ORDER_CANCELLED,
        TICKET_RESOLVED,
        TICKET_REJECTED,
        TICKET_UPDATED,
        DISPUTE_DECIDED,
    }
)
ALL_TEMPLATES: Final[frozenset[str]] = TEMPLATES | WORKFLOW_TEMPLATES

DEEP_LINK_TICKETS: Final = "citypulse://tickets"
DEEP_LINK_WORK_ORDERS: Final = "citypulse://work-orders"


def deep_link_for(ticket_id: UUID | None) -> str:
    """``citypulse://tickets/{ticket_id}``, or the list ``citypulse://tickets`` without one."""
    return DEEP_LINK_TICKETS if ticket_id is None else f"{DEEP_LINK_TICKETS}/{ticket_id}"


@dataclass(frozen=True, slots=True)
class CivicPush:
    template: str
    params: Mapping[str, str]
    deep_link: str


def push_for(status: ReceiptStatus, ticket_id: UUID | None, failure_code: str | None) -> CivicPush:
    """The push that tells the submitter how their report ended."""
    if status is ReceiptStatus.FAILED:
        if failure_code is None:
            raise ValueError("a FAILED push needs a failure code")
        return CivicPush(REPORT_FAILED, {"failure_code": failure_code}, deep_link_for(None))
    if ticket_id is None:
        raise ValueError("an ACCEPTED or MERGED push needs a ticket id")
    template = {ReceiptStatus.ACCEPTED: REPORT_ACCEPTED, ReceiptStatus.MERGED: REPORT_MERGED}.get(
        status
    )
    if template is None:
        raise ValueError("no push for a QUEUED receipt")
    params = {"ticket_ref": ticket_ref(ticket_id), "ticket_id": str(ticket_id)}
    return CivicPush(template, params, deep_link_for(ticket_id))


# ---------------------------------------------------------------- Phase 5 (§20.6)
#: Dispute decisions carried by ``DISPUTE_DECIDED`` and the status each one leads to.
DECISION_STATUS: Final[Mapping[str, TicketStatus]] = {
    "ACCEPTED": TicketStatus.REOPENED,
    "REJECTED": TicketStatus.CLOSED_BY_MANAGER,
}

#: Moves that tell the upvoters with ``TICKET_UPDATED`` (CLOSED_AUTO goes to every subscriber).
_UPVOTER_UPDATES: Final = frozenset(
    {
        TicketStatus.RESOLVED,
        TicketStatus.CLOSED_VERIFIED,
        TicketStatus.REOPENED,
        TicketStatus.CLOSED_BY_MANAGER,
    }
)


def work_order_link(work_order_id: UUID | None) -> str:
    """``citypulse://work-orders/{id}``, or the list ``citypulse://work-orders`` without one."""
    return (
        DEEP_LINK_WORK_ORDERS
        if work_order_id is None
        else (f"{DEEP_LINK_WORK_ORDERS}/{work_order_id}")
    )


class Recipient(Protocol):
    """A ``ticket_subscribers`` row (``civic.domain.workflow.Subscriber``)."""

    @property
    def user_id(self) -> UUID: ...
    @property
    def source(self) -> TicketSource: ...


@dataclass(frozen=True, slots=True)
class OutgoingPush:
    """A push for one user, collected in ``PushOutbox`` and published after ``COMMIT``."""

    user_id: UUID
    push: CivicPush
    dedupe_key: str
    ticket_id: UUID | None = None


def _ticket_push(
    template: str, ticket_id: UUID, to_status: TicketStatus, user_id: UUID, **extra: str
) -> OutgoingPush:
    params = {"ticket_ref": ticket_ref(ticket_id), "ticket_id": str(ticket_id), **extra}
    return OutgoingPush(
        user_id=user_id,
        push=CivicPush(template, params, deep_link_for(ticket_id)),
        dedupe_key=f"{template}:{ticket_id}:{to_status.value}:{user_id}",
        ticket_id=ticket_id,
    )


def pushes_for_move(
    ticket_id: UUID,
    to_status: TicketStatus | str,
    subscribers: Iterable[Recipient],
    actor_user_id: UUID | None,
    *,
    decision: str | None = None,
) -> list[OutgoingPush]:
    """The citizen pushes of one ticket move (§20.6 recipient table); never to the actor.

    ``decision`` (``ACCEPTED`` / ``REJECTED``) is given only for a dispute decision and must
    match ``to_status`` (REOPENED / CLOSED_BY_MANAGER); it adds ``DISPUTE_DECIDED`` for the
    reporter. TRIAGED / ASSIGNED / EN_ROUTE / IN_PROGRESS send nothing.
    """
    to_status = TicketStatus(to_status)
    if decision is not None and DECISION_STATUS.get(decision) is not to_status:
        raise ValueError("decision does not match the target status")
    people = [s for s in subscribers if s.user_id != actor_user_id]
    reporters = [s.user_id for s in people if s.source is TicketSource.REPORTER]
    upvoters = [s.user_id for s in people if s.source is TicketSource.UPVOTE]
    everyone = [s.user_id for s in people]
    out: list[OutgoingPush] = []
    if to_status is TicketStatus.RESOLVED:
        out += [_ticket_push(TICKET_RESOLVED, ticket_id, to_status, u) for u in reporters]
    if to_status is TicketStatus.REJECTED:
        out += [_ticket_push(TICKET_REJECTED, ticket_id, to_status, u) for u in everyone]
    if decision is not None:
        out += [
            _ticket_push(DISPUTE_DECIDED, ticket_id, to_status, u, decision=decision)
            for u in reporters
        ]
    updated = (
        everyone
        if to_status is TicketStatus.CLOSED_AUTO
        else upvoters
        if to_status in _UPVOTER_UPDATES
        else []
    )
    out += [
        _ticket_push(TICKET_UPDATED, ticket_id, to_status, u, status=to_status.value)
        for u in updated
    ]
    return out


def work_order_pushes(
    ticket_id: UUID,
    *,
    work_order_id: UUID,
    crew_members: Iterable[UUID],
    actor_user_id: UUID | None,
    cancelled_work_order_id: UUID | None = None,
    old_crew_members: Iterable[UUID] = (),
) -> list[OutgoingPush]:
    """Assign / reassign pushes (§20.6): ``WORK_ORDER_ASSIGNED`` to every member of the new
    crew; on reassign ``WORK_ORDER_CANCELLED`` to every member of the old crew. Never to the actor.

    ``dedupe_key`` = ``"{template}:{work_order_id}:{user_id}"`` (the cancelled order's id for
    ``WORK_ORDER_CANCELLED``).
    """
    ref = ticket_ref(ticket_id)
    out: list[OutgoingPush] = []
    if cancelled_work_order_id is not None:
        out += [
            OutgoingPush(
                user_id=u,
                push=CivicPush(WORK_ORDER_CANCELLED, {"ticket_ref": ref}, work_order_link(None)),
                dedupe_key=f"{WORK_ORDER_CANCELLED}:{cancelled_work_order_id}:{u}",
                ticket_id=ticket_id,
            )
            for u in dict.fromkeys(old_crew_members)
            if u != actor_user_id
        ]
    out += [
        OutgoingPush(
            user_id=u,
            push=CivicPush(
                WORK_ORDER_ASSIGNED,
                {"ticket_ref": ref, "work_order_id": str(work_order_id)},
                work_order_link(work_order_id),
            ),
            dedupe_key=f"{WORK_ORDER_ASSIGNED}:{work_order_id}:{u}",
            ticket_id=ticket_id,
        )
        for u in dict.fromkeys(crew_members)
        if u != actor_user_id
    ]
    return out


__all__ = [
    "ALL_TEMPLATES",
    "DECISION_STATUS",
    "DEEP_LINK_TICKETS",
    "DEEP_LINK_WORK_ORDERS",
    "DISPUTE_DECIDED",
    "REPORT_ACCEPTED",
    "REPORT_FAILED",
    "REPORT_MERGED",
    "TEMPLATES",
    "TICKET_REJECTED",
    "TICKET_RESOLVED",
    "TICKET_UPDATED",
    "WORKFLOW_TEMPLATES",
    "WORK_ORDER_ASSIGNED",
    "WORK_ORDER_CANCELLED",
    "CivicPush",
    "OutgoingPush",
    "Recipient",
    "deep_link_for",
    "push_for",
    "pushes_for_move",
    "work_order_link",
    "work_order_pushes",
]
