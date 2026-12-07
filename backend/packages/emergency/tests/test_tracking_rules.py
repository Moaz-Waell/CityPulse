"""Pure tracking rules (P4-02 R10): 2 s throttle, batch order, ack cadence, sweep decision."""

from __future__ import annotations

from datetime import UTC, datetime

from emergency.domain.alerts import TrailPoint
from emergency.domain.frames import GpsPoint
from emergency.domain.tracking import (
    AckCounter,
    GpsThrottle,
    SignalChange,
    in_seq_order,
    signal_change,
    trail_point,
)

TS = datetime(2026, 12, 7, 10, 0, tzinfo=UTC)


def pt(seq: int) -> GpsPoint:
    return GpsPoint(seq=seq, lat=30.0, lng=31.0, acc=5.0, ts=TS)


def test_throttle_drops_points_under_two_seconds_after_the_last_accepted() -> None:
    throttle = GpsThrottle(2.0)
    assert throttle.accept(100.0)
    assert not throttle.accept(101.0)
    assert not throttle.accept(101.99)
    assert throttle.accept(102.0)  # measured from the last accepted (100.0), not the dropped one
    assert not throttle.accept(103.5)
    assert throttle.accept(104.0)


def test_ack_after_every_fifth_point() -> None:
    acks = AckCounter()
    got = [acks.add([pt(seq)]) for seq in range(1, 12)]
    assert got == [None, None, None, None, 5, None, None, None, None, 10, None]


def test_batch_points_count_and_one_ack_carries_the_newest_seq() -> None:
    acks = AckCounter()
    assert acks.add([pt(1), pt(2), pt(3)]) is None
    assert acks.add([pt(s) for s in range(4, 16)]) == 15  # crosses 5, 10 and 15: one ack
    assert acks.accepted == 15
    assert acks.add([]) is None


def test_batch_order_is_by_seq_and_stable() -> None:
    a, b = pt(2), GpsPoint(seq=2, lat=1.0, lng=1.0, acc=None, ts=TS)
    assert in_seq_order([pt(3), a, pt(1), b]) == [pt(1), a, b, pt(3)]


def test_trail_point_drops_speed_and_heading() -> None:
    assert trail_point(pt(7)) == TrailPoint(seq=7, lat=30.0, lng=31.0, acc=5.0, ts=TS)
    assert set(trail_point(pt(7)).to_dict()) == {"seq", "lat", "lng", "acc", "ts"}


def test_signal_change_table() -> None:
    assert signal_change(pos_present=False, signal_lost=False) is SignalChange.LOST
    assert signal_change(pos_present=True, signal_lost=True) is SignalChange.BACK
    assert signal_change(pos_present=True, signal_lost=False) is None
    assert signal_change(pos_present=False, signal_lost=True) is None
