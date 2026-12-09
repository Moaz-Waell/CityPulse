"""P5-01 R8-R10: crew work orders with in-memory fakes (architecture.md §20.3).

Completion branches are tested one by one in the §20.3 order: each test sets up a request that
would also fail every *later* check, so it proves the first failure answers.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from uuid import UUID, uuid4

import pytest

from civic.domain.access import (
    MEDIA_KEY_NOT_OWNED,
    NOT_ASSIGNED_CREW,
    OUTSIDE_GEOFENCE,
    PHOTO_TOO_OLD,
    TICKET_INVALID_TRANSITION,
    VALIDATION_FAILED,
    ConflictError,
    ForbiddenError,
    InvalidInputError,
)
from civic.domain.geo import LatLng
from civic.domain.media import new_media_key
from civic.domain.ticket_state_machine import Action
from civic.domain.tickets import TicketStatus as S
from civic.domain.work_orders import (
    GEOFENCE_M,
    MINE_LIMIT,
    PHOTO_MAX_AGE_S,
    CompletionPhoto,
    WorkOrderItem,
    WorkOrderService,
    WorkOrderStatus,
    geofence_detail,
)
from civic_workflow_fakes import (
    NOW,
    PIN,
    WORKER,
    FakeMine,
    FakeUow,
    RecordingNotifier,
    add_crew,
    add_ticket,
    add_work_order,
    caller,
)

OMAR = uuid4()


@pytest.fixture
def uow() -> FakeUow:
    u = FakeUow()
    add_crew(u.db, 1, OMAR)
    add_crew(u.db, 5, uuid4())
    return u


@pytest.fixture
def notifier() -> RecordingNotifier:
    return RecordingNotifier()


@pytest.fixture
def service(uow: FakeUow, notifier: RecordingNotifier) -> WorkOrderService:
    return WorkOrderService(uow, FakeMine(), notifier, clock=lambda: NOW)


def omar() -> object:
    return caller(WORKER, OMAR)


def photo(
    *,
    owner: UUID = OMAR,
    key: str | None = None,
    age_s: float = 30,
) -> CompletionPhoto:
    return CompletionPhoto(
        media_key=key or new_media_key(owner, uuid4()),
        location=PIN,
        accuracy_m=5.0,
        captured_at=NOW - timedelta(seconds=age_s),
    )


# ---------------------------------------------------------------- mine
async def test_mine_needs_both_lat_and_lng(service: WorkOrderService) -> None:
    for lat, lng, field in ((30.0, None, "lng"), (None, 31.0, "lat")):
        with pytest.raises(InvalidInputError) as info:
            await service.mine(caller(WORKER), lat, lng)
        assert info.value.field == field
        assert info.value.code == VALIDATION_FAILED


async def test_mine_rounds_distance_and_passes_limit(uow: FakeUow) -> None:
    t = add_ticket(uow.db, S.ASSIGNED)
    w = add_work_order(uow.db, t, 1)
    item = WorkOrderItem(w, S.ASSIGNED, 1, "HIGH", PIN, "near the kiosk", 12.3456)
    reader = FakeMine([item])
    service = WorkOrderService(uow, reader, RecordingNotifier(), clock=lambda: NOW)
    me = caller(WORKER, OMAR)
    items = await service.mine(me, 30.0, 31.0)
    assert [i.distance_m for i in items] == [12.3]
    assert reader.calls == [(OMAR, LatLng(30.0, 31.0), MINE_LIMIT)]
    reader.items = [replace(item, distance_m=None)]
    assert [i.distance_m for i in await service.mine(me, None, None)] == [None]
    assert reader.calls[-1] == (OMAR, None, 100)


# ---------------------------------------------------------------- status
@pytest.mark.parametrize(
    ("start", "action", "end"),
    [(S.ASSIGNED, Action.START_TRAVEL, S.EN_ROUTE), (S.EN_ROUTE, Action.START_WORK, S.IN_PROGRESS)],
)
async def test_status_moves_with_lock_order(
    uow: FakeUow, service: WorkOrderService, start: S, action: Action, end: S
) -> None:
    t = add_ticket(uow.db, start)
    w = add_work_order(uow.db, t, 1)
    view = await service.change_status(omar(), w.id, action)  # type: ignore[arg-type]
    assert view.ticket_status is end
    assert view.work_order.id == w.id
    assert uow.db.history[-1][1:3] == (start.value, end.value)
    assert uow.last is not None
    assert uow.last.calls[:3] == ["work_order_read", "lock", "work_order_lock"]


async def test_status_unknown_work_order_is_403(service: WorkOrderService) -> None:
    with pytest.raises(ForbiddenError) as info:
        await service.change_status(omar(), uuid4(), Action.START_TRAVEL)  # type: ignore[arg-type]
    assert info.value.code == NOT_ASSIGNED_CREW


async def test_status_other_crew_is_403_before_state(
    uow: FakeUow, service: WorkOrderService
) -> None:
    t = add_ticket(uow.db, S.RESOLVED)  # would be 409, but the crew check comes first
    w = add_work_order(uow.db, t, 5)
    with pytest.raises(ForbiddenError) as info:
        await service.change_status(omar(), w.id, Action.START_TRAVEL)  # type: ignore[arg-type]
    assert info.value.code == NOT_ASSIGNED_CREW


async def test_status_wrong_from_state_is_409_with_current_status(
    uow: FakeUow, service: WorkOrderService
) -> None:
    t = add_ticket(uow.db, S.ASSIGNED)
    w = add_work_order(uow.db, t, 1)
    with pytest.raises(ConflictError) as info:
        await service.change_status(omar(), w.id, Action.START_WORK)  # type: ignore[arg-type]
    assert info.value.code == TICKET_INVALID_TRANSITION
    assert info.value.extensions == {"current_status": "ASSIGNED"}


@pytest.mark.parametrize("wo_status", [WorkOrderStatus.CANCELLED, WorkOrderStatus.COMPLETED])
async def test_status_on_inactive_work_order_is_409(
    uow: FakeUow, service: WorkOrderService, wo_status: WorkOrderStatus
) -> None:
    t = add_ticket(uow.db, S.ASSIGNED)
    w = add_work_order(uow.db, t, 1, wo_status)
    with pytest.raises(ConflictError) as info:
        await service.change_status(omar(), w.id, Action.START_TRAVEL)  # type: ignore[arg-type]
    assert info.value.code == TICKET_INVALID_TRANSITION


async def test_status_rejects_other_actions(uow: FakeUow, service: WorkOrderService) -> None:
    t = add_ticket(uow.db, S.IN_PROGRESS)
    w = add_work_order(uow.db, t, 1)
    with pytest.raises(InvalidInputError):
        await service.change_status(omar(), w.id, Action.COMPLETE)  # type: ignore[arg-type]


# ---------------------------------------------------------------- completion
@pytest.fixture
def working(uow: FakeUow) -> tuple[UUID, UUID, UUID]:
    """(ticket id, work order id, upvoter) for a ticket IN_PROGRESS with Omar's crew."""
    up = uuid4()
    t = add_ticket(uow.db, S.IN_PROGRESS, upvoters=(up,))
    w = add_work_order(uow.db, t, 1)
    return t.id, w.id, up


async def test_completion_resolves_and_pushes_after_commit(
    uow: FakeUow,
    service: WorkOrderService,
    notifier: RecordingNotifier,
    working: tuple[UUID, UUID, UUID],
) -> None:
    ticket_id, wo_id, up = working
    uow.db.distance = 49.0
    p = photo()
    view = await service.complete(omar(), wo_id, p)  # type: ignore[arg-type]
    assert view.ticket_status is S.RESOLVED
    assert view.work_order.status is WorkOrderStatus.COMPLETED
    assert view.work_order.completed_at == NOW
    assert uow.db.media[p.media_key][:2] == (ticket_id, wo_id)
    assert uow.db.history[-1][1:5] == ("IN_PROGRESS", "RESOLVED", OMAR, WORKER)
    reporter = uow.db.tickets[ticket_id].reporter_id
    assert notifier.who() == [("TICKET_RESOLVED", reporter), ("TICKET_UPDATED", up)]


async def test_completion_exactly_at_the_limit_passes(
    uow: FakeUow, service: WorkOrderService, working: tuple[UUID, UUID, UUID]
) -> None:
    uow.db.distance = float(GEOFENCE_M)
    view = await service.complete(omar(), working[1], photo())  # type: ignore[arg-type]
    assert view.ticket_status is S.RESOLVED


async def test_c1_crew_check_first(
    uow: FakeUow, service: WorkOrderService, working: tuple[UUID, UUID, UUID]
) -> None:
    uow.db.distance = 500.0
    stranger = caller(WORKER)
    with pytest.raises(ForbiddenError) as info:
        await service.complete(stranger, working[1], photo(key="bad", age_s=10_000))
    assert info.value.code == NOT_ASSIGNED_CREW


@pytest.mark.parametrize("status", [S.ASSIGNED, S.EN_ROUTE, S.RESOLVED])
async def test_c2_state_before_photo_checks(
    uow: FakeUow, service: WorkOrderService, status: S
) -> None:
    t = add_ticket(uow.db, status)
    w = add_work_order(uow.db, t, 1)
    uow.db.distance = 500.0
    with pytest.raises(ConflictError) as info:
        await service.complete(omar(), w.id, photo(key="bad", age_s=10_000))  # type: ignore[arg-type]
    assert info.value.code == TICKET_INVALID_TRANSITION
    assert info.value.extensions == {"current_status": status.value}


async def test_c2_inactive_work_order_is_409(uow: FakeUow, service: WorkOrderService) -> None:
    t = add_ticket(uow.db, S.IN_PROGRESS)
    w = add_work_order(uow.db, t, 1, WorkOrderStatus.CANCELLED)
    with pytest.raises(ConflictError):
        await service.complete(omar(), w.id, photo())  # type: ignore[arg-type]


async def test_c3_malformed_key_is_422(
    uow: FakeUow, service: WorkOrderService, working: tuple[UUID, UUID, UUID]
) -> None:
    uow.db.distance = 500.0
    with pytest.raises(InvalidInputError) as info:
        await service.complete(omar(), working[1], photo(key="uploads/x.jpg", age_s=10_000))  # type: ignore[arg-type]
    assert (info.value.code, info.value.field) == (VALIDATION_FAILED, "media_key")


async def test_c4_someone_elses_key_is_403(
    uow: FakeUow, service: WorkOrderService, working: tuple[UUID, UUID, UUID]
) -> None:
    uow.db.distance = 500.0
    with pytest.raises(ForbiddenError) as info:
        await service.complete(omar(), working[1], photo(owner=uuid4(), age_s=10_000))  # type: ignore[arg-type]
    assert info.value.code == MEDIA_KEY_NOT_OWNED


async def test_c5_future_captured_at_is_422_validation(
    uow: FakeUow, service: WorkOrderService, working: tuple[UUID, UUID, UUID]
) -> None:
    uow.db.distance = 500.0
    with pytest.raises(InvalidInputError) as info:
        await service.complete(omar(), working[1], photo(age_s=-61))  # type: ignore[arg-type]
    assert (info.value.code, info.value.field) == (VALIDATION_FAILED, "captured_at")


async def test_c5_small_clock_skew_is_allowed(
    uow: FakeUow, service: WorkOrderService, working: tuple[UUID, UUID, UUID]
) -> None:
    view = await service.complete(omar(), working[1], photo(age_s=-60))  # type: ignore[arg-type]
    assert view.ticket_status is S.RESOLVED


async def test_c6_photo_older_than_10_min_is_photo_too_old(
    uow: FakeUow, service: WorkOrderService, working: tuple[UUID, UUID, UUID]
) -> None:
    uow.db.distance = 500.0
    with pytest.raises(InvalidInputError) as info:
        await service.complete(omar(), working[1], photo(age_s=PHOTO_MAX_AGE_S + 1))  # type: ignore[arg-type]
    assert (info.value.code, info.value.field) == (PHOTO_TOO_OLD, "captured_at")


async def test_c7_outside_geofence_rounds_only_the_answer(
    uow: FakeUow, service: WorkOrderService, working: tuple[UUID, UUID, UUID]
) -> None:
    uow.db.distance = 50.04  # rounds to 50.0 but is over the limit
    with pytest.raises(InvalidInputError) as info:
        await service.complete(omar(), working[1], photo())  # type: ignore[arg-type]
    err = info.value
    assert (err.code, err.field) == (OUTSIDE_GEOFENCE, "capture_location")
    assert err.extensions == {"distance_m": 50.0}
    assert (
        err.detail == "The completion photo was taken 50.0 m from the ticket location (limit 50 m)."
    )


def test_geofence_detail_text() -> None:
    assert geofence_detail(63.4) == (
        "The completion photo was taken 63.4 m from the ticket location (limit 50 m)."
    )


async def test_c8_duplicate_key_is_422_media_key_and_rolls_back(
    uow: FakeUow,
    service: WorkOrderService,
    notifier: RecordingNotifier,
    working: tuple[UUID, UUID, UUID],
) -> None:
    p = photo()
    uow.db.media[p.media_key] = (uuid4(), uuid4(), PIN, NOW, OMAR)
    with pytest.raises(InvalidInputError) as info:
        await service.complete(omar(), working[1], p)  # type: ignore[arg-type]
    assert (info.value.code, info.value.field) == (VALIDATION_FAILED, "media_key")
    assert uow.db.tickets[working[0]].status is S.IN_PROGRESS
    assert uow.db.work_orders[working[1]].status is WorkOrderStatus.ACTIVE
    assert notifier.sent == []


async def test_completion_push_failure_does_not_fail(
    uow: FakeUow, working: tuple[UUID, UUID, UUID]
) -> None:
    service = WorkOrderService(uow, FakeMine(), RecordingNotifier(fail=True), clock=lambda: NOW)
    view = await service.complete(omar(), working[1], photo())  # type: ignore[arg-type]
    assert view.ticket_status is S.RESOLVED
