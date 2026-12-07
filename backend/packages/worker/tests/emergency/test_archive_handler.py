"""``emergency.archive`` handler on fakes (P4-03 R1-R3, R10): one :class:`ArchiveWrite` per event
type, permanent failures, trail order and deletion, scrub, dead-letter log, factory, settings.
No database, no Redis."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import UUID, uuid4

import pytest

from citypulse_common.streams import Envelope
from emergency.adapters.archive_repository import ArchiveWrite, TrackRow
from emergency.domain.alerts import Alert, AlertStatus, Branch, CallStatus, Priority, TrailPoint
from emergency.domain.events import (
    ActorRole,
    alert_closed,
    audio_attached,
    build_event,
    call_requested,
    call_status,
    received,
    status_changed,
)
from worker.emergency import CONCURRENCY_ENV, archive_concurrency
from worker.emergency.archive import (
    GROUP,
    STREAM,
    build_archive_consumer,
    handle_archive,
    log_dead,
    plan,
    scrub,
)
from worker.emergency.purge import (
    INTERVAL_ENV,
    TIMER_NAME,
    build_purge_timer,
    purge_interval,
    purge_once,
)
from worker.runtime import HandlerContext, PermanentError

T0 = datetime(2026, 12, 8, 10, 0, 0, tzinfo=UTC)
PHONE = "+201000000003"
REPORTER = "11111111-1111-4111-8111-111111111111"
DINA = "22222222-2222-4222-8222-222222222222"
CALL = "33333333-3333-4333-8333-333333333333"


def make_alert(**overrides: Any) -> Alert:
    values: dict[str, Any] = {
        "id": str(uuid4()),
        "reporter_id": REPORTER,
        "reporter_phone": PHONE,
        "reporter_kyc_status": "VERIFIED",
        "branch": Branch.AMBULANCE,
        "sub_type": "UNCONSCIOUS",
        "priority": Priority.P1,
        "status": AlertStatus.RECEIVED,
        "lat": 30.0444,
        "lng": 31.2357,
        "accuracy_m": 8.0,
        "created_at": T0,
    }
    values.update(overrides)
    return Alert(**values)


def envelope(event: Any, alert: Alert, seq: int, at: datetime = T0) -> Envelope:
    built = build_event(event.type, alert, seq, event.detail)
    return Envelope(type=built.type, producer=built.producer, data=built.data, occurred_at=at)


@dataclass
class FakeRepo:
    writes: list[ArchiveWrite] = field(default_factory=list)
    fail: bool = False

    async def apply(self, write: ArchiveWrite) -> None:
        if self.fail:
            raise RuntimeError("database down")
        self.writes.append(write)


@dataclass
class FakeTrails:
    points: dict[str, list[TrailPoint]] = field(default_factory=dict)
    calls: list[tuple[str, str]] = field(default_factory=list)

    async def read(self, alert_id: str) -> list[TrailPoint]:
        self.calls.append(("read", alert_id))
        return list(self.points.get(alert_id, []))

    async def delete(self, alert_id: str) -> None:
        self.calls.append(("delete", alert_id))
        self.points.pop(alert_id, None)


def ctx(entry_id: str = "1700000000000-0") -> HandlerContext:
    return HandlerContext(
        engine=cast(Any, None),
        redis=cast(Any, None),
        logger=logging.getLogger("worker.emergency"),
        entry_id=entry_id,
    )


# ------------------------------------------------------------------ plan per event type
def test_alert_received_writes_parent_and_history() -> None:
    alert = make_alert()
    write = plan(envelope(received(alert), alert, 1), "1-0")
    assert write.seq == 1
    assert write.source_event_id == "1-0"
    snap = write.snapshot
    assert snap.id == UUID(alert.id)
    assert snap.reporter_phone == PHONE  # the archive keeps it (D4-7 purges it later)
    assert (snap.lat, snap.lng) == (30.0444, 31.2357)
    assert snap.status == "RECEIVED"
    assert snap.created_at == T0
    assert write.history is not None
    assert write.history.from_status is None
    assert write.history.to_status == "RECEIVED"
    assert write.history.actor_id == UUID(REPORTER)
    assert write.history.changed_at == T0
    assert write.audit is None
    assert write.call is None
    assert write.track is None


@pytest.mark.parametrize(
    ("to_status", "action"),
    [
        (AlertStatus.ACKNOWLEDGED, "EMERGENCY_ACKNOWLEDGE"),
        (AlertStatus.DISPATCHED, "EMERGENCY_DISPATCH"),
        (AlertStatus.ON_SCENE, "EMERGENCY_ON_SCENE"),
        (AlertStatus.CLOSED, "EMERGENCY_CLOSE"),
        (AlertStatus.FALSE_ALARM, "EMERGENCY_FALSE_ALARM"),
    ],
)
def test_dispatcher_status_change_is_audited(to_status: AlertStatus, action: str) -> None:
    alert = make_alert(status=to_status, handled_by=DINA)
    event = status_changed(
        AlertStatus.RECEIVED, to_status, DINA, ActorRole.DISPATCHER, note="Patient +201000000003"
    )
    at = T0 + timedelta(seconds=30)
    write = plan(envelope(event, alert, 3, at), "5-0")
    assert write.history is not None
    assert write.history.to_status == to_status.value
    assert write.audit is not None
    assert write.audit.action == action
    assert write.audit.actor_id == UUID(DINA)
    assert write.audit.target_id == alert.id
    assert write.audit.details == {"from_status": "RECEIVED", "to_status": to_status.value}
    assert write.audit.created_at == at
    assert PHONE not in json.dumps(write.audit.details)  # never the note


def test_citizen_and_system_changes_are_not_audited() -> None:
    alert = make_alert(status=AlertStatus.CANCELLED)
    for role in (ActorRole.CITIZEN, ActorRole.SYSTEM):
        event = status_changed(AlertStatus.RECEIVED, AlertStatus.CANCELLED, REPORTER, role)
        write = plan(envelope(event, alert, 2), "2-0")
        assert write.history is not None
        assert write.audit is None


def called(alert: Alert, status: CallStatus, **extra: Any) -> Alert:
    return alert.with_fields(
        {
            "call_id": CALL,
            "call_status": status,
            "call_dispatcher_id": DINA,
            "call_requested_at": T0,
            **extra,
        }
    )


def test_call_requested_inserts_the_call_and_audits() -> None:
    alert = called(make_alert(), CallStatus.QUEUED)
    write = plan(envelope(call_requested(alert), alert, 4), "7-0")
    assert write.call is not None
    assert write.call.insert_only
    assert (write.call.id, write.call.status, write.call.requested_at) == (
        UUID(CALL),
        "QUEUED",
        T0,
    )
    assert write.audit is not None
    assert write.audit.action == "EMERGENCY_CALL"
    assert write.audit.actor_id == UUID(DINA)
    assert write.audit.details == {"call_id": CALL}
    assert write.history is None


def test_call_status_upserts_with_duration() -> None:
    alert = called(
        make_alert(),
        CallStatus.COMPLETED,
        call_answered_at=T0 + timedelta(seconds=3),
        call_ended_at=T0 + timedelta(seconds=8),
    )
    write = plan(envelope(call_status(alert), alert, 7), "9-0")
    assert write.call is not None
    assert not write.call.insert_only
    assert write.call.status == "COMPLETED"
    assert write.call.duration_sec == 5
    assert write.call.answered_at == T0 + timedelta(seconds=3)
    assert write.audit is None
    assert write.history is None


def test_audio_attached_is_parent_only() -> None:
    alert = make_alert(audio_key="sos/x/audio.m4a")
    write = plan(envelope(audio_attached("sos/x/audio.m4a"), alert, 2), "3-0")
    assert write.snapshot.audio_key == "sos/x/audio.m4a"
    assert (write.history, write.call, write.audit, write.track) == (None, None, None, None)


def point(seq: int, second: int, lat: float = 30.0) -> TrailPoint:
    return TrailPoint(
        seq=seq, lat=lat, lng=31.0 + seq / 1000, acc=5.0, ts=T0 + timedelta(seconds=second)
    )


def test_alert_closed_builds_the_track_in_seq_then_ts_order() -> None:
    alert = make_alert(status=AlertStatus.CLOSED, closed_at=T0 + timedelta(minutes=5))
    trail = [point(2, 6), point(0, 0), point(1, 4), point(1, 3)]  # seq 1 twice: ts decides
    write = plan(envelope(alert_closed(AlertStatus.CLOSED), alert, 9), "11-0", trail)
    track = write.track
    assert track is not None
    assert track.point_count == 4
    assert [lng for lng, _ in track.points] == [31.0, 31.001, 31.001, 31.002]
    assert (track.started_at, track.ended_at) == (T0, T0 + timedelta(seconds=6))
    assert track.ewkt().startswith("SRID=4326;LINESTRING(31.0 30.0, ")


def test_one_point_is_used_twice_and_none_gives_no_track() -> None:
    alert = make_alert(status=AlertStatus.CLOSED)
    one = plan(envelope(alert_closed(AlertStatus.CLOSED), alert, 3), "1-0", [point(0, 0)])
    assert one.track is not None
    assert one.track.point_count == 1
    assert len(one.track.points) == 2
    none = plan(envelope(alert_closed(AlertStatus.CLOSED), alert, 3), "1-0", [])
    assert none.track is None
    with pytest.raises(ValueError, match="2 points"):
        TrackRow(points=((1.0, 2.0),), point_count=1, started_at=T0, ended_at=T0)


# ------------------------------------------------------------------ permanent failures
def _good() -> Envelope:
    alert = make_alert()
    return envelope(received(alert), alert, 1)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d.pop("seq"),
        lambda d: d.update(seq=0),
        lambda d: d.update(seq="1"),
        lambda d: d.update(seq=True),
        lambda d: d.pop("snapshot"),
        lambda d: d.update(snapshot="x"),
        lambda d: d.update(detail=None),
        lambda d: d.update(emergency_id=str(uuid4())),
        lambda d: d["snapshot"].update(id="nope"),
        lambda d: d["snapshot"].update(status="LOST"),
        lambda d: d["snapshot"].update(branch="NAVY"),
        lambda d: d["snapshot"].update(reporter_kyc_status="MAYBE"),
        lambda d: d["snapshot"].update(created_at="yesterday"),
        lambda d: d["snapshot"].update(created_at="2026-12-08T10:00:00"),
        lambda d: d["snapshot"].update(initial_location={"lat": "x", "lng": 1}),
        lambda d: d["snapshot"].pop("reporter_id"),
        lambda d: d["snapshot"].update(reporter_phone=12),
        lambda d: d["detail"].update(to_status="NOPE"),
    ],
)
def test_malformed_payloads_are_permanent(mutate: Any) -> None:
    good = _good()
    data = json.loads(json.dumps(good.data))
    mutate(data)
    bad = Envelope(type=good.type, producer="emergency", data=data)
    with pytest.raises(PermanentError):
        plan(bad, "1-0")


def test_unknown_type_and_bad_call_payloads_are_permanent() -> None:
    good = _good()
    with pytest.raises(PermanentError):
        plan(Envelope(type="ALERT_EXPLODED", producer="emergency", data=good.data), "1-0")
    alert = called(make_alert(), CallStatus.QUEUED)
    for detail in ({}, {"call": "x"}, {"call": {"call_id": CALL}}):
        built = build_event(call_requested(alert).type, alert, 2, detail)
        with pytest.raises(PermanentError):
            plan(Envelope(type=built.type, producer="emergency", data=built.data), "1-0")
    status_changed_without_from = envelope(received(alert), alert, 2)
    status_changed_without_from.data["detail"] = {"to_status": "ACKNOWLEDGED"}
    with pytest.raises(PermanentError):
        plan(
            Envelope(
                type="STATUS_CHANGED", producer="emergency", data=status_changed_without_from.data
            ),
            "1-0",
        )


def test_permanent_error_messages_hold_no_values() -> None:
    good = _good()
    data = json.loads(json.dumps(good.data))
    data["snapshot"]["reporter_phone"] = 201000000003
    with pytest.raises(PermanentError) as caught:
        plan(Envelope(type=good.type, producer="emergency", data=data), "1-0")
    assert "201000000003" not in str(caught.value)


# ------------------------------------------------------------------ handler
async def test_handler_applies_and_deletes_the_trail_after_commit(caplog: Any) -> None:
    alert = make_alert(status=AlertStatus.CLOSED)
    repo, trails = FakeRepo(), FakeTrails({alert.id: [point(0, 0), point(1, 3)]})
    event = envelope(alert_closed(AlertStatus.CLOSED), alert, 6, at=datetime.now(UTC))
    with caplog.at_level(logging.INFO, logger="worker.emergency"):
        write = await handle_archive(event, ctx("42-0"), repository=repo, trails=trails)
    assert repo.writes == [write]
    assert write.source_event_id == "42-0"
    assert trails.calls == [("read", alert.id), ("delete", alert.id)]
    (line,) = [r for r in caplog.records if r.getMessage() == "emergency archive done"]
    assert line.type == "ALERT_CLOSED"
    assert line.seq == 6
    assert line.track_points == 2
    assert line.lag_ms >= 0
    assert PHONE not in caplog.text
    assert "30.0" not in caplog.text


async def test_trail_is_kept_when_the_transaction_fails() -> None:
    alert = make_alert(status=AlertStatus.CLOSED)
    trails = FakeTrails({alert.id: [point(0, 0)]})
    event = envelope(alert_closed(AlertStatus.CLOSED), alert, 6)
    with pytest.raises(RuntimeError):
        await handle_archive(event, ctx(), repository=FakeRepo(fail=True), trails=trails)
    assert ("delete", alert.id) not in trails.calls
    assert trails.points[alert.id]


async def test_other_events_never_touch_the_trail() -> None:
    alert = make_alert()
    trails = FakeTrails()
    await handle_archive(
        envelope(received(alert), alert, 1), ctx(), repository=FakeRepo(), trails=trails
    )
    assert trails.calls == []


async def test_redelivered_close_after_delete_writes_no_track() -> None:
    alert = make_alert(status=AlertStatus.CLOSED)
    repo, trails = FakeRepo(), FakeTrails({alert.id: [point(0, 0), point(1, 3)]})
    event = envelope(alert_closed(AlertStatus.CLOSED), alert, 6)
    await handle_archive(event, ctx(), repository=repo, trails=trails)
    await handle_archive(event, ctx(), repository=repo, trails=trails)
    assert repo.writes[0].track is not None
    assert repo.writes[1].track is None


# ------------------------------------------------------------------ scrub / dead letters
def test_scrub_removes_the_phone_and_keeps_the_rest() -> None:
    fields = _good().to_fields()
    kept, delete = scrub(fields)
    assert not delete
    assert PHONE in fields["data"]
    assert PHONE not in json.dumps(dict(kept))
    data = json.loads(kept["data"])
    assert "reporter_phone" not in data["snapshot"]
    assert data["snapshot"]["id"] == data["emergency_id"]
    assert {k: v for k, v in kept.items() if k != "data"} == {
        k: v for k, v in fields.items() if k != "data"
    }


@pytest.mark.parametrize(
    "raw",
    [
        '{"snapshot": {"reporter_phone": "+201000000003"',  # not JSON
        '["+201000000003"]',  # JSON, not an object
        '"+201000000003"',
    ],
)
def test_scrub_fails_closed(raw: str) -> None:
    kept, _ = scrub({"type": "ALERT_RECEIVED", "v": "1", "data": raw})
    assert "data" not in kept
    assert PHONE not in json.dumps(dict(kept))


def test_scrub_drops_a_snapshot_that_is_not_an_object() -> None:
    kept, _ = scrub({"data": json.dumps({"seq": 1, "snapshot": f"phone {PHONE}"})})
    assert json.loads(kept["data"]) == {"seq": 1}


async def test_dead_letter_log_holds_ids_only(caplog: Any) -> None:
    good = _good()
    with caplog.at_level(logging.ERROR, logger="worker.emergency"):
        await log_dead(good)
    (record,) = caplog.records
    assert record.getMessage() == "emergency archive dead-lettered"
    assert (record.emergency_id, record.type, record.seq) == (
        good.data["emergency_id"],
        "ALERT_RECEIVED",
        1,
    )
    assert PHONE not in caplog.text


# ------------------------------------------------------------------ factory / settings / purge
def test_consumer_factory() -> None:
    consumer = build_archive_consumer(concurrency=3, repository=FakeRepo())
    assert (
        (consumer.stream, consumer.group)
        == (STREAM, GROUP)
        == (
            "emergency.archive",
            "archive-workers",
        )
    )
    assert consumer.concurrency == consumer.batch == 3
    assert consumer.scrub is scrub
    assert consumer.on_dead is log_dead
    assert consumer.versions == frozenset({1})
    assert build_archive_consumer().concurrency == 4


def test_concurrency_setting() -> None:
    assert archive_concurrency({}) == 4
    assert archive_concurrency({CONCURRENCY_ENV: " 8 "}) == 8
    for bad in ("0", "-1", "x", "1.5", ""):
        with pytest.raises(ValueError, match=CONCURRENCY_ENV):
            archive_concurrency({CONCURRENCY_ENV: bad})


def test_purge_interval_setting() -> None:
    assert purge_interval({}) == 3600
    assert purge_interval({INTERVAL_ENV: "60"}) == 60
    for bad in ("0", "-5", "x", "nan"):
        with pytest.raises(ValueError, match=INTERVAL_ENV):
            purge_interval({INTERVAL_ENV: bad})


class FakePurger:
    def __init__(self, rows: int) -> None:
        self.rows, self.calls = rows, 0

    async def purge_phones(self) -> int:
        self.calls += 1
        return self.rows


async def test_purge_logs_the_count_only(caplog: Any) -> None:
    purger = FakePurger(3)
    with caplog.at_level(logging.INFO, logger="worker.emergency"):
        assert await purge_once(purger) == 3
    (record,) = caplog.records
    assert record.getMessage() == "emergency phones purged"
    assert record.rows == 3


async def test_purge_timer() -> None:
    purger = FakePurger(0)
    timer = build_purge_timer(purger, interval_s=120)
    assert (timer.name, timer.interval_s, timer.run_on_start) == (TIMER_NAME, 120, True)
    assert TIMER_NAME == "emergency.purge_phone"
    await timer.fn()
    assert purger.calls == 1
