"""Device tokens and staff management through the API (task P2-01 R6, R8, R10)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from identity.domain.staff import UNUSABLE_HASH_PREFIX
from identity.domain.users import KycStatus, Role

World = Any
Bearer = Callable[..., dict[str, str]]

DEVICES = "/api/identity/me/devices"
STAFF = "/api/identity/staff"
TOKEN = "fcm:APA91b-test_token-1"


@pytest.fixture
def manager(world: World) -> Any:
    return world.users.add(phone="+201000000001", role=Role.MANAGER, name="Mona Manager")


@pytest.fixture
def citizen(world: World) -> Any:
    return world.users.add(phone="+201000000009", role=Role.CITIZEN, kyc=KycStatus.UNVERIFIED)


# ------------------------------------------------------------------ devices
@pytest.mark.parametrize("role", list(Role))
def test_any_role_registers_a_device(
    api: TestClient, world: World, bearer: Bearer, role: Role
) -> None:
    user = world.users.add(phone="+201000000055", role=role)
    response = api.put(
        DEVICES, json={"fcm_token": TOKEN, "platform": "ANDROID"}, headers=bearer(user)
    )
    assert response.status_code == 204
    assert world.devices.rows[TOKEN] == (user.id, "ANDROID")


def test_token_moves_to_the_new_user(
    api: TestClient, world: World, bearer: Bearer, manager: Any, citizen: Any
) -> None:
    api.put(DEVICES, json={"fcm_token": TOKEN, "platform": "ANDROID"}, headers=bearer(manager))
    api.put(DEVICES, json={"fcm_token": TOKEN, "platform": "IOS"}, headers=bearer(citizen))
    assert world.devices.rows == {TOKEN: (citizen.id, "IOS")}


def test_delete_only_own_token_and_idempotent(
    api: TestClient, world: World, bearer: Bearer, manager: Any, citizen: Any
) -> None:
    api.put(DEVICES, json={"fcm_token": TOKEN, "platform": "ANDROID"}, headers=bearer(citizen))

    assert api.delete(f"{DEVICES}/{TOKEN}", headers=bearer(manager)).status_code == 204
    assert TOKEN in world.devices.rows  # not the manager's token
    assert api.delete(f"{DEVICES}/{TOKEN}", headers=bearer(citizen)).status_code == 204
    assert world.devices.rows == {}
    assert api.delete(f"{DEVICES}/{TOKEN}", headers=bearer(citizen)).status_code == 204


@pytest.mark.parametrize(
    "body",
    [
        {"fcm_token": TOKEN, "platform": "WEB"},
        {"fcm_token": "", "platform": "ANDROID"},
        {"platform": "ANDROID"},
    ],
)
def test_device_validation(api: TestClient, bearer: Bearer, citizen: Any, body: Any) -> None:
    response = api.put(DEVICES, json=body, headers=bearer(citizen))
    assert response.status_code == 422
    assert TOKEN not in response.text  # never echoed


def test_device_routes_need_a_token(api: TestClient) -> None:
    assert api.put(DEVICES, json={"fcm_token": TOKEN, "platform": "IOS"}).status_code == 401
    assert api.delete(f"{DEVICES}/{TOKEN}").status_code == 401


# ------------------------------------------------------------------ staff: guards
def test_staff_routes_are_manager_only(
    api: TestClient, world: World, bearer: Bearer, citizen: Any
) -> None:
    worker = world.users.add(phone="+201000000004", role=Role.WORKER)
    dispatcher = world.users.add(phone="+201000000002", role=Role.DISPATCHER)
    calls: list[tuple[str, str, Any]] = [
        ("GET", STAFF, None),
        ("POST", STAFF, {"full_name": "New W", "phone_number": "01000000066", "role": "WORKER"}),
        ("PATCH", f"{STAFF}/{worker.id}", {"is_active": False}),
    ]
    for method, path, body in calls:
        assert api.request(method, path, json=body).status_code == 401
        for user in (citizen, worker, dispatcher):
            response = api.request(method, path, json=body, headers=bearer(user))
            assert response.status_code == 403
            assert response.json()["code"] == "AUTH_ROLE_FORBIDDEN"


# ------------------------------------------------------------------ staff: list
def test_list_skips_citizens_and_paginates(
    api: TestClient, world: World, bearer: Bearer, manager: Any, citizen: Any
) -> None:
    workers = [world.users.add(phone=f"+20100000002{i}", role=Role.WORKER) for i in range(3)]

    first = api.get(STAFF, params={"limit": 2}, headers=bearer(manager)).json()
    assert [i["id"] for i in first["items"]] == [str(manager.id), str(workers[0].id)]
    assert first["next_cursor"]
    second = api.get(
        STAFF, params={"limit": 2, "cursor": first["next_cursor"]}, headers=bearer(manager)
    ).json()
    assert [i["id"] for i in second["items"]] == [str(workers[1].id), str(workers[2].id)]
    assert second["next_cursor"] is None
    item = first["items"][0]
    assert set(item) == {"id", "full_name", "phone_number", "role", "is_active", "created_at"}
    assert item["phone_number"] == "+201000000001"
    assert item["created_at"].endswith("Z")

    only_workers = api.get(STAFF, params={"role": "WORKER"}, headers=bearer(manager)).json()
    assert {i["role"] for i in only_workers["items"]} == {"WORKER"}


@pytest.mark.parametrize(
    "params", [{"role": "CITIZEN"}, {"limit": 0}, {"limit": 101}, {"cursor": "garbage!"}]
)
def test_list_validation(api: TestClient, bearer: Bearer, manager: Any, params: Any) -> None:
    response = api.get(STAFF, params=params, headers=bearer(manager))
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_FAILED"


# ------------------------------------------------------------------ staff: create
def test_create_staff_with_unusable_password(
    api: TestClient, world: World, bearer: Bearer, manager: Any
) -> None:
    response = api.post(
        STAFF,
        json={"full_name": " Wael Worker ", "phone_number": "01000000066", "role": "WORKER"},
        headers=bearer(manager),
    )

    assert response.status_code == 201
    user = response.json()["user"]
    assert user["role"] == "WORKER"
    assert user["is_active"] is True
    assert user["full_name"] == "Wael Worker"
    assert user["phone_number"] == "+201000000066"
    stored = world.users.by_id[next(u for u in world.users.by_id if str(u) == user["id"])]
    assert stored.kyc_status is KycStatus.VERIFIED
    assert stored.password_hash.startswith(UNUSABLE_HASH_PREFIX)
    audit = [e for e in world.audit.entries if e.action == "STAFF_CREATED"]
    assert audit[0].actor_id == manager.id
    assert "+201000000066" not in str(audit[0].details)
    # an unusable hash never logs in
    login = api.post(
        "/api/identity/auth/login", json={"phone_number": "01000000066", "password": "x"}
    )
    assert login.status_code == 401


def test_new_staff_sets_password_with_reset_then_logs_in(
    api: TestClient, world: World, bearer: Bearer, manager: Any
) -> None:
    api.post(
        STAFF,
        json={"full_name": "Wael Worker", "phone_number": "01000000066", "role": "WORKER"},
        headers=bearer(manager),
    )
    otp_id = api.post(
        "/api/identity/otp/request", json={"phone_number": "01000000066", "purpose": "RESET"}
    ).json()["otp_id"]
    code = world.jobs.codes_for("+201000000066")[-1]
    reset = api.post(
        "/api/identity/auth/password-reset",
        json={"otp_id": otp_id, "code": code, "new_password": "Worker-pass-1"},
    )
    assert reset.status_code == 204
    login = api.post(
        "/api/identity/auth/login",
        json={"phone_number": "01000000066", "password": "Worker-pass-1"},
    )
    assert login.status_code == 200
    assert login.json()["user"]["role"] == "WORKER"


def test_create_staff_duplicate_phone_is_409(
    api: TestClient, bearer: Bearer, manager: Any, citizen: Any
) -> None:
    response = api.post(
        STAFF,
        json={"full_name": "Dup", "phone_number": "01000000009", "role": "DISPATCHER"},
        headers=bearer(manager),
    )
    assert response.status_code == 409
    assert response.json()["code"] == "PHONE_ALREADY_REGISTERED"


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"full_name": "X", "phone_number": "01000000066", "role": "WORKER"}, "full_name"),
        ({"full_name": "Ok Name", "phone_number": "123", "role": "WORKER"}, "phone_number"),
        ({"full_name": "Ok Name", "phone_number": "01000000066", "role": "CITIZEN"}, "body.role"),
    ],
)
def test_create_staff_validation(
    api: TestClient, bearer: Bearer, manager: Any, body: Any, field: str
) -> None:
    response = api.post(STAFF, json=body, headers=bearer(manager))
    assert response.status_code == 422
    assert response.json()["errors"][0]["field"] == field


# ------------------------------------------------------------------ staff: patch
def _login(api: TestClient, phone: str) -> str:
    response = api.post(
        "/api/identity/auth/login", json={"phone_number": phone, "password": "CityPulse-dev-2026"}
    )
    token: str = response.json()["refresh_token"]
    return token


@pytest.mark.parametrize(
    "body", [{"role": "DISPATCHER"}, {"is_active": False}, {"role": "MANAGER", "is_active": True}]
)
def test_patch_revokes_tokens_on_role_change_or_deactivation(
    api: TestClient, world: World, bearer: Bearer, manager: Any, body: Any
) -> None:
    worker = world.users.add(phone="+201000000004", role=Role.WORKER)
    refresh = _login(api, "+201000000004")

    response = api.patch(f"{STAFF}/{worker.id}", json=body, headers=bearer(manager))

    assert response.status_code == 200
    user = response.json()["user"]
    assert user["role"] == body.get("role", "WORKER")
    assert user["is_active"] is body.get("is_active", True)
    assert world.tokens.active(worker.id) == 0
    again = api.post("/api/identity/auth/refresh", json={"refresh_token": refresh})
    assert again.status_code in {401, 403}
    assert [e.action for e in world.audit.entries].count("STAFF_UPDATED") == 1


def test_patch_without_role_or_active_change_keeps_sessions(
    api: TestClient, world: World, bearer: Bearer, manager: Any
) -> None:
    worker = world.users.add(phone="+201000000004", role=Role.WORKER)
    _login(api, "+201000000004")
    response = api.patch(
        f"{STAFF}/{worker.id}", json={"role": "WORKER", "is_active": True}, headers=bearer(manager)
    )
    assert response.status_code == 200
    assert world.tokens.active(worker.id) == 1


def test_patch_citizen_or_unknown_is_404(
    api: TestClient, bearer: Bearer, manager: Any, citizen: Any
) -> None:
    for target in (citizen.id, uuid4()):
        response = api.patch(
            f"{STAFF}/{target}", json={"is_active": False}, headers=bearer(manager)
        )
        assert response.status_code == 404
        assert response.json()["code"] == "NOT_FOUND"


@pytest.mark.parametrize(
    ("body", "field"), [({"role": "WORKER"}, "role"), ({"is_active": False}, "is_active")]
)
def test_manager_cannot_demote_or_deactivate_self(
    api: TestClient, world: World, bearer: Bearer, manager: Any, body: Any, field: str
) -> None:
    response = api.patch(f"{STAFF}/{manager.id}", json=body, headers=bearer(manager))
    assert response.status_code == 422
    problem = response.json()
    assert problem["code"] == "VALIDATION_FAILED"
    assert problem["errors"][0]["field"] == field
    assert world.users.by_id[manager.id].role is Role.MANAGER
    assert world.users.by_id[manager.id].is_active is True
