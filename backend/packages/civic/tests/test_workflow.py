"""P5-01 R2: workflow ports and the push outbox (architecture.md §20.1, §20.6)."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Mapping
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import Any
from uuid import UUID, uuid4

import pytest

from civic.domain.notifications import CivicPush, OutgoingPush
from civic.domain.workflow import Actor, PushOutbox

TICKET = uuid4()


class RecordingNotifier:
    def __init__(self, fail_for: set[UUID] | None = None, error: BaseException | None = None):
        self.sent: list[dict[str, Any]] = []
        self.fail_for = fail_for or set()
        self.error = error

    async def push(
        self,
        *,
        user_id: UUID,
        template: str,
        params: Mapping[str, str],
        deep_link: str,
        dedupe_key: str,
    ) -> None:
        if self.error is not None:
            raise self.error
        if user_id in self.fail_for:
            raise ConnectionError("redis down")
        self.sent.append({"user_id": user_id, "template": template, "dedupe_key": dedupe_key})


def _push(user: UUID, template: str = "TICKET_RESOLVED") -> OutgoingPush:
    return OutgoingPush(
        user_id=user,
        push=CivicPush(template, {"ticket_ref": "CP-1", "ticket_id": str(TICKET)}, "x"),
        dedupe_key=f"{template}:{TICKET}:RESOLVED:{user}",
        ticket_id=TICKET,
    )


class FakeTx:
    def __init__(self) -> None:
        self.committed = False


class FakeUnitOfWork:
    """A UnitOfWork like SqlUnitOfWork: commit on normal exit, rollback on an exception."""

    def __init__(self) -> None:
        self.events: list[str] = []

    def begin(self) -> AbstractAsyncContextManager[FakeTx]:
        return self._tx()

    @asynccontextmanager
    async def _tx(self) -> AsyncIterator[FakeTx]:
        tx = FakeTx()
        try:
            yield tx
        except BaseException:
            self.events.append("rollback")
            raise
        self.events.append("commit")


def test_actor_system_has_no_user() -> None:
    assert Actor(None, "SYSTEM").user_id is None


async def test_flush_publishes_in_order_and_empties() -> None:
    a, b = uuid4(), uuid4()
    outbox = PushOutbox()
    outbox.add(_push(a), _push(b, "TICKET_UPDATED"))
    notifier = RecordingNotifier()
    await outbox.flush(notifier)
    assert [s["user_id"] for s in notifier.sent] == [a, b]
    assert outbox.items == []
    await outbox.flush(notifier)  # nothing twice
    assert len(notifier.sent) == 2


async def test_flush_never_raises_and_logs_without_pii(caplog: pytest.LogCaptureFixture) -> None:
    a, b = uuid4(), uuid4()
    outbox = PushOutbox()
    outbox.add(_push(a), _push(b))
    notifier = RecordingNotifier(fail_for={a})
    with caplog.at_level(logging.WARNING, logger="civic.workflow"):
        await outbox.flush(notifier)  # must not raise
    assert [s["user_id"] for s in notifier.sent] == [b]  # the rest still go out
    record = next(r for r in caplog.records if r.getMessage() == "push not queued")
    assert record.__dict__["template"] == "TICKET_RESOLVED"
    assert record.__dict__["ticket_id"] == str(TICKET)
    assert str(a) not in caplog.text


async def test_flush_lets_cancellation_propagate() -> None:
    outbox = PushOutbox()
    outbox.add(_push(uuid4()))
    with pytest.raises(asyncio.CancelledError):
        await outbox.flush(RecordingNotifier(error=asyncio.CancelledError()))


async def test_pattern_pushes_collected_in_the_block_flushed_after_commit() -> None:
    uow = FakeUnitOfWork()
    notifier = RecordingNotifier()
    outbox = PushOutbox()
    user = uuid4()
    async with uow.begin():
        outbox.add(_push(user))
        assert notifier.sent == []  # nothing published inside the transaction
    assert uow.events == ["commit"]
    await outbox.flush(notifier)
    assert [s["user_id"] for s in notifier.sent] == [user]


async def test_pattern_rollback_never_reaches_flush() -> None:
    uow = FakeUnitOfWork()
    notifier = RecordingNotifier()
    outbox = PushOutbox()

    async def handle() -> None:  # the use-case pattern: block, then flush after COMMIT
        async with uow.begin():
            outbox.add(_push(uuid4()))
            raise RuntimeError("statement failed")
        await outbox.flush(notifier)

    with pytest.raises(RuntimeError):
        await handle()
    assert uow.events == ["rollback"]
    assert notifier.sent == []
