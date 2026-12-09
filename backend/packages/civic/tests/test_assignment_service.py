"""P5-01 R6-R7: triage, reject, assign / reassign with in-memory fakes (architecture.md §20.3).

One test per branch, in the §20.3 order (the first failure answers); push recipients after
commit; rollback on every refusal.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from civic.domain.access import (
    ACTIVE_WORK_ORDER_EXISTS,
    AUTH_ROLE_FORBIDDEN,
    CREW_INACTIVE,
    TICKET_INVALID_TRANSITION,
    TICKET_NOT_FOUND,
    ConflictError,
    ForbiddenError,
    InvalidInputError,
    NotFoundError,
)
from civic.domain.assignment_service import AssignmentService
from civic.domain.tickets import TicketStatus as S
from civic.domain.work_orders import Severity, WorkOrderStatus
from civic_workflow_fakes import (
    CITIZEN,
    DISPATCHER,
    MANAGER,
    WORKER,
    FakeReads,
    FakeUow,
    RecordingNotifier,
    add_crew,
    add_ticket,
    add_work_order,
    caller,
)

OMAR, TAREK = uuid4(), uuid4()


@pytest.fixture
def uow() -> FakeUow:
    u = FakeUow()
    add_crew(u.db, 1, OMAR)
    add_crew(u.db, 5, TAREK)
    add_crew(u.db, 9, uuid4(), active=False)
    return u


@pytest.fixture
def notifier() -> RecordingNotifier:
    return RecordingNotifier()


@pytest.fixture
def service(uow: FakeUow, notifier: RecordingNotifier) -> AssignmentService:
    return AssignmentService(uow, FakeReads(uow), notifier)  # type: ignore[arg-type]


# ---------------------------------------------------------------- triage
async def test_triage_sets_severity_history_audit_and_returns_detail(
    uow: FakeUow, service: AssignmentService, notifier: RecordingNotifier
) -> None:
    t = add_ticket(uow.db)
    staff = caller(DISPATCHER)
    detail = await service.triage(staff, t.id, Severity.HIGH, "deep pothole")
    assert detail.ticket.status == "TRIAGED"
    assert detail.ticket.severity == "HIGH"
    assert uow.db.history == [(t.id, "SUBMITTED", "TRIAGED", staff.sub, DISPATCHER, "deep pothole")]
    assert uow.db.audit == [
        (staff.sub, "TICKET_TRIAGED", "ticket", str(t.id), {"severity": "HIGH"})
    ]
    assert notifier.sent == []  # TRIAGED sends nothing to citizens


async def test_triage_unknown_ticket_is_404(service: AssignmentService) -> None:
    with pytest.raises(NotFoundError) as info:
        await service.triage(caller(), uuid4(), Severity.LOW, None)
    assert info.value.code == TICKET_NOT_FOUND


@pytest.mark.parametrize("status", [s for s in S if s is not S.SUBMITTED])
async def test_triage_from_any_other_state_is_409(
    uow: FakeUow, service: AssignmentService, status: S
) -> None:
    t = add_ticket(uow.db, status)
    with pytest.raises(ConflictError) as info:
        await service.triage(caller(), t.id, Severity.LOW, None)
    assert info.value.code == TICKET_INVALID_TRANSITION
    assert info.value.extensions == {"current_status": status.value}
    assert uow.db.severity == {}
    assert uow.rollbacks == 1


async def test_triage_wrong_role_is_403(uow: FakeUow, service: AssignmentService) -> None:
    t = add_ticket(uow.db)
    with pytest.raises(ForbiddenError) as info:
        await service.triage(caller(WORKER), t.id, Severity.LOW, None)
    assert info.value.code == AUTH_ROLE_FORBIDDEN


# ---------------------------------------------------------------- reject
@pytest.mark.parametrize("status", [S.SUBMITTED, S.TRIAGED])
async def test_reject_pushes_to_every_subscriber_after_commit(
    uow: FakeUow, service: AssignmentService, notifier: RecordingNotifier, status: S
) -> None:
    up = uuid4()
    t = add_ticket(uow.db, status, upvoters=(up,))
    staff = caller(MANAGER)
    detail = await service.reject(staff, t.id, "duplicate of another report")
    assert detail.ticket.status == "REJECTED"
    assert uow.db.history[-1][1:] == (
        status.value,
        "REJECTED",
        staff.sub,
        MANAGER,
        "duplicate of another report",
    )
    assert uow.db.audit[-1][1] == "TICKET_REJECTED"
    assert notifier.who() == [("TICKET_REJECTED", t.reporter_id), ("TICKET_REJECTED", up)]


async def test_reject_assigned_is_409(uow: FakeUow, service: AssignmentService) -> None:
    t = add_ticket(uow.db, S.ASSIGNED)
    with pytest.raises(ConflictError) as info:
        await service.reject(caller(), t.id, "x")
    assert info.value.code == TICKET_INVALID_TRANSITION


async def test_reject_push_failure_does_not_fail_the_request(uow: FakeUow) -> None:
    service = AssignmentService(uow, FakeReads(uow), RecordingNotifier(fail=True))  # type: ignore[arg-type]
    t = add_ticket(uow.db)
    detail = await service.reject(caller(), t.id, "spam")
    assert detail.ticket.status == "REJECTED"
    assert uow.commits == 1


# ---------------------------------------------------------------- assign
@pytest.mark.parametrize("status", [S.SUBMITTED, S.TRIAGED, S.REOPENED])
async def test_assign_creates_active_work_order_and_pushes_to_the_crew(
    uow: FakeUow, service: AssignmentService, notifier: RecordingNotifier, status: S
) -> None:
    t = add_ticket(uow.db, status)
    staff = caller(DISPATCHER)
    view = await service.assign(staff, t.id, 1)
    assert view.ticket_status is S.ASSIGNED
    assert view.work_order.crew_id == 1
    assert view.work_order.status is WorkOrderStatus.ACTIVE
    assert uow.db.history == [(t.id, status.value, "ASSIGNED", staff.sub, DISPATCHER, None)]
    assert uow.db.audit == [
        (
            staff.sub,
            "TICKET_ASSIGNED",
            "ticket",
            str(t.id),
            {"crew_id": 1, "work_order_id": str(view.work_order.id)},
        )
    ]
    assert notifier.who() == [("WORK_ORDER_ASSIGNED", OMAR)]
    sent = notifier.sent[0]
    assert sent["dedupe_key"] == f"WORK_ORDER_ASSIGNED:{view.work_order.id}:{OMAR}"
    assert sent["deep_link"] == f"citypulse://work-orders/{view.work_order.id}"
    assert sent["params"]["work_order_id"] == str(view.work_order.id)


async def test_crew_inactive_answers_before_unknown_ticket(service: AssignmentService) -> None:
    for crew_id in (9, 404):  # inactive, unknown
        with pytest.raises(InvalidInputError) as info:
            await service.assign(caller(), uuid4(), crew_id)
        assert info.value.code == CREW_INACTIVE
        assert info.value.field == "crew_id"


async def test_assign_unknown_ticket_is_404(service: AssignmentService) -> None:
    with pytest.raises(NotFoundError) as info:
        await service.assign(caller(), uuid4(), 1)
    assert info.value.code == TICKET_NOT_FOUND


async def test_assign_role_is_checked_first(service: AssignmentService) -> None:
    with pytest.raises(ForbiddenError):
        await service.assign(caller(CITIZEN), uuid4(), 404)


async def test_reassign_cancels_old_before_insert_keeps_state_no_history(
    uow: FakeUow, service: AssignmentService, notifier: RecordingNotifier
) -> None:
    t = add_ticket(uow.db, S.ASSIGNED)
    old = add_work_order(uow.db, t, 1)
    staff = caller(MANAGER)
    view = await service.assign(staff, t.id, 5)
    assert view.ticket_status is S.ASSIGNED
    assert view.work_order.crew_id == 5
    assert uow.db.work_orders[old.id].status is WorkOrderStatus.CANCELLED
    assert uow.last is not None
    calls = uow.last.calls
    assert calls.index("cancel") < calls.index("insert")
    assert uow.db.history == []  # not a state change
    assert uow.db.audit == [
        (staff.sub, "TICKET_REASSIGNED", "ticket", str(t.id), {"from_crew_id": 1, "to_crew_id": 5})
    ]
    assert notifier.who() == [("WORK_ORDER_CANCELLED", OMAR), ("WORK_ORDER_ASSIGNED", TAREK)]
    assert notifier.sent[0]["dedupe_key"] == f"WORK_ORDER_CANCELLED:{old.id}:{OMAR}"
    assert notifier.sent[0]["deep_link"] == "citypulse://work-orders"
    assert notifier.sent[1]["dedupe_key"] == f"WORK_ORDER_ASSIGNED:{view.work_order.id}:{TAREK}"


async def test_reassign_back_sends_a_new_assigned_push(
    uow: FakeUow, service: AssignmentService, notifier: RecordingNotifier
) -> None:
    t = add_ticket(uow.db)
    first = await service.assign(caller(), t.id, 1)
    await service.assign(caller(), t.id, 5)
    back = await service.assign(caller(), t.id, 1)
    assigned_to_omar = [
        s for s in notifier.sent if s["template"] == "WORK_ORDER_ASSIGNED" and s["user_id"] == OMAR
    ]
    assert [s["params"]["work_order_id"] for s in assigned_to_omar] == [
        str(first.work_order.id),
        str(back.work_order.id),
    ]
    assert len({s["dedupe_key"] for s in assigned_to_omar}) == 2  # work-order id keeps them apart


async def test_same_crew_is_409_active_work_order_exists(
    uow: FakeUow, service: AssignmentService, notifier: RecordingNotifier
) -> None:
    t = add_ticket(uow.db, S.ASSIGNED)
    add_work_order(uow.db, t, 1)
    with pytest.raises(ConflictError) as info:
        await service.assign(caller(), t.id, 1)
    assert info.value.code == ACTIVE_WORK_ORDER_EXISTS
    assert notifier.sent == []


@pytest.mark.parametrize("status", [S.EN_ROUTE, S.IN_PROGRESS])
async def test_busy_ticket_is_409_active_work_order_exists(
    uow: FakeUow, service: AssignmentService, status: S
) -> None:
    t = add_ticket(uow.db, status)
    add_work_order(uow.db, t, 1)
    with pytest.raises(ConflictError) as info:
        await service.assign(caller(), t.id, 5)
    assert info.value.code == ACTIVE_WORK_ORDER_EXISTS


@pytest.mark.parametrize(
    "status",
    [
        S.RESOLVED,
        S.CLOSED_VERIFIED,
        S.CLOSED_AUTO,
        S.DISPUTED_ESCALATED,
        S.CLOSED_BY_MANAGER,
        S.REJECTED,
    ],
)
async def test_other_states_are_409_invalid_transition(
    uow: FakeUow, service: AssignmentService, status: S
) -> None:
    t = add_ticket(uow.db, status)
    with pytest.raises(ConflictError) as info:
        await service.assign(caller(), t.id, 1)
    assert info.value.code == TICKET_INVALID_TRANSITION
    assert info.value.extensions == {"current_status": status.value}


async def test_unique_violation_race_is_409_and_rolls_back(
    uow: FakeUow, service: AssignmentService, notifier: RecordingNotifier
) -> None:
    t = add_ticket(uow.db)
    uow.db.race_on_insert = True
    with pytest.raises(ConflictError) as info:
        await service.assign(caller(), t.id, 1)
    assert info.value.code == ACTIVE_WORK_ORDER_EXISTS
    assert uow.db.tickets[t.id].status is S.SUBMITTED
    assert uow.db.history == []
    assert notifier.sent == []
