"""``Alert`` ⇄ hash and trail point ⇄ JSON (architecture.md §19.3; task R11 codec round trip)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest

from emergency.adapters.realtime.codec import (
    CorruptAlertError,
    decode_alert,
    decode_point,
    encode_alert,
    encode_fields,
    encode_point,
)
from emergency.domain.alerts import Alert, AlertStatus, Branch, CallStatus, Priority, TrailPoint

NOW = datetime(2026, 12, 7, 10, 0, 0, tzinfo=UTC)
Factory = Callable[..., Alert]


def test_minimal_alert_round_trip_writes_every_field(new_alert: Factory) -> None:
    alert = new_alert(accuracy_m=None)
    encoded = encode_alert(alert)
    assert list(encoded) == list(Alert.FIELDS)
    assert all(isinstance(v, str) for v in encoded.values())
    assert encoded["sub_type"] == ""
    assert encoded["accuracy_m"] == ""
    assert encoded["signal_lost"] == "0"
    assert encoded["created_at"] == "2026-12-07T10:00:00Z"
    assert decode_alert(encoded) == alert


def test_full_alert_round_trip(new_alert: Factory) -> None:
    alert = new_alert(
        branch=Branch.FIRE,
        sub_type="GAS_LEAK",
        priority=Priority.P1,
        status=AlertStatus.ON_SCENE,
        audio_key="sos/a/audio.m4a",
        handled_by="d-1",
        seq=9,
        acknowledged_at=NOW + timedelta(seconds=1),
        dispatched_at=NOW + timedelta(seconds=2),
        on_scene_at=NOW + timedelta(seconds=3, microseconds=250_000),
        signal_lost=True,
        call_id="c-1",
        call_status=CallStatus.IN_PROGRESS,
        call_dispatcher_id="d-1",
        call_requested_at=NOW,
        call_answered_at=NOW + timedelta(seconds=4),
        lat=-33.123456789,
        lng=151.987654321,
    )
    encoded = encode_alert(alert)
    assert encoded["signal_lost"] == "1"
    assert encoded["call_status"] == "IN_PROGRESS"
    decoded = decode_alert(encoded)
    assert decoded == alert
    assert decoded is not None
    assert decoded.lat == -33.123456789


def test_decoding_bytes_and_empty(new_alert: Factory) -> None:
    alert = new_alert()
    raw = {k.encode(): v.encode() for k, v in encode_alert(alert).items()}
    assert decode_alert(raw) == alert
    assert decode_alert({}) is None


def test_partial_fields_encode_none_as_empty() -> None:
    assert encode_fields(
        {"handled_by": None, "status": AlertStatus.CLOSED, "closed_at": NOW, "signal_lost": False}
    ) == {
        "handled_by": "",
        "status": "CLOSED",
        "closed_at": "2026-12-07T10:00:00Z",
        "signal_lost": "0",
    }


@pytest.mark.parametrize("field", ["id", "status", "created_at", "seq", "lat"])
def test_missing_required_field_is_corrupt(new_alert: Factory, field: str) -> None:
    encoded = encode_alert(new_alert())
    del encoded[field]
    with pytest.raises(CorruptAlertError, match=field):
        decode_alert(encoded)


def test_invalid_value_is_corrupt_without_echoing_it(new_alert: Factory) -> None:
    encoded = encode_alert(new_alert())
    encoded["status"] = "+201000000001"
    with pytest.raises(CorruptAlertError) as info:
        decode_alert(encoded)
    assert "+20" not in str(info.value)


def test_point_round_trip() -> None:
    point = TrailPoint(seq=0, lat=30.0444, lng=31.2357, acc=None, ts=NOW)
    text = encode_point(point)
    assert text == '{"seq":0,"lat":30.0444,"lng":31.2357,"acc":null,"ts":"2026-12-07T10:00:00Z"}'
    assert decode_point(text) == point
    with pytest.raises(ValueError, match="missing"):
        decode_point('{"seq":1}')
    with pytest.raises(ValueError, match="object"):
        decode_point("[1]")
