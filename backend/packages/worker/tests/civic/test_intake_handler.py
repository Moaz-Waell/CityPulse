"""``civic.intake`` handler with fakes (P3-02 R1-R8): no database, no Redis, no storage.

``FakeRepo`` mimics the SQL adapter's rules: subscriber primary key ``(ticket_id, user_id)``,
``storage_key`` unique, ``intake_receipt_id`` unique, rollback when the block raises. Every
fake ticket counts as "within 30 m" unless it is marked ``far``. One ``events`` list records
locks, reads and writes, so the tests can check their order.
"""

from __future__ import annotations

import copy
import logging
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID, uuid4

import pytest
from redis.exceptions import ConnectionError as RedisConnectionError

from citypulse_common.streams import Envelope
from civic.adapters.media_inspector import StorageError
from civic.domain.dedup import LinkedMedia, NewTicket, UpvoteTarget, intake_lock_keys
from civic.domain.geo import LatLng, NearbyRow
from civic.domain.intake import GROUP, MESSAGE_TYPE, STREAM, IntakeMessage
from civic.domain.receipts import (
    CATEGORY_INACTIVE,
    INTAKE_FAILED,
    MEDIA_MISSING,
    UPVOTE_TARGET_CLOSED,
    Receipt,
    ReceiptStatus,
)
from civic.domain.tickets import OPEN_STATUSES, ticket_ref
from worker.civic import CONCURRENCY_ENV, intake_concurrency
from worker.civic.intake import (
    IntakeDeps,
    IntakeOutcome,
    build_intake_consumer,
    handle_intake,
    mark_dead,
)
from worker.runtime import HandlerContext, PermanentError

TAHRIR = LatLng(30.0444, 31.2357)
SARA = UUID("5a5a5a5a-0000-4000-8000-000000000001")
OMAR = UUID("5a5a5a5a-0000-4000-8000-000000000002")
POTHOLE, LIGHT, RETIRED = 1, 2, 9
_OPEN = {s.value for s in OPEN_STATUSES}


# ---------------------------------------------------------------- fakes
@dataclass
class Ticket:
    id: UUID
    receipt_id: UUID
    reporter_id: UUID
    category_id: int
    status: str = "SUBMITTED"
    upvote_count: int = 0
    far: bool = False
    subscribers: dict[UUID, str] = field(default_factory=dict)
    history: list[tuple[str | None, str, UUID, str]] = field(default_factory=list)


@dataclass
class State:
    tickets: dict[UUID, Ticket] = field(default_factory=dict)
    media: dict[str, tuple[UUID, UUID]] = field(default_factory=dict)  # key -> (ticket, by)

    def rows(self) -> tuple[int, int, int, int]:
        tickets = len(self.tickets)
        subs = sum(len(t.subscribers) for t in self.tickets.values())
        hist = sum(len(t.history) for t in self.tickets.values())
        return tickets, subs, hist, len(self.media)


class FakeTx:
    def __init__(self, repo: FakeRepo) -> None:
        self.repo = repo
        self.state = repo.state

    async def ticket_for_receipt(self, receipt_id: UUID) -> UUID | None:
        self.repo.events.append("tx.receipt")
        return self.repo.by_receipt(receipt_id)

    async def lock_target(self, ticket_id: UUID) -> UpvoteTarget | None:
        self.repo.events.append("tx.lock_target")
        t = self.state.tickets.get(ticket_id)
        return None if t is None else UpvoteTarget(t.id, t.category_id, t.status)

    async def find_open_nearby(
        self, *, lat: float, lng: float, category_id: int
    ) -> NearbyRow | None:
        self.repo.events.append(f"tx.nearby:{category_id}")
        for t in self.state.tickets.values():
            if t.category_id == category_id and t.status in _OPEN and not t.far:
                return NearbyRow(t.id, t.status, 10.0, t.upvote_count)
        return None

    async def merge(self, ticket_id: UUID, *, user_id: UUID, media_keys: Sequence[str]) -> bool:
        self.repo.events.append("tx.merge")
        t = self.state.tickets[ticket_id]
        if self.repo.close_before_merge:
            t.status = "CLOSED_VERIFIED"
        if t.status not in _OPEN:
            return False
        if user_id not in t.subscribers:
            t.subscribers[user_id] = "UPVOTE"
            t.upvote_count += 1
        self._link(ticket_id, user_id, media_keys)
        return True

    async def insert_ticket(self, ticket: NewTicket) -> UUID | None:
        self.repo.events.append("tx.insert")
        if self.repo.receipt_conflict_on_insert:
            self._add(ticket, uuid4())  # a concurrent writer won the receipt id
            return None
        if self.repo.by_receipt(ticket.receipt_id) is not None:
            return None
        return self._add(ticket, uuid4())

    def _add(self, ticket: NewTicket, ticket_id: UUID) -> UUID:
        t = Ticket(ticket_id, ticket.receipt_id, ticket.reporter_id, ticket.category_id)
        t.subscribers[ticket.reporter_id] = "REPORTER"
        t.history.append((None, "SUBMITTED", ticket.reporter_id, "CITIZEN"))
        self.state.tickets[ticket_id] = t
        self._link(ticket_id, ticket.reporter_id, ticket.media_keys)
        return ticket_id

    def _link(self, ticket_id: UUID, user_id: UUID, keys: Sequence[str]) -> None:
        for k in keys:
            self.state.media.setdefault(k, (ticket_id, user_id))


@dataclass
class FakeRepo:
    state: State = field(default_factory=State)
    categories: dict[int, bool] = field(
        default_factory=lambda: {POTHOLE: True, LIGHT: True, RETIRED: False}
    )
    events: list[str] = field(default_factory=list)
    locks: list[list[int]] = field(default_factory=list)
    close_before_merge: bool = False
    receipt_conflict_on_insert: bool = False
    #: Commit this ticket "from another delivery" right before the transaction starts.
    sneak_in: NewTicket | None = None

    def by_receipt(self, receipt_id: UUID) -> UUID | None:
        return next((t.id for t in self.state.tickets.values() if t.receipt_id == receipt_id), None)

    async def ticket_for_receipt(self, receipt_id: UUID) -> UUID | None:
        self.events.append("receipt")
        return self.by_receipt(receipt_id)

    async def ticket_with_media(self, media_keys: Sequence[str]) -> LinkedMedia | None:
        self.events.append("dead.media")
        for k in media_keys:
            if k in self.state.media:
                t = self.state.tickets[self.state.media[k][0]]
                return LinkedMedia(t.id, t.receipt_id)
        return None

    async def is_subscribed(self, ticket_id: UUID, user_id: UUID) -> bool:
        self.events.append("dead.subscribed")
        t = self.state.tickets.get(ticket_id)
        return t is not None and user_id in t.subscribers

    async def category_active(self, category_id: int) -> bool:
        self.events.append(f"category:{category_id}")
        return self.categories.get(category_id, False)

    async def upvote_target(self, ticket_id: UUID) -> UpvoteTarget | None:
        self.events.append("target")
        t = self.state.tickets.get(ticket_id)
        return None if t is None else UpvoteTarget(t.id, t.category_id, t.status)

    @asynccontextmanager
    async def transaction(self, lock_keys: Sequence[int]) -> AsyncIterator[FakeTx]:
        if self.sneak_in is not None:
            FakeTx(self)._add(self.sneak_in, uuid4())
            self.sneak_in = None
        self.events.append("lock")
        self.locks.append(list(lock_keys))
        before = copy.deepcopy(self.state)
        try:
            yield FakeTx(self)
        except BaseException:
            self.state.tickets, self.state.media = before.tickets, before.media
            raise
        self.events.append("commit")


@dataclass
class FakeReceipts:
    receipts: dict[UUID, Receipt] = field(default_factory=dict)
    fail: bool = False
    get_fails: bool = False

    async def get(self, receipt_id: UUID) -> Receipt | None:
        if self.get_fails:
            raise RedisConnectionError
        return self.receipts.get(receipt_id)

    def _put(self, rid: UUID, status: ReceiptStatus, tid: UUID | None, code: str | None) -> None:
        if self.fail:
            raise RedisConnectionError
        old = self.receipts.get(rid)
        reporter = None if old is None else old.reporter_id
        self.receipts[rid] = Receipt(rid, status, reporter, tid, code, None, None)

    async def mark_accepted(self, receipt_id: UUID, ticket_id: UUID) -> None:
        self._put(receipt_id, ReceiptStatus.ACCEPTED, ticket_id, None)

    async def mark_merged(self, receipt_id: UUID, ticket_id: UUID) -> None:
        self._put(receipt_id, ReceiptStatus.MERGED, ticket_id, None)

    async def mark_failed(self, receipt_id: UUID, failure_code: str) -> None:
        self._put(receipt_id, ReceiptStatus.FAILED, None, failure_code)

    def queued(self, rid: UUID, reporter: UUID) -> None:
        self.receipts[rid] = Receipt(rid, ReceiptStatus.QUEUED, reporter, None, None, None, None)


@dataclass
class FakeMedia:
    ready: bool = True
    error: Exception | None = None
    asked: list[tuple[str, ...]] = field(default_factory=list)

    async def all_ready(self, keys: Sequence[str]) -> bool:
        self.asked.append(tuple(keys))
        if self.error is not None:
            raise self.error
        return self.ready


@dataclass
class FakeNotifier:
    sent: list[dict[str, Any]] = field(default_factory=list)
    fail: bool = False

    async def push(self, **kwargs: Any) -> None:
        if self.fail:
            raise RedisConnectionError
        self.sent.append(kwargs)


@dataclass
class World:
    repo: FakeRepo = field(default_factory=FakeRepo)
    receipts: FakeReceipts = field(default_factory=FakeReceipts)
    media: FakeMedia = field(default_factory=FakeMedia)
    notifier: FakeNotifier = field(default_factory=FakeNotifier)

    @property
    def deps(self) -> IntakeDeps:
        return IntakeDeps(receipts=self.receipts, media=self.media, notifier=self.notifier)

    async def run(self, message: IntakeMessage | Envelope) -> IntakeOutcome:
        env = message if isinstance(message, Envelope) else envelope(message)
        return await handle_intake(env, ctx(), self.deps, repository=self.repo)


def ctx() -> HandlerContext:
    return HandlerContext(
        engine=cast(Any, None),
        redis=cast(Any, None),
        logger=logging.getLogger("worker.civic"),
        entry_id="1-0",
    )


def key(user: UUID) -> str:
    return f"uploads/{user}/{uuid4()}.jpg"


def report(
    user: UUID = SARA, category_id: int = POTHOLE, photos: int = 1, at: LatLng = TAHRIR
) -> IntakeMessage:
    return IntakeMessage(
        receipt_id=uuid4(),
        reporter_id=user,
        category_id=category_id,
        location=at,
        landmark_text="Near the metro exit",
        media_keys=tuple(key(user) for _ in range(photos)),
        upvote_ticket_id=None,
        submitted_at=datetime(2026, 12, 7, 10, 0, tzinfo=UTC),
    )


def upvote(target: UUID, user: UUID = OMAR, photos: int = 0) -> IntakeMessage:
    return IntakeMessage(
        receipt_id=uuid4(),
        reporter_id=user,
        category_id=None,
        location=TAHRIR,
        landmark_text=None,
        media_keys=tuple(key(user) for _ in range(photos)),
        upvote_ticket_id=target,
        submitted_at=datetime(2026, 12, 7, 10, 0, tzinfo=UTC),
    )


def envelope(message: IntakeMessage) -> Envelope:
    return Envelope(type=MESSAGE_TYPE, producer="civic", data=message.to_data())


# ---------------------------------------------------------------- outcomes
async def test_new_report_creates_ticket_and_pushes_accepted() -> None:
    w = World()
    msg = report()
    out = await w.run(msg)

    assert out.status is ReceiptStatus.ACCEPTED
    assert out.failure_code is None
    assert out.ticket_id is not None
    t = w.repo.state.tickets[out.ticket_id]
    assert (t.receipt_id, t.reporter_id, t.category_id, t.upvote_count) == (
        msg.receipt_id, SARA, POTHOLE, 0,
    )  # fmt: skip
    assert t.subscribers == {SARA: "REPORTER"}
    assert t.history == [(None, "SUBMITTED", SARA, "CITIZEN")]
    assert w.repo.state.media[msg.media_keys[0]] == (out.ticket_id, SARA)
    assert w.receipts.receipts[msg.receipt_id].status is ReceiptStatus.ACCEPTED
    assert w.notifier.sent == [
        {
            "user_id": SARA,
            "template": "REPORT_ACCEPTED",
            "params": {"ticket_ref": ticket_ref(out.ticket_id), "ticket_id": str(out.ticket_id)},
            "deep_link": f"citypulse://tickets/{out.ticket_id}",
            "dedupe_key": str(msg.receipt_id),
        }
    ]


async def test_locks_are_taken_first_in_kernel_order() -> None:
    w = World()
    await w.run(report())
    assert w.repo.locks == [intake_lock_keys(POTHOLE, TAHRIR.lat, TAHRIR.lng)]
    tx = w.repo.events[w.repo.events.index("lock") :]
    assert tx == ["lock", "tx.receipt", f"tx.nearby:{POTHOLE}", "tx.insert", "commit"]


async def test_second_report_merges_and_counts_one_upvote() -> None:
    w = World()
    first = await w.run(report(SARA))
    msg = report(OMAR, photos=2)
    out = await w.run(msg)

    assert out == IntakeOutcome.merged(cast(UUID, first.ticket_id))
    t = w.repo.state.tickets[cast(UUID, first.ticket_id)]
    assert t.upvote_count == 1
    assert t.subscribers == {SARA: "REPORTER", OMAR: "UPVOTE"}
    assert all(w.repo.state.media[k] == (t.id, OMAR) for k in msg.media_keys)
    assert w.receipts.receipts[msg.receipt_id].status is ReceiptStatus.MERGED
    assert w.notifier.sent[-1]["template"] == "REPORT_MERGED"
    assert len(w.repo.state.tickets) == 1


async def test_reporter_merging_into_own_ticket_keeps_upvote_count() -> None:
    w = World()
    first = await w.run(report(SARA))
    out = await w.run(report(SARA))
    assert out.status is ReceiptStatus.MERGED
    t = w.repo.state.tickets[cast(UUID, first.ticket_id)]
    assert (t.upvote_count, t.subscribers) == (0, {SARA: "REPORTER"})


async def test_repeat_upvote_counts_once() -> None:
    w = World()
    first = await w.run(report(SARA))
    tid = cast(UUID, first.ticket_id)
    for _ in range(2):
        assert (await w.run(upvote(tid, OMAR))).status is ReceiptStatus.MERGED
    assert w.repo.state.tickets[tid].upvote_count == 1


async def test_report_of_other_category_opens_new_ticket() -> None:
    w = World()
    await w.run(report(SARA, POTHOLE))
    out = await w.run(report(OMAR, LIGHT))
    assert out.status is ReceiptStatus.ACCEPTED
    assert len(w.repo.state.tickets) == 2


async def test_upvote_of_open_target_locks_target_category() -> None:
    w = World()
    first = await w.run(report(SARA, LIGHT))
    tid = cast(UUID, first.ticket_id)
    out = await w.run(upvote(tid, OMAR))
    assert out == IntakeOutcome.merged(tid)
    assert w.repo.locks[-1] == intake_lock_keys(LIGHT, TAHRIR.lat, TAHRIR.lng)
    assert "category:2" in w.repo.events
    assert "tx.lock_target" in w.repo.events


@pytest.mark.parametrize("photos", [0, 2])
async def test_upvote_of_unknown_target_fails_closed_without_category_check(photos: int) -> None:
    w = World()
    msg = upvote(uuid4(), OMAR, photos=photos)
    out = await w.run(msg)
    assert out == IntakeOutcome.failed(UPVOTE_TARGET_CLOSED)
    assert not any(e.startswith("category") for e in w.repo.events)
    assert "lock" not in w.repo.events
    assert w.repo.state.rows() == (0, 0, 0, 0)
    assert w.notifier.sent[-1]["params"] == {"failure_code": UPVOTE_TARGET_CLOSED}
    assert w.notifier.sent[-1]["deep_link"] == "citypulse://tickets"


async def test_upvote_of_closed_target_without_photos_fails() -> None:
    w = World()
    tid = cast(UUID, (await w.run(report(SARA))).ticket_id)
    w.repo.state.tickets[tid].status = "CLOSED_VERIFIED"
    rows = w.repo.state.rows()
    out = await w.run(upvote(tid, OMAR))
    assert out == IntakeOutcome.failed(UPVOTE_TARGET_CLOSED)
    assert w.repo.state.rows() == rows


async def test_upvote_of_closed_target_with_photos_reports_under_target_category() -> None:
    w = World()
    tid = cast(UUID, (await w.run(report(SARA, LIGHT))).ticket_id)
    w.repo.state.tickets[tid].status = "CLOSED_AUTO"
    out = await w.run(upvote(tid, OMAR, photos=1))
    assert out.status is ReceiptStatus.ACCEPTED
    assert out.ticket_id != tid
    new = w.repo.state.tickets[cast(UUID, out.ticket_id)]
    assert (new.category_id, new.reporter_id, new.upvote_count) == (LIGHT, OMAR, 0)


async def test_inactive_category_fails_before_any_lock() -> None:
    w = World()
    out = await w.run(report(category_id=RETIRED))
    assert out == IntakeOutcome.failed(CATEGORY_INACTIVE)
    assert "lock" not in w.repo.events
    assert w.repo.state.rows() == (0, 0, 0, 0)
    assert w.receipts.receipts.popitem()[1].failure_code == CATEGORY_INACTIVE


async def test_missing_media_fails_before_category_check() -> None:
    w = World(media=FakeMedia(ready=False))
    msg = report(photos=3)
    out = await w.run(msg)
    assert out == IntakeOutcome.failed(MEDIA_MISSING)
    assert w.media.asked == [msg.media_keys]
    assert w.repo.events == ["receipt"]
    assert w.notifier.sent[-1]["template"] == "REPORT_FAILED"


async def test_upvote_without_photos_skips_media_check() -> None:
    w = World()
    tid = cast(UUID, (await w.run(report(SARA))).ticket_id)
    w.media.asked.clear()
    await w.run(upvote(tid, OMAR))
    assert w.media.asked == []


# ---------------------------------------------------------------- retries and races
async def test_transient_storage_error_raises_and_writes_nothing() -> None:
    w = World(media=FakeMedia(error=StorageError("InternalError")))
    msg = report()
    with pytest.raises(StorageError):
        await w.run(msg)
    assert w.receipts.receipts == {}
    assert w.notifier.sent == []
    assert w.repo.state.rows() == (0, 0, 0, 0)


@pytest.mark.parametrize("broken", ["receipts", "notifier"])
async def test_redis_error_after_commit_raises_then_redelivery_is_a_noop(broken: str) -> None:
    w = World()
    msg = report()
    getattr(w, broken).fail = True
    with pytest.raises(RedisConnectionError):
        await w.run(msg)
    committed = w.repo.state.rows()
    assert committed == (1, 1, 1, 1)

    getattr(w, broken).fail = False
    out = await w.run(msg)  # redelivery
    assert out.status is ReceiptStatus.ACCEPTED
    assert w.repo.state.rows() == committed
    assert "lock" not in w.repo.events[w.repo.events.index("commit") + 1 :]
    assert [p["dedupe_key"] for p in w.notifier.sent] == [str(msg.receipt_id)]


async def test_merge_redelivery_after_redis_error_does_not_double_count() -> None:
    w = World()
    tid = cast(UUID, (await w.run(report(SARA))).ticket_id)
    msg = report(OMAR)
    w.notifier.fail = True
    with pytest.raises(RedisConnectionError):
        await w.run(msg)
    w.notifier.fail = False
    assert (await w.run(msg)) == IntakeOutcome.merged(tid)
    assert w.repo.state.tickets[tid].upvote_count == 1
    assert w.repo.state.rows() == (1, 2, 1, 2)


async def test_receipt_committed_by_concurrent_delivery_is_seen_under_lock() -> None:
    w = World()
    msg = report()
    w.repo.sneak_in = NewTicket(msg.receipt_id, SARA, POTHOLE, 30.0444, 31.2357, None, ())
    out = await w.run(msg)
    assert out.status is ReceiptStatus.ACCEPTED
    assert len(w.repo.state.tickets) == 1  # not merged into its own ticket
    assert "tx.nearby:1" not in w.repo.events


async def test_receipt_conflict_on_insert_rereads_and_accepts() -> None:
    w = World()
    w.repo.receipt_conflict_on_insert = True
    msg = report()
    out = await w.run(msg)
    assert out.status is ReceiptStatus.ACCEPTED
    assert out.ticket_id == w.repo.by_receipt(msg.receipt_id)


async def test_match_closed_before_merge_opens_new_ticket() -> None:
    w = World()
    first = cast(UUID, (await w.run(report(SARA))).ticket_id)
    w.repo.close_before_merge = True
    out = await w.run(report(OMAR))
    assert out.status is ReceiptStatus.ACCEPTED
    assert out.ticket_id != first
    assert w.repo.state.tickets[first].upvote_count == 0


async def test_target_closed_before_photo_less_upvote_merge_fails() -> None:
    w = World()
    tid = cast(UUID, (await w.run(report(SARA))).ticket_id)
    w.repo.close_before_merge = True
    assert (await w.run(upvote(tid, OMAR))) == IntakeOutcome.failed(UPVOTE_TARGET_CLOSED)
    assert len(w.repo.state.tickets) == 1


# ---------------------------------------------------------------- bad payloads
async def test_bad_payload_is_permanent() -> None:
    w = World()
    data = report().to_data() | {"category_id": "pothole"}
    with pytest.raises(PermanentError, match="category_id"):
        await w.run(Envelope(type=MESSAGE_TYPE, producer="civic", data=data))
    with pytest.raises(PermanentError, match="type"):
        await w.run(Envelope(type="civic.other", producer="civic", data=report().to_data()))
    assert w.repo.events == []


# ---------------------------------------------------------------- dead letters
async def test_on_dead_marks_intake_failed_and_pushes() -> None:
    w = World()
    msg = report()
    w.receipts.queued(msg.receipt_id, SARA)
    await mark_dead(envelope(msg), w.deps)
    r = w.receipts.receipts[msg.receipt_id]
    assert (r.status, r.failure_code) == (ReceiptStatus.FAILED, INTAKE_FAILED)
    assert w.notifier.sent == [
        {
            "user_id": SARA,
            "template": "REPORT_FAILED",
            "params": {"failure_code": INTAKE_FAILED},
            "deep_link": "citypulse://tickets",
            "dedupe_key": str(msg.receipt_id),
        }
    ]


async def test_on_dead_takes_reporter_from_receipt_when_payload_lacks_it() -> None:
    w = World()
    rid = uuid4()
    w.receipts.queued(rid, OMAR)
    await mark_dead(
        Envelope(type=MESSAGE_TYPE, producer="civic", data={"receipt_id": str(rid)}), w.deps
    )
    assert w.receipts.receipts[rid].failure_code == INTAKE_FAILED
    assert w.notifier.sent[0]["user_id"] == OMAR


async def test_on_dead_without_reporter_marks_receipt_but_does_not_push() -> None:
    w = World()
    rid = uuid4()
    await mark_dead(
        Envelope(type=MESSAGE_TYPE, producer="civic", data={"receipt_id": str(rid)}), w.deps
    )
    assert w.receipts.receipts[rid].failure_code == INTAKE_FAILED
    assert w.notifier.sent == []


async def test_on_dead_without_receipt_id_does_nothing() -> None:
    w = World()
    await mark_dead(Envelope(type=MESSAGE_TYPE, producer="civic", data={"x": 1}), w.deps)
    assert w.receipts.receipts == {}
    assert w.notifier.sent == []


async def test_on_dead_keeps_a_committed_receipt() -> None:
    w = World()
    msg = report()
    tid = uuid4()
    await w.receipts.mark_accepted(msg.receipt_id, tid)
    await mark_dead(envelope(msg), w.deps)
    assert w.receipts.receipts[msg.receipt_id].status is ReceiptStatus.ACCEPTED
    assert w.notifier.sent == []


async def committed_then_receipt_lost(w: World, msg: IntakeMessage) -> None:
    """The last delivery commits, then the receipt write fails (as if the worker died)."""
    w.receipts.queued(msg.receipt_id, msg.reporter_id)
    w.receipts.fail = True
    with pytest.raises(RedisConnectionError):
        await w.run(msg)
    w.receipts.fail = False


async def test_on_dead_a_photo_already_linked_means_merged() -> None:
    w = World()
    tid = cast(UUID, (await w.run(report(SARA))).ticket_id)
    msg = report(OMAR, photos=2)
    await committed_then_receipt_lost(w, msg)

    await mark_dead(envelope(msg), w.deps, w.repo)
    r = w.receipts.receipts[msg.receipt_id]
    assert (r.status, r.ticket_id, r.failure_code) == (ReceiptStatus.MERGED, tid, None)
    assert w.notifier.sent[-1]["template"] == "REPORT_MERGED"
    assert w.notifier.sent[-1]["user_id"] == OMAR
    assert w.repo.events[-1] == "dead.media"  # (a) decided; (b) and (c) not asked


async def test_on_dead_photo_less_upvote_with_subscription_means_merged() -> None:
    w = World()
    tid = cast(UUID, (await w.run(report(SARA))).ticket_id)
    msg = upvote(tid, OMAR)
    await committed_then_receipt_lost(w, msg)
    assert w.repo.state.tickets[tid].upvote_count == 1

    await mark_dead(envelope(msg), w.deps, w.repo)
    r = w.receipts.receipts[msg.receipt_id]
    assert (r.status, r.ticket_id) == (ReceiptStatus.MERGED, tid)
    assert w.repo.events[-2:] == ["dead.media", "dead.subscribed"]


async def test_on_dead_upvote_without_subscription_is_failed() -> None:
    w = World()
    tid = cast(UUID, (await w.run(report(SARA))).ticket_id)
    msg = upvote(tid, OMAR)  # never handled: nothing committed
    w.receipts.queued(msg.receipt_id, OMAR)
    await mark_dead(envelope(msg), w.deps, w.repo)
    assert w.receipts.receipts[msg.receipt_id].failure_code == INTAKE_FAILED
    assert w.repo.state.tickets[tid].upvote_count == 0


async def test_on_dead_new_ticket_found_by_receipt_id_means_accepted() -> None:
    w = World()
    msg = report()
    await committed_then_receipt_lost(w, msg)
    tid = w.repo.by_receipt(msg.receipt_id)
    # A payload that lost its photo keys: only (c), the receipt id, can find the ticket.
    data = {"receipt_id": str(msg.receipt_id), "reporter_id": str(SARA)}

    await mark_dead(Envelope(type=MESSAGE_TYPE, producer="civic", data=data), w.deps, w.repo)
    r = w.receipts.receipts[msg.receipt_id]
    assert (r.status, r.ticket_id) == (ReceiptStatus.ACCEPTED, tid)
    assert w.repo.events[-2:] == ["dead.media", "receipt"]  # (a) no keys, (b) not an upvote, (c)


async def test_on_dead_accepts_a_ticket_committed_by_the_last_delivery() -> None:
    w = World()
    msg = report()
    w.receipts.queued(msg.receipt_id, SARA)
    w.receipts.fail = True  # the last delivery committed, then could not write the receipt
    with pytest.raises(RedisConnectionError):
        await w.run(msg)
    w.receipts.fail = False
    tid = w.repo.by_receipt(msg.receipt_id)
    assert tid is not None

    await mark_dead(envelope(msg), w.deps, w.repo)
    r = w.receipts.receipts[msg.receipt_id]
    assert (r.status, r.ticket_id, r.failure_code) == (ReceiptStatus.ACCEPTED, tid, None)
    assert w.notifier.sent[-1]["template"] == "REPORT_ACCEPTED"


async def test_on_dead_marks_failed_when_the_ticket_lookup_fails() -> None:
    class BrokenRepo(FakeRepo):
        async def ticket_for_receipt(self, receipt_id: UUID) -> UUID | None:
            raise ConnectionRefusedError

    w = World()
    msg = report()
    await mark_dead(envelope(msg), w.deps, BrokenRepo())
    assert w.receipts.receipts[msg.receipt_id].failure_code == INTAKE_FAILED


async def test_on_dead_never_raises() -> None:
    w = World(receipts=FakeReceipts(get_fails=True))
    await mark_dead(envelope(report()), w.deps)  # no exception
    w = World(notifier=FakeNotifier(fail=True))
    await mark_dead(envelope(report()), w.deps)


# ---------------------------------------------------------------- logs
async def test_one_log_line_with_exact_fields_and_no_location_or_keys(
    caplog: pytest.LogCaptureFixture,
) -> None:
    w = World()
    msg = report()
    with caplog.at_level(logging.INFO, logger="worker.civic"):
        out = await w.run(msg)
    lines = [r for r in caplog.records if r.getMessage() == "civic intake done"]
    assert len(lines) == 1
    rec = lines[0].__dict__
    assert rec["receipt_id"] == str(msg.receipt_id)
    assert rec["outcome"] == "ACCEPTED"
    assert rec["ticket_ref"] == ticket_ref(cast(UUID, out.ticket_id))
    assert isinstance(rec["duration_ms"], float)
    assert rec["lock_cells"] == 9
    dump = " ".join(f"{k}={v}" for k, v in rec.items() if k not in {"msg", "message"})
    for secret in (*msg.media_keys, "30.0444", "31.2357", "uploads/", "http"):
        assert secret not in dump


# ---------------------------------------------------------------- factory and settings
async def test_build_intake_consumer_wires_stream_group_and_on_dead() -> None:
    w = World()
    consumer = build_intake_consumer(w.deps, concurrency=6)
    assert (consumer.stream, consumer.group, consumer.concurrency) == (STREAM, GROUP, 6)
    assert consumer.batch == 6
    assert consumer.scrub is None
    assert consumer.on_dead is not None
    msg = report()
    w.receipts.queued(msg.receipt_id, SARA)
    await consumer.on_dead(envelope(msg))
    assert w.receipts.receipts[msg.receipt_id].failure_code == INTAKE_FAILED


def test_intake_concurrency() -> None:
    assert intake_concurrency({}) == 4
    assert intake_concurrency({CONCURRENCY_ENV: " 8 "}) == 8
    for bad in ("0", "-2", "four", "", "2.5"):
        with pytest.raises(ValueError, match=CONCURRENCY_ENV):
            intake_concurrency({CONCURRENCY_ENV: bad})
