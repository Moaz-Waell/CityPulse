"""P5-02 R1-R4: ``FeedbackService`` on fakes, one test per §20.4 branch (first failure answers).

Each refusal test sends a request that would also fail every later check, so it proves the order.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest

from civic.domain.access import (
    AUTH_ROLE_FORBIDDEN,
    DISPUTE_ALREADY_DECIDED,
    DISPUTE_EXISTS,
    MEDIA_KEY_NOT_OWNED,
    NOT_FOUND,
    NOT_TICKET_REPORTER,
    TICKET_INVALID_TRANSITION,
    TICKET_NOT_FOUND,
    CivicError,
    ConflictError,
    ForbiddenError,
    InvalidInputError,
    NotFoundError,
)
from civic.domain.feedback_service import (
    DISPUTE_ACCEPTED,
    DISPUTE_REJECTED,
    Decision,
    Dispute,
    DisputePhotoRow,
    DisputeRow,
    DisputeStatus,
    FeedbackService,
    check_rating,
    clean_comment,
    clean_reason,
)
from civic.domain.media import new_media_key
from civic.domain.ticket_reads import CursorKey, decode_cursor
from civic.domain.tickets import MediaType, TicketStatus
from civic.domain.work_orders import WorkOrderStatus
from civic_feedback_fakes import (
    FakeDisputes,
    FakeSigner,
    FeedbackDb,
    FeedbackUow,
    dispute_ticket,
    resolved,
)
from civic_workflow_fakes import (
    CITIZEN,
    MANAGER,
    NOW,
    FakeReads,
    RecordingNotifier,
    add_ticket,
    add_work_order,
    caller,
)

S = TicketStatus


class Harness:
    def __init__(self, *, notifier_fails: bool = False) -> None:
        self.db = FeedbackDb()
        self.uow = FeedbackUow(self.db)
        self.notifier = RecordingNotifier(fail=notifier_fails)
        self.disputes = FakeDisputes()
        self.reads = FakeReads(self.uow)  # type: ignore[arg-type]
        self.service = FeedbackService(
            self.uow,
            self.reads,  # type: ignore[arg-type]
            self.disputes,
            FakeSigner(),
            self.notifier,
        )

    @property
    def state(self) -> FeedbackDb:
        return self.uow.db


@pytest.fixture
def h() -> Harness:
    return Harness()


def reporter_and_upvoter(h: Harness, status: S = S.RESOLVED) -> tuple[Any, UUID, UUID, UUID]:
    """A ticket in ``status`` (RESOLVED: with its resolving work order) + reporter + upvoter."""
    rep, up = uuid4(), uuid4()
    t = add_ticket(h.db, S.SUBMITTED, reporter=rep, upvoters=(up,))
    if status is S.RESOLVED:
        wo = resolved(h.db, t).id
    else:
        h.db.tickets[t.id] = replace(t, status=status)
        wo = add_work_order(h.db, t, 1, WorkOrderStatus.COMPLETED).id
    return h.db.tickets[t.id], rep, up, wo


async def confirm(h: Harness, who: UUID, ticket_id: UUID, **kw: Any) -> Any:
    args: dict[str, Any] = {"speed_rating": 5, "quality_rating": 4, "comment": None} | kw
    return await h.service.confirm(caller(CITIZEN, who), ticket_id, **args)


async def dispute(h: Harness, who: UUID, ticket_id: UUID, **kw: Any) -> Dispute:
    args: dict[str, Any] = {"reason": "Still broken", "media_key": new_media_key(who, uuid4())}
    return await h.service.dispute(caller(CITIZEN, who), ticket_id, **(args | kw))


@contextmanager
def expect(exc: type[CivicError], code: str) -> Iterator[Any]:
    with pytest.raises(exc) as info:
        yield info
    assert info.value.code == code


# ---------------------------------------------------------------- input helpers
@pytest.mark.parametrize("value", [0, 6, -1, True])
def test_rating_outside_1_5_is_422(value: int) -> None:
    with pytest.raises(InvalidInputError) as info:
        check_rating("speed_rating", value)
    assert info.value.field == "speed_rating"


def test_comment_trimmed_empty_is_null_and_501_is_422() -> None:
    assert clean_comment("  ok  ") == "ok"
    assert clean_comment("   ") is None
    assert clean_comment(None) is None
    assert clean_comment("x" * 500) == "x" * 500
    with pytest.raises(InvalidInputError) as info:
        clean_comment("x" * 501)
    assert info.value.field == "comment"


@pytest.mark.parametrize("value", ["", "   ", "x" * 501])
def test_reason_must_be_1_to_500_after_trim(value: str) -> None:
    with pytest.raises(InvalidInputError) as info:
        clean_reason(value)
    assert info.value.field == "reason"
    assert clean_reason("  why  ") == "why"


# ---------------------------------------------------------------- R1 confirm
async def test_confirm_closes_verified_rates_the_resolving_work_order_and_tells_upvoters(
    h: Harness,
) -> None:
    t, rep, up, wo = reporter_and_upvoter(h)
    detail = await confirm(h, rep, t.id, comment="  Great job  ")
    assert detail.ticket.status == "CLOSED_VERIFIED"
    assert h.state.tickets[t.id].status is S.CLOSED_VERIFIED
    rating = h.state.ratings[wo]
    assert (rating.rated_by, rating.speed, rating.quality, rating.comment) == (
        rep,
        5,
        4,
        "Great job",
    )
    assert h.state.history[-1][1:5] == ("RESOLVED", "CLOSED_VERIFIED", rep, CITIZEN)
    assert h.notifier.who() == [("TICKET_UPDATED", up)]  # never the reporter (the actor)
    assert h.notifier.sent[0]["params"]["status"] == "CLOSED_VERIFIED"


async def test_confirm_rates_the_latest_completed_work_order(h: Harness) -> None:
    t, rep, _, first = reporter_and_upvoter(h)
    second = add_work_order(h.db, t, 2, WorkOrderStatus.COMPLETED)
    h.db.work_orders[second.id] = replace(second, completed_at=NOW + timedelta(hours=1))
    await confirm(h, rep, t.id)
    assert list(h.state.ratings) == [second.id]
    assert first not in h.state.ratings


async def test_confirm_unknown_ticket_is_404(h: Harness) -> None:
    with expect(NotFoundError, TICKET_NOT_FOUND):
        await confirm(h, uuid4(), uuid4(), speed_rating=9)


async def test_confirm_ticket_not_visible_is_404(h: Harness) -> None:
    t, _, _, _ = reporter_and_upvoter(h, S.SUBMITTED)
    with expect(NotFoundError, TICKET_NOT_FOUND):
        await confirm(h, uuid4(), t.id, speed_rating=9)


async def test_confirm_by_upvoter_is_403_before_ratings_and_status(h: Harness) -> None:
    t, _, up, _ = reporter_and_upvoter(h, S.SUBMITTED)
    with expect(ForbiddenError, NOT_TICKET_REPORTER):
        await confirm(h, up, t.id, speed_rating=9)


async def test_confirm_staff_never_reaches_the_ticket(h: Harness) -> None:
    t, _, _, _ = reporter_and_upvoter(h)
    with expect(NotFoundError, TICKET_NOT_FOUND):
        await h.service.confirm(
            caller(MANAGER), t.id, speed_rating=5, quality_rating=5, comment=None
        )


@pytest.mark.parametrize(
    ("kw", "field"),
    [
        ({"speed_rating": 0}, "speed_rating"),
        ({"quality_rating": 6}, "quality_rating"),
        ({"comment": "x" * 501}, "comment"),
    ],
)
async def test_confirm_bad_input_is_422_before_the_status(
    h: Harness, kw: dict[str, Any], field: str
) -> None:
    t, rep, _, _ = reporter_and_upvoter(h, S.SUBMITTED)
    with pytest.raises(InvalidInputError) as info:
        await confirm(h, rep, t.id, **kw)
    assert info.value.field == field


@pytest.mark.parametrize("status", [S.SUBMITTED, S.IN_PROGRESS, S.CLOSED_VERIFIED, S.REOPENED])
async def test_confirm_not_resolved_is_409_with_current_status(h: Harness, status: S) -> None:
    t, rep, _, _ = reporter_and_upvoter(h, status)
    with expect(ConflictError, TICKET_INVALID_TRANSITION) as info:
        await confirm(h, rep, t.id)
    assert info.value.extensions == {"current_status": status.value}
    assert h.state.ratings == {}


async def test_confirm_rating_race_is_409_and_rolls_back(h: Harness) -> None:
    t, rep, _, _ = reporter_and_upvoter(h)
    h.db.rating_race = True
    with expect(ConflictError, TICKET_INVALID_TRANSITION) as info:
        await confirm(h, rep, t.id)
    assert info.value.extensions == {"current_status": "RESOLVED"}
    assert h.state.tickets[t.id].status is S.RESOLVED
    assert h.notifier.sent == []
    assert h.uow.rollbacks == 1


async def test_confirm_push_failure_does_not_fail_the_request() -> None:
    h = Harness(notifier_fails=True)
    t, rep, _, _ = reporter_and_upvoter(h)
    detail = await confirm(h, rep, t.id)
    assert detail.ticket.status == "CLOSED_VERIFIED"


# ---------------------------------------------------------------- R2 dispute
async def test_dispute_escalates_with_an_open_dispute_and_sends_no_push(h: Harness) -> None:
    t, rep, _, wo = reporter_and_upvoter(h)
    key = new_media_key(rep, uuid4())
    d = await dispute(h, rep, t.id, reason="  Hole is back  ", media_key=key)
    assert (d.ticket_id, d.work_order_id, d.status, d.reason) == (
        t.id,
        wo,
        DisputeStatus.OPEN,
        "Hole is back",
    )
    assert (d.decided_at, d.decision_reason) == (None, None)
    assert h.state.tickets[t.id].status is S.DISPUTED_ESCALATED
    media_id, ticket_id, work_order_id, uploader = h.state.dispute_media[key]
    assert (ticket_id, work_order_id, uploader) == (t.id, wo, rep)
    assert h.state.disputes[d.id].photo_media_id == media_id
    assert h.state.disputes[d.id].raised_by == rep
    assert h.state.history[-1][1:5] == ("RESOLVED", "DISPUTED_ESCALATED", rep, CITIZEN)
    assert h.notifier.sent == []  # managers: console badge, no push (D-M3-31)


async def test_dispute_unknown_ticket_is_404(h: Harness) -> None:
    with expect(NotFoundError, TICKET_NOT_FOUND):
        await dispute(h, uuid4(), uuid4(), reason="")


async def test_dispute_by_upvoter_is_403(h: Harness) -> None:
    t, _, up, _ = reporter_and_upvoter(h, S.SUBMITTED)
    with expect(ForbiddenError, NOT_TICKET_REPORTER):
        await dispute(h, up, t.id, reason="", media_key="bad")


async def test_dispute_blank_reason_is_422_before_the_key(h: Harness) -> None:
    t, rep, _, _ = reporter_and_upvoter(h, S.SUBMITTED)
    with pytest.raises(InvalidInputError) as info:
        await dispute(h, rep, t.id, reason="  ", media_key="bad")
    assert info.value.field == "reason"


async def test_dispute_malformed_key_is_422(h: Harness) -> None:
    t, rep, _, _ = reporter_and_upvoter(h, S.SUBMITTED)
    with pytest.raises(InvalidInputError) as info:
        await dispute(h, rep, t.id, media_key="uploads/nope.jpg")
    assert info.value.field == "media_key"


async def test_dispute_someone_elses_key_is_403_before_dispute_exists(h: Harness) -> None:
    t, rep, _, wo = reporter_and_upvoter(h)
    await dispute(h, rep, t.id)  # now DISPUTE_EXISTS would also apply
    with expect(ForbiddenError, MEDIA_KEY_NOT_OWNED):
        await dispute(h, rep, t.id, media_key=new_media_key(uuid4(), uuid4()))
    assert wo


@pytest.mark.parametrize("status", [S.DISPUTED_ESCALATED, S.REOPENED, S.CLOSED_BY_MANAGER])
async def test_dispute_exists_is_checked_before_the_status(h: Harness, status: S) -> None:
    t, rep, _, _ = reporter_and_upvoter(h)
    await dispute(h, rep, t.id)
    h.uow.db.tickets[t.id] = replace(h.uow.db.tickets[t.id], status=status)
    with expect(ConflictError, DISPUTE_EXISTS):
        await dispute(h, rep, t.id)


@pytest.mark.parametrize("status", [S.SUBMITTED, S.IN_PROGRESS, S.CLOSED_VERIFIED])
async def test_dispute_not_resolved_is_409(h: Harness, status: S) -> None:
    t, rep, _, _ = reporter_and_upvoter(h, status)
    with expect(ConflictError, TICKET_INVALID_TRANSITION) as info:
        await dispute(h, rep, t.id)
    assert info.value.extensions == {"current_status": status.value}
    assert h.state.disputes == {}


async def test_dispute_key_already_stored_is_422_media_key(h: Harness) -> None:
    t, rep, _, _ = reporter_and_upvoter(h)
    key = new_media_key(rep, uuid4())
    h.db.media[key] = None  # type: ignore[assignment]  # the key is in ticket_media already
    with pytest.raises(InvalidInputError) as info:
        await dispute(h, rep, t.id, media_key=key)
    assert info.value.field == "media_key"
    assert h.state.tickets[t.id].status is S.RESOLVED


async def test_dispute_race_on_the_unique_index_is_409_dispute_exists(h: Harness) -> None:
    t, rep, _, _ = reporter_and_upvoter(h)
    h.db.dispute_race = True
    with expect(ConflictError, DISPUTE_EXISTS):
        await dispute(h, rep, t.id)
    assert h.state.dispute_media == {}  # rolled back with the dispute
    assert h.state.tickets[t.id].status is S.RESOLVED


# ---------------------------------------------------------------- R4 decision
async def open_dispute(h: Harness) -> tuple[Any, UUID, UUID, Dispute]:
    t, rep, up, _ = reporter_and_upvoter(h)
    d = await dispute(h, rep, t.id)
    return t, rep, up, d


@pytest.mark.parametrize(
    ("decision", "to", "outcome", "audit"),
    [
        (Decision.ACCEPT, S.REOPENED, DisputeStatus.ACCEPTED, DISPUTE_ACCEPTED),
        (Decision.REJECT, S.CLOSED_BY_MANAGER, DisputeStatus.REJECTED, DISPUTE_REJECTED),
    ],
)
async def test_decision_moves_the_ticket_audits_and_pushes(
    h: Harness, decision: Decision, to: S, outcome: DisputeStatus, audit: str
) -> None:
    t, rep, up, d = await open_dispute(h)
    mona = caller(MANAGER)
    decided = await h.service.decide(mona, d.id, decision, "  Checked on site  ")
    assert (decided.status, decided.decision_reason) == (outcome, "Checked on site")
    assert decided.decided_at is not None
    assert h.state.disputes[d.id].decided_by == mona.sub
    assert h.state.tickets[t.id].status is to
    assert h.state.history[-1][1:6] == (
        "DISPUTED_ESCALATED",
        to.value,
        mona.sub,
        MANAGER,
        "Checked on site",
    )
    assert h.state.audit[-1] == (
        mona.sub,
        audit,
        "dispute",
        str(d.id),
        {"ticket_id": str(t.id), "work_order_id": str(d.work_order_id)},
    )
    assert h.notifier.who() == [("DISPUTE_DECIDED", rep), ("TICKET_UPDATED", up)]
    assert h.notifier.sent[0]["params"]["decision"] == outcome.value
    assert h.notifier.sent[1]["params"]["status"] == to.value


async def test_decision_unknown_dispute_is_404_before_the_reason(h: Harness) -> None:
    with expect(NotFoundError, NOT_FOUND):
        await h.service.decide(caller(MANAGER), uuid4(), Decision.ACCEPT, "")


async def test_decision_blank_reason_is_422_before_already_decided(h: Harness) -> None:
    _, _, _, d = await open_dispute(h)
    await h.service.decide(caller(MANAGER), d.id, Decision.REJECT, "no")
    with pytest.raises(InvalidInputError) as info:
        await h.service.decide(caller(MANAGER), d.id, Decision.ACCEPT, "   ")
    assert info.value.field == "reason"


async def test_decision_twice_is_409_already_decided(h: Harness) -> None:
    _, _, _, d = await open_dispute(h)
    await h.service.decide(caller(MANAGER), d.id, Decision.ACCEPT, "fair")
    sent = len(h.notifier.sent)
    with expect(ConflictError, DISPUTE_ALREADY_DECIDED):
        await h.service.decide(caller(MANAGER), d.id, Decision.REJECT, "again")
    assert len(h.notifier.sent) == sent


async def test_decision_ticket_not_escalated_is_409_invalid_transition(h: Harness) -> None:
    t, _, _, d = await open_dispute(h)
    h.uow.db.tickets[t.id] = replace(h.uow.db.tickets[t.id], status=S.RESOLVED)
    with expect(ConflictError, TICKET_INVALID_TRANSITION) as info:
        await h.service.decide(caller(MANAGER), d.id, Decision.ACCEPT, "fair")
    assert info.value.extensions == {"current_status": "RESOLVED"}
    assert h.state.disputes[d.id].dispute.status is DisputeStatus.OPEN


async def test_decision_by_a_dispatcher_is_refused_by_the_state_machine(h: Harness) -> None:
    _, _, _, d = await open_dispute(h)
    with expect(ForbiddenError, AUTH_ROLE_FORBIDDEN):
        await h.service.decide(caller("DISPATCHER"), d.id, Decision.ACCEPT, "fair")


async def test_decision_locks_the_dispute_before_the_ticket(h: Harness) -> None:
    _, _, _, d = await open_dispute(h)
    await h.service.decide(caller(MANAGER), d.id, Decision.ACCEPT, "fair")
    assert h.uow.last is not None
    calls = h.uow.last.calls
    assert calls.index("lock_dispute") < calls.index("lock")


# ---------------------------------------------------------------- R3 list
def row(created_minutes: int, *, status: DisputeStatus = DisputeStatus.OPEN) -> DisputeRow:
    t = dispute_ticket()
    d = Dispute(
        uuid4(),
        t.id,
        uuid4(),
        status,
        "Still broken",
        NOW + timedelta(minutes=created_minutes),
        None,
        None,
    )
    return DisputeRow(dispute=d, crew_id=3, ticket=t, photo_media_id=uuid4())


def photo(
    r: DisputeRow, media_type: MediaType, *, media_id: UUID | None = None, minute: int = 0
) -> DisputePhotoRow:
    return DisputePhotoRow(
        id=media_id or uuid4(),
        ticket_id=r.ticket.id,
        work_order_id=None if media_type is MediaType.INITIAL else r.dispute.work_order_id,
        media_type=media_type,
        storage_key=f"uploads/{uuid4()}/{uuid4()}.jpg",
        captured_at=None,
        created_at=NOW + timedelta(minutes=minute),
    )


async def test_list_groups_before_after_and_dispute_photos_with_two_queries(h: Harness) -> None:
    a, b = row(1), row(2)
    photos = [
        photo(a, MediaType.INITIAL),
        photo(a, MediaType.INITIAL, minute=1),
        photo(a, MediaType.COMPLETION),
        photo(a, MediaType.DISPUTE, media_id=a.photo_media_id),
        photo(b, MediaType.INITIAL),
    ]
    h.disputes.rows, h.disputes.photo_rows = [a, b], photos
    page = await h.service.list_disputes()
    assert [i.dispute.id for i in page.items] == [b.dispute.id, a.dispute.id]  # newest first
    first = page.items[1]
    assert [p.id for p in first.photos.before] == [photos[0].id, photos[1].id]
    assert [p.id for p in first.photos.after] == [photos[2].id]
    assert first.photos.dispute is not None
    assert first.photos.dispute.id == a.photo_media_id
    assert first.photos.dispute.url.startswith("http://storage/")
    assert first.photos.before[0].media_type == "INITIAL"
    second = page.items[0]
    assert (len(second.photos.before), second.photos.after, second.photos.dispute) == (1, [], None)
    assert len(h.disputes.page_calls) == 1
    assert len(h.disputes.photo_calls) == 1
    assert page.next_cursor is None


async def test_list_defaults_to_open_and_filters_by_status(h: Harness) -> None:
    h.disputes.rows = [row(1), row(2, status=DisputeStatus.ACCEPTED)]
    assert len((await h.service.list_disputes()).items) == 1
    accepted = await h.service.list_disputes(DisputeStatus.ACCEPTED)
    assert [i.dispute.status for i in accepted.items] == [DisputeStatus.ACCEPTED]
    assert h.disputes.page_calls[0][0] is DisputeStatus.OPEN


async def test_list_pages_with_the_cursor(h: Harness) -> None:
    rows = [row(m) for m in range(5)]
    h.disputes.rows = rows
    first = await h.service.list_disputes(limit=2)
    assert [i.dispute.id for i in first.items] == [rows[4].dispute.id, rows[3].dispute.id]
    assert first.next_cursor is not None
    assert decode_cursor(first.next_cursor) == CursorKey(
        rows[3].dispute.created_at, rows[3].dispute.id
    )
    second = await h.service.list_disputes(limit=2, cursor=first.next_cursor)
    third = await h.service.list_disputes(limit=2, cursor=second.next_cursor)
    assert [i.dispute.id for i in third.items] == [rows[0].dispute.id]
    assert third.next_cursor is None
    assert h.disputes.page_calls[0][1] == 3  # limit + 1 to see a next page


async def test_list_empty_page_makes_no_photo_query(h: Harness) -> None:
    page = await h.service.list_disputes()
    assert (page.items, page.next_cursor) == ([], None)
    assert h.disputes.photo_calls == []


@pytest.mark.parametrize("limit", [0, 101])
async def test_list_limit_outside_1_100_is_422(h: Harness, limit: int) -> None:
    with pytest.raises(InvalidInputError) as info:
        await h.service.list_disputes(limit=limit)
    assert info.value.field == "limit"


async def test_list_bad_cursor_is_422(h: Harness) -> None:
    with pytest.raises(InvalidInputError) as info:
        await h.service.list_disputes(cursor="!!!")
    assert info.value.field == "cursor"


def test_stored_dispute_never_exposes_user_ids() -> None:
    fields = set(Dispute.__dataclass_fields__)
    assert not fields & {"raised_by", "decided_by", "reporter_id"}
