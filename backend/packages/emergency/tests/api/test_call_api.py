"""``POST /api/emergency/{id}/call`` (P4-03 R5, §19.8) on a real ``redis:8.10`` through the app.

Placed under ``tests/api`` to reuse the P4-01 B ``api`` harness (signed tokens, phone checks on
every response). The app runs with ``VOICE_PROVIDER=fake`` (the default).
"""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

Api = Any  # the `api` fixture of tests/api/conftest.py (importlib mode: no cross-test import)

ICE = [{"urls": "stun:stun.l.google.com:19302"}]


def call(api: Api, name: str | None, alert_id: str) -> Any:
    headers = api.auth(name) if name else {}
    return api.client.post(f"/api/emergency/{alert_id}/call", headers=headers)


def test_dispatcher_starts_a_call(api: Api) -> None:
    alert_id = api.new_alert("sara")
    response = call(api, "dina", alert_id)
    assert response.status_code == 202, response.text
    body = response.json()
    assert body["status"] == "QUEUED"
    assert body["ice_servers"] == ICE
    UUID(body["call_id"])
    stored = api.hash(alert_id)
    assert stored["call_id"] == body["call_id"]
    assert stored["call_status"] == "QUEUED"
    assert stored["call_dispatcher_id"] == api.users["dina"].sub
    requested = [e for e in api.archive() if e["type"] == "CALL_REQUESTED"]
    assert len(requested) == 1
    assert requested[0]["detail"]["call"]["call_id"] == body["call_id"]


def test_a_second_call_during_the_call_is_409(api: Api) -> None:
    alert_id = api.new_alert("sara")
    assert call(api, "dina", alert_id).status_code == 202
    again = call(api, "karim", alert_id)
    assert again.status_code == 409
    assert again.json()["code"] == "CALL_IN_PROGRESS"


def test_final_alert_is_409_alert_final(api: Api) -> None:
    alert_id = api.new_alert("sara")
    assert api.act("sara", alert_id, "cancel", {}).status_code == 200
    response = call(api, "dina", alert_id)
    assert response.status_code == 409
    assert response.json()["code"] == "ALERT_FINAL"


def test_unknown_alert_is_404(api: Api) -> None:
    for alert_id in (str(uuid4()), "not-a-uuid"):
        response = call(api, "dina", alert_id)
        assert response.status_code == 404
        assert response.json()["code"] == "EMERGENCY_NOT_FOUND"


def test_dispatcher_only(api: Api) -> None:
    alert_id = api.new_alert("sara")
    for name in ("mona", "sara", "worker"):  # MANAGER, CITIZEN, WORKER
        response = call(api, name, alert_id)
        assert response.status_code == 403, name
        assert response.json()["code"] == "AUTH_ROLE_FORBIDDEN"
    anonymous = call(api, None, alert_id)
    assert anonymous.status_code == 401
    assert anonymous.json()["code"] == "AUTH_REQUIRED"
    assert not api.hash(alert_id).get("call_id")


def test_route_is_documented_under_call(api: Api) -> None:
    spec = api.client.get("/api/emergency/openapi.json").json()
    operation = spec["paths"]["/api/emergency/{id}/call"]["post"]
    assert operation["tags"] == ["Call"]
    assert {"202", "401", "403", "404", "409", "503"} <= set(operation["responses"])
