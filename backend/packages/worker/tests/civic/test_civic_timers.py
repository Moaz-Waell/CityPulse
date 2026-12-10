"""P5-02 R5/R6: ``civic.auto_close`` and ``civic.refresh_views`` on fakes, and their settings.

The 72 h threshold and the 200 cap are SQL; they are tested on PostGIS in
``civic/tests/test_feedback_repository.py`` and end to end in the integration test.
"""

from __future__ import annotations

import json
import logging
from uuid import UUID, uuid4

import pytest

from civic.domain.tickets import TicketStatus
from civic_workflow_fakes import FakeUow, RecordingNotifier, add_ticket
from worker.civic.auto_close import BATCH, AutoCloser
from worker.civic.timers import (
    AUTO_CLOSE_AFTER_ENV,
    AUTO_CLOSE_INTERVAL_ENV,
    MV_REFRESH_INTERVAL_ENV,
    TimerSettings,
)
from worker.civic.views import refresh_views_once

S = TicketStatus


class FakeDue:
    def __init__(self, ids: list[UUID]) -> None:
        self.ids = ids
        self.calls: list[tuple[float, int]] = []

    async def due(self, *, after_s: float, limit: int) -> list[UUID]:
        self.calls.append((after_s, limit))
        return self.ids[:limit]


def closer(uow: FakeUow, ids: list[UUID], notifier: RecordingNotifier) -> AutoCloser:
    return AutoCloser(FakeDue(ids), uow, notifier, after_s=120)


# ---------------------------------------------------------------- settings
def test_settings_defaults() -> None:
    assert TimerSettings.from_env({}) == TimerSettings(300.0, 259_200.0, 300.0)


def test_settings_demo_value() -> None:
    env = {
        AUTO_CLOSE_AFTER_ENV: "120",
        AUTO_CLOSE_INTERVAL_ENV: "30",
        MV_REFRESH_INTERVAL_ENV: " 60 ",
    }
    assert TimerSettings.from_env(env) == TimerSettings(30.0, 120.0, 60.0)


@pytest.mark.parametrize(
    "name", [AUTO_CLOSE_INTERVAL_ENV, AUTO_CLOSE_AFTER_ENV, MV_REFRESH_INTERVAL_ENV]
)
@pytest.mark.parametrize("raw", ["0", "-5", "abc", "inf", "nan"])
def test_settings_refuse_a_bad_value(name: str, raw: str) -> None:
    with pytest.raises(ValueError, match=name):
        TimerSettings.from_env({name: raw})


def test_settings_empty_value_means_the_default() -> None:
    """Compose passes ``${VAR:-default}``; an empty value set by hand falls back too."""
    assert TimerSettings.from_env({AUTO_CLOSE_AFTER_ENV: ""}).auto_close_after_s == 259_200.0


# ---------------------------------------------------------------- auto-close
async def test_auto_close_closes_as_system_and_tells_every_subscriber(
    caplog: pytest.LogCaptureFixture,
) -> None:
    uow, notifier = FakeUow(), RecordingNotifier()
    rep, up = uuid4(), uuid4()
    t = add_ticket(uow.db, S.RESOLVED, reporter=rep, upvoters=(up,))
    caplog.set_level(logging.INFO, logger="worker.civic")
    assert await closer(uow, [t.id], notifier).run_once() == 1
    assert uow.db.tickets[t.id].status is S.CLOSED_AUTO
    assert uow.db.history == [(t.id, "RESOLVED", "CLOSED_AUTO", None, "SYSTEM", None)]
    assert notifier.who() == [("TICKET_UPDATED", rep), ("TICKET_UPDATED", up)]
    assert {s["params"]["status"] for s in notifier.sent} == {"CLOSED_AUTO"}
    assert notifier.sent[0]["dedupe_key"] == f"TICKET_UPDATED:{t.id}:CLOSED_AUTO:{rep}"
    [record] = [r for r in caplog.records if r.getMessage() == "civic.auto_close run"]
    assert (record.timer, record.count) == ("civic.auto_close", 1)  # type: ignore[attr-defined]
    assert record.duration_ms >= 0  # type: ignore[attr-defined]
    line = json.dumps(record.__dict__, default=str)
    assert str(rep) not in line
    assert str(up) not in line


async def test_a_ticket_changed_after_the_selection_is_skipped() -> None:
    uow, notifier = FakeUow(), RecordingNotifier()
    confirmed = add_ticket(uow.db, S.RESOLVED)
    due = add_ticket(uow.db, S.RESOLVED)
    c = closer(uow, [confirmed.id, due.id], notifier)
    ids = await c.due_ids()
    # the reporter confirms between the selection and the lock
    from dataclasses import replace

    uow.db.tickets[confirmed.id] = replace(uow.db.tickets[confirmed.id], status=S.CLOSED_VERIFIED)
    assert [await c.close_one(i) for i in ids] == [False, True]
    assert uow.db.tickets[confirmed.id].status is S.CLOSED_VERIFIED
    assert uow.db.tickets[due.id].status is S.CLOSED_AUTO
    assert [h[0] for h in uow.db.history] == [due.id]


async def test_unknown_ids_are_skipped_and_counted_out() -> None:
    uow, notifier = FakeUow(), RecordingNotifier()
    assert await closer(uow, [uuid4()], notifier).run_once() == 0
    assert notifier.sent == []


async def test_at_most_200_per_run_with_the_configured_age() -> None:
    uow, notifier = FakeUow(), RecordingNotifier()
    tickets = [add_ticket(uow.db, S.RESOLVED).id for _ in range(BATCH + 5)]
    due = FakeDue(tickets)
    c = AutoCloser(due, uow, notifier, after_s=259_200)
    assert await c.run_once() == BATCH == 200
    assert due.calls == [(259_200, 200)]
    left = [t for t in tickets if uow.db.tickets[t].status is S.RESOLVED]
    assert len(left) == 5  # taken by the next run


async def test_a_push_error_does_not_undo_the_close() -> None:
    uow = FakeUow()
    t = add_ticket(uow.db, S.RESOLVED)
    assert await closer(uow, [t.id], RecordingNotifier(fail=True)).run_once() == 1
    assert uow.db.tickets[t.id].status is S.CLOSED_AUTO


async def test_a_database_error_propagates_to_the_timer_runner() -> None:
    class Broken(FakeDue):
        async def due(self, *, after_s: float, limit: int) -> list[UUID]:
            raise ConnectionError("db down")

    c = AutoCloser(Broken([]), FakeUow(), RecordingNotifier(), after_s=1)
    with pytest.raises(ConnectionError):
        await c.run_once()


# ---------------------------------------------------------------- refresh views
class FakeRefresher:
    def __init__(self, failing: set[str] | None = None) -> None:
        self.failing = failing or set()
        self.calls: list[str] = []

    async def refresh(self, view: str) -> None:
        self.calls.append(view)
        if view in self.failing:
            raise RuntimeError(f"secret row value in {view}")


async def test_refresh_runs_both_views_in_order(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="worker.civic")
    refresher = FakeRefresher()
    assert await refresh_views_once(refresher) == {
        "mv_defect_heatmap": True,
        "mv_response_times": True,
    }
    assert refresher.calls == ["mv_defect_heatmap", "mv_response_times"]
    records = [r for r in caplog.records if r.getMessage() == "civic.refresh_views view refreshed"]
    assert [r.view for r in records] == refresher.calls  # type: ignore[attr-defined]
    assert all(r.duration_ms >= 0 for r in records)  # type: ignore[attr-defined]


async def test_a_failing_first_view_does_not_stop_the_second(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="worker.civic")
    refresher = FakeRefresher({"mv_defect_heatmap"})
    done = await refresh_views_once(refresher)
    assert done == {"mv_defect_heatmap": False, "mv_response_times": True}
    [failed] = [r for r in caplog.records if r.getMessage() == "civic.refresh_views view failed"]
    assert (failed.view, failed.error) == ("mv_defect_heatmap", "RuntimeError")  # type: ignore[attr-defined]
    assert "secret" not in caplog.text  # class name only
