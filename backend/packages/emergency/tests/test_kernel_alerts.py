"""Sub-type catalog, default priority, snapshot and ``AlertView`` (architecture.md §19.2-19.5)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

import pytest

from emergency.domain.alerts import (
    FINAL_STATUSES,
    SUB_TYPES,
    Alert,
    AlertStatus,
    Branch,
    Priority,
    default_priority,
    sub_type_fits,
)

NOW = datetime(2026, 12, 7, 10, 0, 0, tzinfo=UTC)
Factory = Callable[..., Alert]

CATALOG = {
    ("POLICE", "TRAFFIC_ACCIDENT", "P2"),
    ("POLICE", "VIOLENT_CRIME", "P1"),
    ("POLICE", "ROBBERY_THEFT", "P2"),
    ("POLICE", "PUBLIC_DISTURBANCE", "P3"),
    ("AMBULANCE", "SEVERE_BLEEDING", "P1"),
    ("AMBULANCE", "UNCONSCIOUS", "P1"),
    ("AMBULANCE", "HEART_BREATHING", "P1"),
    ("AMBULANCE", "BURNS_POISONING", "P1"),
    ("FIRE", "BUILDING_FIRE", "P1"),
    ("FIRE", "VEHICLE_FIRE", "P2"),
    ("FIRE", "GAS_LEAK", "P1"),
    ("FIRE", "TRAPPED_COLLAPSE", "P1"),
}
VIEW_KEYS = {
    "id",
    "branch",
    "sub_type",
    "priority",
    "status",
    "location",
    "accuracy_m",
    "reporter_kyc_status",
    "handled_by",
    "audio_available",
    "seq",
    "created_at",
    "acknowledged_at",
    "dispatched_at",
    "on_scene_at",
    "closed_at",
}


def test_catalog_is_section_19_2() -> None:
    found = {
        (branch.value, code, priority.value)
        for branch, codes in SUB_TYPES.items()
        for code, priority in codes.items()
    }
    assert found == CATALOG
    assert SUB_TYPES[Branch.UNCLASSIFIED] == {}


@pytest.mark.parametrize(("branch", "code", "priority"), sorted(CATALOG))
def test_default_priority_per_sub_type(branch: str, code: str, priority: str) -> None:
    assert default_priority(Branch(branch), code) is Priority(priority)
    assert sub_type_fits(Branch(branch), code)


def test_default_priority_without_sub_type_is_p1() -> None:
    for branch in Branch:
        assert default_priority(branch, None) is Priority.P1


def test_sub_type_of_another_branch_is_rejected() -> None:
    assert not sub_type_fits(Branch.POLICE, "GAS_LEAK")
    assert not sub_type_fits(Branch.UNCLASSIFIED, "GAS_LEAK")
    assert not sub_type_fits(Branch.FIRE, "NOPE")
    with pytest.raises(ValueError, match="does not belong"):
        default_priority(Branch.UNCLASSIFIED, "GAS_LEAK")


def test_final_statuses() -> None:
    assert {s.value for s in FINAL_STATUSES} == {"CLOSED", "CANCELLED", "FALSE_ALARM"}


def test_view_never_carries_the_reporter(new_alert: Factory) -> None:
    alert = new_alert(audio_key="sos/x/audio.m4a", handled_by="d-1", acknowledged_at=NOW)
    view = alert.to_view().to_dict()
    assert set(view) == VIEW_KEYS
    assert view["location"] == {"lat": 30.0444, "lng": 31.2357}
    assert view["audio_available"] is True
    assert view["acknowledged_at"] == "2026-12-07T10:00:00Z"
    assert view["dispatched_at"] is None
    assert alert.reporter_phone is not None
    assert alert.reporter_phone not in str(view)
    assert alert.reporter_id not in str(view)
    assert new_alert().to_view().audio_available is False


def test_repr_hides_phone_and_position(new_alert: Factory) -> None:
    alert = new_alert()
    text = repr(alert)
    assert alert.id in text
    assert "+20" not in text
    assert "30.0444" not in text


def test_is_final_and_with_fields(new_alert: Factory) -> None:
    alert = new_alert()
    assert not alert.is_final
    closed = alert.with_fields({"status": AlertStatus.CLOSED})
    assert closed.is_final
    assert alert.status is AlertStatus.RECEIVED
