"""``POST /sos`` and panic audio (task R5, R6, R9, R11; architecture.md §19.4)."""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from citypulse_common.auth import StaticKeySource
from emergency.config import Settings
from emergency.domain.alerts import Alert
from emergency.main import create_app

BASE: dict[str, Any] = {
    "branch": "UNCLASSIFIED",
    "sub_type": None,
    "location": {"lat": 30.0444, "lng": 31.2357, "accuracy_m": 8},
    "client_time": "2026-12-07T10:00:00Z",
}
UNREACHABLE = 1


def body(**changes: Any) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(json.dumps(BASE))
    data.update(changes)
    return data


def problem(response: Any, status: int, code: str) -> dict[str, Any]:
    assert response.status_code == status, response.text
    assert response.headers["content-type"] == "application/problem+json"
    data: dict[str, Any] = response.json()
    assert data["code"] == code
    return data


# ------------------------------------------------------------------ POST /sos
def test_new_sos_is_201_and_written_in_one_step(api: Any) -> None:
    sara = api.users["sara"]
    response = api.sos("sara")
    assert response.status_code == 201
    data = response.json()
    alert_id = data["emergency_id"]
    assert data == {
        "emergency_id": alert_id,
        "status": "RECEIVED",
        "priority": "P1",
        "track_url": f"/ws/emergency/{alert_id}/track",
    }
    stored = api.hash(alert_id)
    assert list(stored) == list(Alert.FIELDS)  # every §19.3 field
    assert stored["reporter_phone"] == sara.phone  # from the JWT
    assert stored["reporter_id"] == sara.sub
    assert stored["reporter_kyc_status"] == "VERIFIED"
    assert stored["seq"] == "1"
    (event,) = api.archive()
    assert event["type"] == "ALERT_RECEIVED"
    assert event["seq"] == 1
    assert event["snapshot"]["reporter_phone"] == sara.phone
    assert api.redis.get(f"emergency:active:{sara.sub}") == alert_id
    assert api.redis.zrange("emergency:live", 0, -1) == [alert_id]


def test_classified_sos_gets_the_default_priority(api: Any) -> None:
    response = api.sos("sara", body(branch="POLICE", sub_type="PUBLIC_DISTURBANCE"))
    assert response.status_code == 201
    assert response.json()["priority"] == "P3"


def test_unverified_citizen_can_send(api: Any) -> None:
    alert_id = api.new_alert("ali")
    assert api.hash(alert_id)["reporter_kyc_status"] == "UNVERIFIED"


def test_same_key_same_body_replays_the_first_201(api: Any) -> None:
    key = str(uuid4())
    first = api.sos("sara", key=key)
    alert_id = first.json()["emergency_id"]
    # the dispatcher reclassifies in between: the replay still answers the first body
    api.act("dina", alert_id, "acknowledge", {"branch": "FIRE", "sub_type": "VEHICLE_FIRE"})
    again = api.sos("sara", key=key)
    assert again.status_code == 201
    assert again.json() == first.json()
    assert [e["type"] for e in api.archive()] == ["ALERT_RECEIVED", "STATUS_CHANGED"]


def test_unknown_fields_are_ignored_and_not_hashed(api: Any) -> None:
    key = str(uuid4())
    first = api.sos("sara", key=key)
    padded = body(device={"model": "Pixel"}, battery=0.4)
    again = api.sos("sara", body=padded, key=key)
    assert again.status_code == 201
    assert again.json() == first.json()


def test_new_key_while_active_reattaches_with_200(api: Any) -> None:
    alert_id = api.new_alert("sara")
    api.act("dina", alert_id, "acknowledge", {"branch": "AMBULANCE"})
    again = api.sos("sara", body(branch="FIRE", sub_type="GAS_LEAK"))
    assert again.status_code == 200
    assert again.json() == {
        "emergency_id": alert_id,
        "status": "ACKNOWLEDGED",  # the alert as it is now
        "priority": "P1",
        "track_url": f"/ws/emergency/{alert_id}/track",
    }
    assert len(api.archive()) == 2


def test_same_key_other_body_is_422_key_reused(api: Any) -> None:
    key = str(uuid4())
    api.sos("sara", key=key)
    other = api.sos("sara", body(branch="FIRE", sub_type="GAS_LEAK"), key=key)
    data = problem(other, 422, "IDEMPOTENCY_KEY_REUSED")
    assert data["retryable"] is False


@pytest.mark.parametrize("key", [None, "not-a-uuid"])
def test_idempotency_key_must_be_a_uuid(api: Any, key: str | None) -> None:
    headers = api.auth("sara") if key is None else api.auth("sara", **{"Idempotency-Key": key})
    response = api.client.post("/api/emergency/sos", json=BASE, headers=headers)
    data = problem(response, 422, "VALIDATION_FAILED")
    assert [e["field"] for e in data["errors"]] == ["Idempotency-Key"]


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"branch": "POLICE", "sub_type": "GAS_LEAK"}, "sub_type"),
        ({"branch": "UNCLASSIFIED", "sub_type": "GAS_LEAK"}, "sub_type"),
        ({"branch": "SPACE"}, "branch"),
        ({"location": {"lat": 91, "lng": 31.2, "accuracy_m": 5}}, "location.lat"),
        ({"location": {"lat": 30, "lng": 181, "accuracy_m": 5}}, "location.lng"),
        ({"location": {"lat": 30, "lng": 31, "accuracy_m": 10_001}}, "location.accuracy_m"),
        ({"client_time": "2026-12-07T10:00:00"}, "client_time"),
    ],
)
def test_invalid_body_is_422(api: Any, changes: dict[str, Any], field: str) -> None:
    data = problem(api.sos("sara", body(**changes)), 422, "VALIDATION_FAILED")
    assert field in [e["field"] for e in data["errors"]]
    assert api.archive() == []


def test_outside_egypt_is_never_refused(api: Any) -> None:
    london = body(location={"lat": 51.5072, "lng": -0.1276, "accuracy_m": 30})
    assert api.sos("sara", london).status_code == 201


def sized(size: int) -> bytes:
    """A valid SOS padded with an ignored field to exactly ``size`` bytes."""
    base = json.dumps({**BASE, "pad": ""}, separators=(",", ":")).encode()
    raw = json.dumps({**BASE, "pad": "x" * (size - len(base))}, separators=(",", ":")).encode()
    assert len(raw) == size
    return raw


def post_raw(api: Any, raw: bytes) -> Any:
    headers = api.auth("sara", **{"Idempotency-Key": str(uuid4())})
    headers["Content-Type"] = "application/json"
    return api.client.post("/api/emergency/sos", content=raw, headers=headers)


def test_10240_bytes_is_accepted(api: Any) -> None:
    assert post_raw(api, sized(10_240)).status_code == 201


def test_10241_bytes_is_413(api: Any) -> None:
    data = problem(post_raw(api, sized(10_241)), 413, "SOS_PAYLOAD_TOO_LARGE")
    assert data["retryable"] is False
    assert api.archive() == []


def test_size_is_checked_before_parsing(api: Any) -> None:
    # 10 241 bytes of broken JSON: a 413, not a 422, proves the check runs first
    problem(post_raw(api, b"{" + b"x" * 10_240), 413, "SOS_PAYLOAD_TOO_LARGE")
    problem(post_raw(api, b"{" + b"x" * 100), 422, "VALIDATION_FAILED")


def test_sos_needs_a_citizen(api: Any) -> None:
    anonymous = api.client.post(
        "/api/emergency/sos", json=BASE, headers={"Idempotency-Key": str(uuid4())}
    )
    problem(anonymous, 401, "AUTH_REQUIRED")
    problem(api.sos("dina"), 403, "AUTH_ROLE_FORBIDDEN")


def test_sos_log_line_has_no_phone_and_no_coordinates(
    api: Any, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    alert_id = api.new_alert("sara")
    (record,) = [r for r in caplog.records if r.getMessage() == "sos received"]
    fields: Any = record.__dict__
    assert fields["emergency_id"] == alert_id
    assert fields["branch"] == "UNCLASSIFIED"
    assert fields["priority"] == "P1"
    assert fields["outcome"] == "NEW"
    assert isinstance(fields["duration_ms"], float)
    text = " ".join(f"{r.getMessage()} {r.__dict__}" for r in caplog.records)
    assert api.users["sara"].phone not in text
    assert "30.0444" not in text
    assert "31.2357" not in text


# ------------------------------------------------------------------ Redis down / busy
@pytest.fixture
def down_client(signing_key: Any, storage_secrets: Path) -> Any:
    settings = Settings(redis_host="127.0.0.1", redis_port=UNREACHABLE, secrets_dir=storage_secrets)
    app = create_app(settings, keys=StaticKeySource([signing_key.public_key()]))
    with TestClient(app) as client:
        yield client


def test_redis_down_is_503_sos_unavailable_and_fast(api: Any, down_client: Any) -> None:
    headers = api.auth("sara", **{"Idempotency-Key": str(uuid4())})
    first = down_client.post("/api/emergency/sos", json=BASE, headers=headers)
    data = problem(first, 503, "SOS_UNAVAILABLE")
    assert data["retryable"] is True
    assert first.headers["retry-after"] == "5"
    started = time.monotonic()
    second = down_client.post("/api/emergency/sos", json=BASE, headers=headers)
    assert time.monotonic() - started < 1.0  # the 5 s memo answers without the network
    problem(second, 503, "SOS_UNAVAILABLE")


def test_other_routes_say_service_unavailable_when_redis_is_down(
    api: Any, down_client: Any
) -> None:
    alert_id = str(uuid4())
    response = down_client.post(f"/api/emergency/{alert_id}/audio-url", headers=api.auth("sara"))
    data = problem(response, 503, "SERVICE_UNAVAILABLE")
    assert data["retryable"] is True
    assert response.headers["retry-after"] == "5"


# ------------------------------------------------------------------ panic audio (§19.4 step 6)
def test_audio_url_for_the_owner(api: Any, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)  # the service's LOG_LEVEL
    alert_id = api.new_alert("sara")
    response = api.client.post(f"/api/emergency/{alert_id}/audio-url", headers=api.auth("sara"))
    assert response.status_code == 200
    data = response.json()
    assert set(data) == {"key", "url", "method", "headers", "expires_at"}
    assert data["key"] == f"sos/{alert_id}/audio.m4a"
    assert data["method"] == "PUT"
    assert data["headers"] == {"Content-Type": "audio/mp4"}
    assert f"/media/emergency-media/sos/{alert_id}/audio.m4a" in data["url"]
    assert "X-Amz-Signature=" in data["url"]
    assert data["url"].startswith("http://localhost:9000/")  # STORAGE_PUBLIC_ENDPOINT
    assert "X-Amz-" not in caplog.text  # a presigned URL is never logged


def test_audio_url_rules(api: Any) -> None:
    alert_id = api.new_alert("sara")
    path = f"/api/emergency/{alert_id}/audio-url"
    problem(api.client.post(path, headers=api.auth("nour")), 403, "NOT_ALERT_OWNER")
    problem(api.client.post(path, headers=api.auth("dina")), 403, "AUTH_ROLE_FORBIDDEN")
    unknown = f"/api/emergency/{uuid4()}/audio-url"
    problem(api.client.post(unknown, headers=api.auth("sara")), 404, "EMERGENCY_NOT_FOUND")
    not_uuid = "/api/emergency/123/audio-url"
    problem(api.client.post(not_uuid, headers=api.auth("sara")), 404, "EMERGENCY_NOT_FOUND")
    api.act("sara", alert_id, "cancel")
    problem(api.client.post(path, headers=api.auth("sara")), 409, "ALERT_FINAL")


def test_attach_audio(api: Any) -> None:
    alert_id = api.new_alert("sara")
    key = f"sos/{alert_id}/audio.m4a"
    path = f"/api/emergency/{alert_id}/audio"
    response = api.client.post(path, json={"key": key}, headers=api.auth("sara"))
    assert response.status_code == 204
    assert response.content == b""
    assert api.hash(alert_id)["audio_key"] == key
    assert api.hash(alert_id)["seq"] == "2"
    events = api.archive()
    assert events[-1]["type"] == "AUDIO_ATTACHED"
    assert events[-1]["detail"] == {"audio_key": key}
    assert events[-1]["seq"] == 2
    # the same key again: no second event
    assert api.client.post(path, json={"key": key}, headers=api.auth("sara")).status_code == 204
    assert len(api.archive()) == 2


def test_attach_audio_rules(api: Any) -> None:
    alert_id = api.new_alert("sara")
    key = f"sos/{alert_id}/audio.m4a"
    path = f"/api/emergency/{alert_id}/audio"
    stranger = api.client.post(path, json={"key": key}, headers=api.auth("nour"))
    problem(stranger, 403, "NOT_ALERT_OWNER")
    other_key = api.client.post(
        path, json={"key": f"sos/{uuid4()}/audio.m4a"}, headers=api.auth("sara")
    )
    data = problem(other_key, 422, "VALIDATION_FAILED")
    assert data["errors"][0]["field"] == "key"
    unknown = api.client.post(
        f"/api/emergency/{uuid4()}/audio", json={"key": key}, headers=api.auth("sara")
    )
    problem(unknown, 404, "EMERGENCY_NOT_FOUND")


def test_attach_audio_is_allowed_on_a_final_alert(api: Any) -> None:
    alert_id = api.new_alert("sara")
    api.act("sara", alert_id, "cancel")
    key = f"sos/{alert_id}/audio.m4a"
    response = api.client.post(
        f"/api/emergency/{alert_id}/audio", json={"key": key}, headers=api.auth("sara")
    )
    assert response.status_code == 204
    assert api.archive()[-1]["type"] == "AUDIO_ATTACHED"
    assert 0 < api.redis.ttl(f"emergency:alert:{alert_id}") <= 86_400  # TTL kept


def _console_frames(pubsub: Any, wait_s: float = 2.0) -> list[dict[str, Any]]:
    """Console frames published on ``emergency:dispatch`` until ``wait_s`` passes quietly."""
    frames: list[dict[str, Any]] = []
    deadline = time.monotonic() + wait_s
    while time.monotonic() < deadline:
        message = pubsub.get_message(ignore_subscribe_messages=True, timeout=0.2)
        if message is None:
            continue
        data = json.loads(message["data"])
        assert data["citizen"] is None  # consoles only: the app is not told
        assert data["close_citizen"] is None
        if data["console"] is not None:
            frames.append(data["console"])
    return frames


def test_attach_audio_tells_the_consoles(api: Any) -> None:
    """P4-06 R6: an open console drawer refetches on ``alert.updated``, so the attach publishes the
    existing frame (same builder, ``seq`` of the AUDIO_ATTACHED write).
    The same key again → no frame."""
    alert_id = api.new_alert("sara")
    api.act("dina", alert_id, "acknowledge", {"branch": "AMBULANCE", "sub_type": "UNCONSCIOUS"})
    key = f"sos/{alert_id}/audio.m4a"
    path = f"/api/emergency/{alert_id}/audio"
    pubsub = api.redis.pubsub()
    pubsub.subscribe("emergency:dispatch")
    try:
        pubsub.get_message(timeout=1)  # the subscribe confirmation
        assert api.client.post(path, json={"key": key}, headers=api.auth("sara")).status_code == 204
        frames = _console_frames(pubsub)
        assert frames == [
            {
                "type": "alert.updated",
                "id": alert_id,
                "status": "ACKNOWLEDGED",
                "branch": "AMBULANCE",
                "sub_type": "UNCONSCIOUS",
                "priority": api.hash(alert_id)["priority"],
                "handled_by": api.users["dina"].sub,
                "seq": 3,
            }
        ]
        assert api.hash(alert_id)["seq"] == "3"
        assert [e["type"] for e in api.archive()][-1] == "AUDIO_ATTACHED"
        assert api.client.post(path, json={"key": key}, headers=api.auth("sara")).status_code == 204
        assert _console_frames(pubsub, wait_s=1.0) == []
    finally:
        pubsub.close()
