"""P5-01 R3: Phase 5 push names and recipients (architecture.md §20.6).

The intake ``REPORT_*`` pushes are covered by ``test_dedup_rules.py``.
"""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from civic.domain import notifications as n
from civic.domain.tickets import TicketSource, TicketStatus, ticket_ref
from civic.domain.workflow import Subscriber

TICKET = UUID("12345678-0000-4000-8000-000000000000")
REPORTER = uuid4()
UP1 = uuid4()
UP2 = uuid4()
SUBS = [
    Subscriber(REPORTER, TicketSource.REPORTER),
    Subscriber(UP1, TicketSource.UPVOTE),
    Subscriber(UP2, TicketSource.UPVOTE),
]
STAFF = uuid4()


def _who(pushes: list[n.OutgoingPush]) -> list[tuple[str, UUID]]:
    return [(p.push.template, p.user_id) for p in pushes]


def test_report_templates_unchanged_and_phase5_names_kept_apart() -> None:
    assert {n.REPORT_ACCEPTED, n.REPORT_MERGED, n.REPORT_FAILED} == n.TEMPLATES
    assert {
        n.WORK_ORDER_ASSIGNED,
        n.WORK_ORDER_CANCELLED,
        n.TICKET_RESOLVED,
        n.TICKET_REJECTED,
        n.TICKET_UPDATED,
        n.DISPUTE_DECIDED,
    } == n.WORKFLOW_TEMPLATES
    assert not (n.TEMPLATES & n.WORKFLOW_TEMPLATES)
    assert n.TEMPLATES | n.WORKFLOW_TEMPLATES == n.ALL_TEMPLATES


def test_every_built_push_uses_a_workflow_template() -> None:
    old_crew, new_crew = uuid4(), uuid4()
    built = [p for status in TicketStatus for p in n.pushes_for_move(TICKET, status, SUBS, STAFF)]
    built += n.pushes_for_move(TICKET, TicketStatus.REOPENED, SUBS, STAFF, decision="ACCEPTED")
    built += n.work_order_pushes(
        TICKET,
        work_order_id=uuid4(),
        crew_members=[new_crew],
        actor_user_id=STAFF,
        cancelled_work_order_id=uuid4(),
        old_crew_members=[old_crew],
    )
    names = {p.push.template for p in built}
    assert names == n.WORKFLOW_TEMPLATES  # every Phase 5 name is reachable, nothing else


def test_work_order_links() -> None:
    wo = uuid4()
    assert n.work_order_link(wo) == f"citypulse://work-orders/{wo}"
    assert n.work_order_link(None) == "citypulse://work-orders"


def test_resolved_tells_the_reporter_to_confirm_and_upvoters_the_status() -> None:
    worker = uuid4()
    pushes = n.pushes_for_move(TICKET, TicketStatus.RESOLVED, SUBS, worker)
    assert _who(pushes) == [
        (n.TICKET_RESOLVED, REPORTER),
        (n.TICKET_UPDATED, UP1),
        (n.TICKET_UPDATED, UP2),
    ]
    resolved, updated = pushes[0], pushes[1]
    assert resolved.push.params == {"ticket_ref": ticket_ref(TICKET), "ticket_id": str(TICKET)}
    assert resolved.push.deep_link == f"citypulse://tickets/{TICKET}"
    assert resolved.ticket_id == TICKET
    assert updated.push.params == {
        "ticket_ref": "CP-12345678",
        "ticket_id": str(TICKET),
        "status": "RESOLVED",
    }


def test_rejected_goes_to_every_subscriber() -> None:
    pushes = n.pushes_for_move(TICKET, TicketStatus.REJECTED, SUBS, STAFF)
    assert _who(pushes) == [
        (n.TICKET_REJECTED, REPORTER),
        (n.TICKET_REJECTED, UP1),
        (n.TICKET_REJECTED, UP2),
    ]
    assert pushes[0].push.params == {"ticket_ref": "CP-12345678", "ticket_id": str(TICKET)}


@pytest.mark.parametrize(
    "status", [TicketStatus.CLOSED_VERIFIED, TicketStatus.REOPENED, TicketStatus.CLOSED_BY_MANAGER]
)
def test_updated_goes_to_upvoters_only(status: TicketStatus) -> None:
    pushes = n.pushes_for_move(TICKET, status, SUBS, STAFF)
    assert _who(pushes) == [(n.TICKET_UPDATED, UP1), (n.TICKET_UPDATED, UP2)]
    assert all(p.push.params["status"] == status.value for p in pushes)


@pytest.mark.parametrize(
    ("status", "decision"),
    [(TicketStatus.REOPENED, "ACCEPTED"), (TicketStatus.CLOSED_BY_MANAGER, "REJECTED")],
)
def test_dispute_decision_adds_dispute_decided_for_the_reporter(
    status: TicketStatus, decision: str
) -> None:
    pushes = n.pushes_for_move(TICKET, status, SUBS, STAFF, decision=decision)
    assert _who(pushes) == [
        (n.DISPUTE_DECIDED, REPORTER),
        (n.TICKET_UPDATED, UP1),
        (n.TICKET_UPDATED, UP2),
    ]
    assert pushes[0].push.params == {
        "ticket_ref": "CP-12345678",
        "ticket_id": str(TICKET),
        "decision": decision,
    }
    assert pushes[0].push.deep_link == f"citypulse://tickets/{TICKET}"


@pytest.mark.parametrize(
    ("status", "decision"),
    [
        (TicketStatus.REOPENED, "REJECTED"),
        (TicketStatus.CLOSED_BY_MANAGER, "ACCEPTED"),
        (TicketStatus.CLOSED_VERIFIED, "ACCEPTED"),
        (TicketStatus.REOPENED, "MAYBE"),
    ],
)
def test_decision_must_match_the_status(status: TicketStatus, decision: str) -> None:
    with pytest.raises(ValueError, match="decision"):
        n.pushes_for_move(TICKET, status, SUBS, STAFF, decision=decision)


def test_closed_auto_goes_to_every_subscriber() -> None:
    pushes = n.pushes_for_move(TICKET, TicketStatus.CLOSED_AUTO, SUBS, None)
    assert _who(pushes) == [
        (n.TICKET_UPDATED, REPORTER),
        (n.TICKET_UPDATED, UP1),
        (n.TICKET_UPDATED, UP2),
    ]


@pytest.mark.parametrize(
    "status",
    [
        TicketStatus.TRIAGED,
        TicketStatus.ASSIGNED,
        TicketStatus.EN_ROUTE,
        TicketStatus.IN_PROGRESS,
        TicketStatus.DISPUTED_ESCALATED,
        TicketStatus.SUBMITTED,
    ],
)
def test_silent_moves_send_nothing(status: TicketStatus) -> None:
    assert n.pushes_for_move(TICKET, status, SUBS, STAFF) == []


@pytest.mark.parametrize(
    ("status", "actor"),
    [
        (TicketStatus.CLOSED_VERIFIED, UP1),
        (TicketStatus.RESOLVED, REPORTER),
        (TicketStatus.REJECTED, UP2),
        (TicketStatus.CLOSED_AUTO, REPORTER),
    ],
)
def test_actor_never_gets_a_push(status: TicketStatus, actor: UUID) -> None:
    pushes = n.pushes_for_move(TICKET, status, SUBS, actor)
    assert pushes
    assert actor not in {p.user_id for p in pushes}


def test_confirm_by_reporter_tells_upvoters_only() -> None:
    pushes = n.pushes_for_move(TICKET, TicketStatus.CLOSED_VERIFIED, SUBS, REPORTER)
    assert _who(pushes) == [(n.TICKET_UPDATED, UP1), (n.TICKET_UPDATED, UP2)]


def test_ticket_dedupe_key_format() -> None:
    pushes = n.pushes_for_move(TICKET, "RESOLVED", SUBS, STAFF)
    assert pushes[0].dedupe_key == f"TICKET_RESOLVED:{TICKET}:RESOLVED:{REPORTER}"
    assert pushes[1].dedupe_key == f"TICKET_UPDATED:{TICKET}:RESOLVED:{UP1}"


def test_assign_pushes_to_every_new_crew_member() -> None:
    wo = uuid4()
    m1, m2 = uuid4(), uuid4()
    pushes = n.work_order_pushes(
        TICKET, work_order_id=wo, crew_members=[m1, m2, m1], actor_user_id=STAFF
    )
    assert _who(pushes) == [(n.WORK_ORDER_ASSIGNED, m1), (n.WORK_ORDER_ASSIGNED, m2)]
    p = pushes[0]
    assert p.push.params == {"ticket_ref": "CP-12345678", "work_order_id": str(wo)}
    assert p.push.deep_link == f"citypulse://work-orders/{wo}"
    assert p.dedupe_key == f"WORK_ORDER_ASSIGNED:{wo}:{m1}"
    assert p.ticket_id == TICKET


def test_reassign_cancels_for_the_old_crew_and_assigns_the_new_one() -> None:
    old_wo, new_wo = uuid4(), uuid4()
    old, new = uuid4(), uuid4()
    pushes = n.work_order_pushes(
        TICKET,
        work_order_id=new_wo,
        crew_members=[new, STAFF],
        actor_user_id=STAFF,
        cancelled_work_order_id=old_wo,
        old_crew_members=[old],
    )
    assert _who(pushes) == [(n.WORK_ORDER_CANCELLED, old), (n.WORK_ORDER_ASSIGNED, new)]
    cancelled = pushes[0]
    assert cancelled.push.params == {"ticket_ref": "CP-12345678"}
    assert cancelled.push.deep_link == "citypulse://work-orders"
    assert cancelled.dedupe_key == f"WORK_ORDER_CANCELLED:{old_wo}:{old}"
    assert pushes[1].dedupe_key == f"WORK_ORDER_ASSIGNED:{new_wo}:{new}"
