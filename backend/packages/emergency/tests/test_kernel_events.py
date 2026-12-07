"""``emergency.archive`` events: envelope + ``data`` + every ``detail`` shape (§19.6, Table 4.8)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from citypulse_common.streams import Envelope
from emergency.domain import events
from emergency.domain.alerts import Alert, AlertStatus, CallStatus
from emergency.domain.events import ActorRole, ArchiveType

NOW = datetime(2026, 12, 7, 10, 0, 0, tzinfo=UTC)
Factory = Callable[..., Alert]

#: SAD Table 4.8 snapshot fields (+ every timestamp, §19.6).
SNAPSHOT_KEYS = {
    "id",
    "reporter_id",
    "reporter_phone",
    "reporter_kyc_status",
    "branch",
    "sub_type",
    "priority",
    "status",
    "initial_location",
    "audio_key",
    "handled_by",
    "created_at",
    "acknowledged_at",
    "dispatched_at",
    "on_scene_at",
    "closed_at",
}


def test_archive_types() -> None:
    assert [t.value for t in ArchiveType] == [
        "ALERT_RECEIVED",
        "STATUS_CHANGED",
        "AUDIO_ATTACHED",
        "CALL_REQUESTED",
        "CALL_STATUS",
        "ALERT_CLOSED",
    ]


def test_build_event_envelope_and_data(new_alert: Factory) -> None:
    alert = new_alert(seq=3)
    pending = events.received(alert)
    envelope = events.build_event(pending.type, alert, 1, pending.detail)
    assert envelope.type == "ALERT_RECEIVED"
    assert envelope.producer == "emergency"
    assert envelope.v == 1
    assert set(envelope.data) == {"emergency_id", "seq", "snapshot", "detail"}
    assert envelope.data["emergency_id"] == alert.id
    assert envelope.data["seq"] == 1
    snapshot = envelope.data["snapshot"]
    assert set(snapshot) == SNAPSHOT_KEYS
    assert snapshot["reporter_phone"] == alert.reporter_phone  # archive needs it (D4-7)
    assert snapshot["initial_location"] == {"lat": 30.0444, "lng": 31.2357}
    assert snapshot["created_at"] == "2026-12-07T10:00:00Z"
    assert snapshot["closed_at"] is None
    # survives the stream round trip
    assert Envelope.from_fields(envelope.to_fields()).data == envelope.data


def test_received_detail(new_alert: Factory) -> None:
    alert = new_alert()
    assert events.received(alert).detail == {
        "to_status": "RECEIVED",
        "actor_id": alert.reporter_id,
        "actor_role": "CITIZEN",
    }


def test_status_changed_detail() -> None:
    plain = events.status_changed(
        AlertStatus.RECEIVED, AlertStatus.ACKNOWLEDGED, "d-1", ActorRole.DISPATCHER
    )
    assert plain.type is ArchiveType.STATUS_CHANGED
    assert plain.detail == {
        "from_status": "RECEIVED",
        "to_status": "ACKNOWLEDGED",
        "actor_id": "d-1",
        "actor_role": "DISPATCHER",
    }
    noted = events.status_changed(
        AlertStatus.ON_SCENE,
        AlertStatus.CLOSED,
        "d-1",
        ActorRole.DISPATCHER,
        note="patient handed over",
        reason="r",
    )
    assert noted.detail["note"] == "patient handed over"
    assert noted.detail["reason"] == "r"


def test_audio_and_closed_details() -> None:
    assert events.audio_attached("sos/a/audio.m4a").detail == {"audio_key": "sos/a/audio.m4a"}
    assert events.alert_closed(AlertStatus.FALSE_ALARM).detail == {"final_status": "FALSE_ALARM"}


def test_call_details(new_alert: Factory) -> None:
    alert = new_alert(
        call_id="c-1",
        call_status=CallStatus.COMPLETED,
        call_dispatcher_id="d-1",
        call_requested_at=NOW,
        call_answered_at=NOW + timedelta(seconds=4),
        call_ended_at=NOW + timedelta(seconds=94, milliseconds=600),
    )
    assert events.call_requested(alert).detail == {
        "call": {
            "call_id": "c-1",
            "dispatcher_id": "d-1",
            "status": "QUEUED",
            "requested_at": "2026-12-07T10:00:00Z",
        }
    }
    status = events.call_status(alert)
    assert status.detail == {
        "call": {
            "call_id": "c-1",
            "dispatcher_id": "d-1",
            "status": "COMPLETED",
            "requested_at": "2026-12-07T10:00:00Z",
            "answered_at": "2026-12-07T10:00:04Z",
            "ended_at": "2026-12-07T10:01:34.600000Z",
            "duration_sec": 90,
        }
    }
    assert events.call_status(alert, "DECLINED").detail["reason"] == "DECLINED"
