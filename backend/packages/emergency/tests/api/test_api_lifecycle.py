"""Lifecycle routes and reads (task R7, R8, R9, R11; architecture.md §19.5)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest

from emergency.domain.alerts import AlertStatus, AlertView, Branch, Priority
from emergency.domain.lifecycle import decode_cursor, encode_cursor
from emergency.domain.ports import (
    CallRecord,
    HistoryEntry,
    HistoryPage,
    RealtimeUnavailable,
    StoreBusy,
)

NOW = datetime(2026, 12, 7, 10, 0, 0, tzinfo=UTC)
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


def problem(response: Any, status: int, code: str) -> dict[str, Any]:
    assert response.status_code == status, response.text
    assert response.headers["content-type"] == "application/problem+json"
    data: dict[str, Any] = response.json()
    assert data["code"] == code
    return data


def archived(alert_id: str, **changes: Any) -> AlertView:
    values: dict[str, Any] = {
        "id": alert_id,
        "branch": Branch.FIRE,
        "sub_type": "GAS_LEAK",
        "priority": Priority.P1,
        "status": AlertStatus.CLOSED,
        "lat": 30.05,
        "lng": 31.24,
        "accuracy_m": None,
        "reporter_kyc_status": "VERIFIED",
        "handled_by": str(uuid4()),
        "audio_available": False,
        "seq": 6,
        "created_at": NOW,
        "closed_at": NOW + timedelta(minutes=20),
    }
    values.update(changes)
    return AlertView(**values)


# ------------------------------------------------------------------ the AC4 path
def test_full_lifecycle_and_final_housekeeping(api: Any) -> None:
    sara, dina = api.users["sara"], api.users["dina"]
    alert_id = api.new_alert("sara")

    ack = api.act(
        "dina", alert_id, "acknowledge", {"branch": "AMBULANCE", "sub_type": "HEART_BREATHING"}
    )
    assert ack.status_code == 200
    view = ack.json()
    assert set(view) == VIEW_KEYS
    assert view["status"] == "ACKNOWLEDGED"
    assert view["branch"] == "AMBULANCE"
    assert view["sub_type"] == "HEART_BREATHING"
    assert view["priority"] == "P1"
    assert view["handled_by"] == dina.sub
    assert view["seq"] == 2
    assert view["location"] == {"lat": 30.0444, "lng": 31.2357}
    assert view["acknowledged_at"] is not None

    assert api.act("dina", alert_id, "dispatch", {"note": "ambulance 12"}).json()["status"] == (
        "DISPATCHED"
    )
    assert api.act("dina", alert_id, "on-scene").json()["status"] == "ON_SCENE"
    closed = api.act("dina", alert_id, "close")
    assert closed.status_code == 200
    assert closed.json()["status"] == "CLOSED"
    assert closed.json()["closed_at"] is not None

    events = api.archive()
    assert [e["type"] for e in events] == [
        "ALERT_RECEIVED",
        "STATUS_CHANGED",
        "STATUS_CHANGED",
        "STATUS_CHANGED",
        "STATUS_CHANGED",
        "ALERT_CLOSED",
    ]
    assert [e["seq"] for e in events] == [1, 2, 3, 4, 5, 6]
    assert events[2]["detail"]["note"] == "ambulance 12"
    assert events[-1]["detail"] == {"final_status": "CLOSED"}
    assert api.redis.zrange("emergency:live", 0, -1) == []
    assert api.redis.exists(f"emergency:active:{sara.sub}") == 0
    assert api.redis.exists(f"emergency:pos:{alert_id}") == 0
    assert 86_390 <= api.redis.ttl(f"emergency:alert:{alert_id}") <= 86_400
    assert api.get("sara", "/mine/active").status_code == 204


def test_handler_and_classification_rules(api: Any) -> None:
    alert_id = api.new_alert("sara")
    data = problem(api.act("dina", alert_id, "acknowledge", {}), 422, "VALIDATION_FAILED")
    assert data["errors"] == [
        {"field": "branch", "code": "REQUIRED", "message": "An unclassified alert needs a branch."}
    ]
    mismatch = api.act(
        "dina", alert_id, "acknowledge", {"branch": "POLICE", "sub_type": "GAS_LEAK"}
    )
    assert problem(mismatch, 422, "VALIDATION_FAILED")["errors"][0]["field"] == "sub_type"

    assert api.act("dina", alert_id, "acknowledge", {"branch": "POLICE"}).status_code == 200
    problem(api.act("karim", alert_id, "dispatch"), 403, "NOT_HANDLER")
    problem(
        api.act("karim", alert_id, "acknowledge", {"branch": "FIRE"}),
        409,
        ("ALREADY_HANDLED_BY_OTHER"),
    )
    invalid = problem(api.act("dina", alert_id, "close"), 409, "EMERGENCY_INVALID_TRANSITION")
    assert invalid["current_status"] == "ACKNOWLEDGED"
    long_note = api.act("dina", alert_id, "dispatch", {"note": "n" * 501})
    assert problem(long_note, 422, "VALIDATION_FAILED")["errors"][0]["field"] == "note"


def test_citizen_cancel(api: Any) -> None:
    alert_id = api.new_alert("sara")
    problem(api.act("nour", alert_id, "cancel"), 403, "NOT_ALERT_OWNER")
    cancelled = api.act("sara", alert_id, "cancel", {"reason": "I am safe"})
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"
    changed = [e for e in api.archive() if e["type"] == "STATUS_CHANGED"][-1]
    assert changed["detail"]["actor_role"] == "CITIZEN"
    assert changed["detail"]["reason"] == "I am safe"
    problem(api.act("sara", alert_id, "cancel"), 409, "EMERGENCY_INVALID_TRANSITION")


def test_cancel_after_dispatch_is_refused(api: Any) -> None:
    alert_id = api.new_alert("sara")
    api.act("dina", alert_id, "acknowledge", {"branch": "FIRE"})
    api.act("dina", alert_id, "dispatch")
    data = problem(api.act("sara", alert_id, "cancel"), 409, "EMERGENCY_INVALID_TRANSITION")
    assert data["current_status"] == "DISPATCHED"


@pytest.mark.parametrize(
    ("body", "field"),
    [(None, "body"), ({}, "reason"), ({"reason": ""}, "reason"), ({"reason": "r" * 501}, "reason")],
)
def test_false_alarm_needs_a_reason(api: Any, body: Any, field: str) -> None:
    alert_id = api.new_alert("sara")
    data = problem(api.act("karim", alert_id, "false-alarm", body), 422, "VALIDATION_FAILED")
    assert data["errors"][0]["field"] == field


def test_false_alarm_from_received_makes_the_caller_handler(api: Any) -> None:
    alert_id = api.new_alert("sara")
    response = api.act("karim", alert_id, "false-alarm", {"reason": "pocket dial"})
    assert response.status_code == 200
    assert response.json()["status"] == "FALSE_ALARM"
    assert response.json()["handled_by"] == api.users["karim"].sub
    blank = api.new_alert("nour")
    spaces = api.act("karim", blank, "false-alarm", {"reason": "   "})
    assert problem(spaces, 422, "VALIDATION_FAILED")["errors"][0]["field"] == "reason"


def test_roles_and_ids(api: Any) -> None:
    alert_id = api.new_alert("sara")
    problem(
        api.act("sara", alert_id, "acknowledge", {"branch": "FIRE"}), 403, ("AUTH_ROLE_FORBIDDEN")
    )
    problem(api.act("mona", alert_id, "dispatch"), 403, "AUTH_ROLE_FORBIDDEN")
    problem(api.act("dina", str(uuid4()), "dispatch"), 404, "EMERGENCY_NOT_FOUND")
    problem(api.act("dina", "not-a-uuid", "dispatch"), 404, "EMERGENCY_NOT_FOUND")
    problem(api.get("dina", "/not-a-uuid"), 404, "EMERGENCY_NOT_FOUND")
    # a malformed id is 404 before auth (smoke expects GET /api/emergency/nope → 404);
    # any real UUID is authenticated before the store is touched
    problem(api.get(None, "/nope"), 404, "EMERGENCY_NOT_FOUND")
    problem(api.get(None, f"/{alert_id}"), 401, "AUTH_REQUIRED")
    problem(api.client.post(f"/api/emergency/{alert_id}/dispatch"), 401, "AUTH_REQUIRED")


def test_store_busy_and_redis_down_are_503(api: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    alert_id = api.new_alert("sara")
    store = api.client.app.state.alert_store

    async def busy(*args: Any, **kwargs: Any) -> Any:
        raise StoreBusy("busy")

    monkeypatch.setattr(store, "mutate", busy)
    data = problem(
        api.act("dina", alert_id, "acknowledge", {"branch": "FIRE"}), 503, ("SERVICE_UNAVAILABLE")
    )
    assert data["retryable"] is True

    async def down(*args: Any, **kwargs: Any) -> Any:
        raise RealtimeUnavailable("down")

    monkeypatch.setattr(store, "active_ids", down)
    response = api.get("dina", "/active")
    assert problem(response, 503, "SERVICE_UNAVAILABLE")["retryable"] is True
    assert response.headers["retry-after"] == "5"


def test_store_busy_on_sos_is_service_unavailable(
    api: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = api.client.app.state.alert_store

    async def busy(*args: Any, **kwargs: Any) -> Any:
        raise StoreBusy("busy")

    monkeypatch.setattr(store, "create", busy)
    response = api.sos("sara")
    assert problem(response, 503, "SERVICE_UNAVAILABLE")["retryable"] is True
    assert response.headers["retry-after"] == "5"


# ------------------------------------------------------------------ reads
def test_mine_active(api: Any) -> None:
    assert api.get("sara", "/mine/active").status_code == 204
    alert_id = api.new_alert("sara")
    response = api.get("sara", "/mine/active")
    assert response.status_code == 200
    data = response.json()
    assert set(data) == {"alert", "track_url"}
    assert data["alert"]["id"] == alert_id
    assert data["track_url"] == f"/ws/emergency/{alert_id}/track"
    assert api.get("nour", "/mine/active").status_code == 204
    problem(api.get("dina", "/mine/active"), 403, "AUTH_ROLE_FORBIDDEN")


def test_active_list(api: Any) -> None:
    first = api.new_alert("sara")
    second = api.new_alert("nour")
    third = api.new_alert("ali")
    api.act("dina", third, "false-alarm", {"reason": "test"})  # final: not listed
    api.redis.rpush(
        f"emergency:trail:{first}",
        json.dumps({"seq": 7, "lat": 30.1, "lng": 31.3, "acc": 5.5, "ts": "2026-12-07T10:00:21Z"}),
    )
    api.redis.hset(f"emergency:alert:{first}", mapping={"signal_lost": "1"})
    call_id = str(uuid4())
    api.redis.hset(
        f"emergency:alert:{second}", mapping={"call_id": call_id, "call_status": "RINGING"}
    )

    response = api.get("dina", "/active")
    assert response.status_code == 200
    items = response.json()
    assert [i["alert"]["id"] for i in items] == [second, first]  # newest first
    by_id = {i["alert"]["id"]: i for i in items}
    assert set(by_id[first]) == {"alert", "last_position", "signal_lost", "call"}
    assert by_id[first]["last_position"] == {
        "lat": 30.1,
        "lng": 31.3,
        "acc": 5.5,
        "ts": "2026-12-07T10:00:21Z",
    }
    assert by_id[first]["signal_lost"] is True
    assert by_id[first]["call"] is None
    assert by_id[second]["signal_lost"] is False
    assert by_id[second]["call"] == {"call_id": call_id, "status": "RINGING"}
    assert by_id[second]["last_position"]["acc"] == 8.0  # the intake point (seq 0)
    problem(api.get("mona", "/active"), 403, "AUTH_ROLE_FORBIDDEN")
    problem(api.get("sara", "/active"), 403, "AUTH_ROLE_FORBIDDEN")


def test_detail_live_from_redis(api: Any) -> None:
    alert_id = api.new_alert("sara")
    entry = HistoryEntry(None, AlertStatus.RECEIVED, api.users["dina"].sub, NOW)
    call = CallRecord(str(uuid4()), "COMPLETED", NOW, NOW, NOW + timedelta(seconds=60), 60)
    api.history.entries[alert_id] = [entry]
    api.history.call_rows[alert_id] = [call]

    data = api.get("dina", f"/{alert_id}").json()
    assert set(data) == {"alert", "history", "calls", "audio_url"}
    assert data["alert"]["id"] == alert_id
    assert data["alert"]["accuracy_m"] == 8.0  # live: from the hash
    assert data["audio_url"] is None
    assert data["history"] == [
        {
            "from_status": None,
            "to_status": "RECEIVED",
            "actor_id": api.users["dina"].sub,
            "changed_at": "2026-12-07T10:00:00Z",
        }
    ]
    assert data["calls"][0]["duration_sec"] == 60

    key = f"sos/{alert_id}/audio.m4a"
    api.client.post(f"/api/emergency/{alert_id}/audio", json={"key": key}, headers=api.auth("sara"))
    with_audio = api.get("mona", f"/{alert_id}").json()  # MANAGER may read too
    assert with_audio["alert"]["audio_available"] is True
    assert f"emergency-media/sos/{alert_id}/audio.m4a" in with_audio["audio_url"]
    assert "X-Amz-Signature=" in with_audio["audio_url"]
    problem(api.get("sara", f"/{alert_id}"), 403, "AUTH_ROLE_FORBIDDEN")


def test_detail_from_the_archive_after_the_hash_expired(api: Any) -> None:
    alert_id = str(uuid4())
    api.history.alerts[alert_id] = archived(alert_id, audio_available=True)
    api.history.audio_keys[alert_id] = f"sos/{alert_id}/audio.m4a"
    data = api.get("dina", f"/{alert_id}").json()
    assert data["alert"]["status"] == "CLOSED"
    assert data["alert"]["accuracy_m"] is None
    assert data["alert"]["seq"] == 6
    assert f"sos/{alert_id}/audio.m4a" in data["audio_url"]
    problem(api.get("dina", f"/{uuid4()}"), 404, "EMERGENCY_NOT_FOUND")


def test_history_page_and_cursor(api: Any) -> None:
    first, second = str(uuid4()), str(uuid4())
    api.history.page = HistoryPage(
        [archived(first), archived(second, created_at=NOW - timedelta(hours=1))],
        (NOW - timedelta(hours=1), second),
    )
    response = api.get(
        "mona",
        "/history",
        **{"from": "2026-12-01T00:00:00Z", "to": "2026-12-07T12:00:00Z"},
        branch="FIRE",
        status="CLOSED",
        limit=2,
    )
    assert response.status_code == 200
    data = response.json()
    assert [i["id"] for i in data["items"]] == [first, second]
    assert decode_cursor(data["next_cursor"]) == (NOW - timedelta(hours=1), second)
    (query,) = api.history.queries
    assert query.since == datetime(2026, 12, 1, tzinfo=UTC)
    assert query.until == datetime(2026, 12, 7, 12, tzinfo=UTC)
    assert query.branch is Branch.FIRE
    assert query.status is AlertStatus.CLOSED
    assert query.limit == 2
    assert query.after is None

    api.get("dina", "/history", cursor=data["next_cursor"])
    assert api.history.queries[-1].after == (NOW - timedelta(hours=1), second)
    assert api.history.queries[-1].limit == 20
    default = api.history.queries[-1]
    assert default.until - default.since == timedelta(days=7)


@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"cursor": "%%%"}, "cursor"),
        ({"cursor": encode_cursor(NOW, "x")[:-3] + "AAA"}, "cursor"),
        ({"from": "2026-08-01T00:00:00Z", "to": "2026-12-01T00:00:00Z"}, "from"),
        ({"from": "2026-12-05T00:00:00Z", "to": "2026-12-01T00:00:00Z"}, "from"),
        ({"limit": 101}, "limit"),
        ({"limit": 0}, "limit"),
        ({"branch": "SPACE"}, "branch"),
    ],
)
def test_history_bad_input_is_422(api: Any, params: dict[str, Any], field: str) -> None:
    data = problem(api.get("dina", "/history", **params), 422, "VALIDATION_FAILED")
    assert data["errors"][0]["field"] == field


def test_history_roles(api: Any) -> None:
    problem(api.get("sara", "/history"), 403, "AUTH_ROLE_FORBIDDEN")
    problem(api.get("worker", "/history"), 403, "AUTH_ROLE_FORBIDDEN")
    problem(api.get(None, "/history"), 401, "AUTH_REQUIRED")


def test_every_json_response_was_checked_for_the_reporter(api: Any) -> None:
    """Sanity check of the R11 net: the client inspects JSON responses (see conftest)."""
    before = type(api.client).checked
    api.new_alert("sara")
    api.get("dina", "/active")
    assert type(api.client).checked >= before + 2
