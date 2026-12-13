"""P6-01 R11 (API + PostGIS): crew writes and members (§21.1).

Crews created here are removed in teardown (other files expect exactly the 5 seeded crews).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any
from uuid import uuid4

import pytest

from civic.main import API_PREFIX

CREWS = f"{API_PREFIX}/crews"
CLEANUP = (
    "TRUNCATE civic.tickets CASCADE",
    "DELETE FROM civic.crew_members WHERE crew_id > 5",
    "DELETE FROM civic.crews WHERE id > 5",
    "DELETE FROM civic.audit_log WHERE action IN ('CONFIG_CREATED', 'CONFIG_UPDATED',"
    " 'CREW_MEMBER_ADDED', 'CREW_MEMBER_UPDATED', 'CREW_MEMBER_REMOVED')",
)


@pytest.fixture
async def api(world: Any) -> AsyncIterator[Any]:
    try:
        yield world
    finally:
        for statement in CLEANUP:
            await world.sql(statement)


def problem(resp: Any, status: int, code: str) -> dict[str, Any]:
    assert resp.status_code == status, resp.text
    assert resp.headers["content-type"] == "application/problem+json"
    body: dict[str, Any] = resp.json()
    assert body["code"] == code
    return body


async def new_crew(api: Any, headers: dict[str, str]) -> dict[str, Any]:
    resp = await api.client.post(
        CREWS, json={"name": " T Crew ", "zone_id": 1, "department_id": 1}, headers=headers
    )
    assert resp.status_code == 201, resp.text
    crew: dict[str, Any] = resp.json()
    return crew


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", ""),
        ("PATCH", "/1"),
        ("GET", "/1/members"),
        ("POST", "/1/members"),
        ("DELETE", f"/1/members/{uuid4()}"),
    ],
)
async def test_manager_only(api: Any, method: str, path: str) -> None:
    problem(await api.client.request(method, f"{CREWS}{path}", json={}), 401, "AUTH_REQUIRED")
    for role in ("CITIZEN", "WORKER", "DISPATCHER"):
        resp = await api.client.request(method, f"{CREWS}{path}", json={}, headers=api.auth(role))
        problem(resp, 403, "AUTH_ROLE_FORBIDDEN")


async def test_crew_create_and_patch(api: Any) -> None:
    sub = uuid4()
    headers = api.auth("MANAGER", sub=sub)
    crew = await new_crew(api, headers)
    assert crew == {
        "id": crew["id"],
        "name": "T Crew",
        "zone_id": 1,
        "department_id": 1,
        "is_active": True,
    }
    resp = await api.client.patch(
        f"{CREWS}/{crew['id']}", json={"is_active": False, "zone_id": 2}, headers=headers
    )
    assert resp.status_code == 200, resp.text
    assert (resp.json()["is_active"], resp.json()["zone_id"]) == (False, 2)
    rows = await api.sql(
        "SELECT actor_id, action, details FROM civic.audit_log WHERE target_type = 'crew'"
        " AND target_id = :i ORDER BY id",
        {"i": str(crew["id"])},
    )
    assert [(r.actor_id, r.action, r.details) for r in rows] == [
        (sub, "CONFIG_CREATED", {"fields": ["name", "zone_id", "department_id"]}),
        (sub, "CONFIG_UPDATED", {"fields": ["is_active", "zone_id"], "is_active": False}),
    ]


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"name": "C", "zone_id": 999, "department_id": 1}, "zone_id"),
        ({"name": "C", "zone_id": 1, "department_id": 999}, "department_id"),
        ({"name": "", "zone_id": 1, "department_id": 1}, "name"),
        ({"name": "C", "zone_id": 1}, "department_id"),
    ],
)
async def test_crew_create_validation(api: Any, body: dict[str, Any], field: str) -> None:
    resp = await api.client.post(CREWS, json=body, headers=api.auth("MANAGER"))
    problem(resp, 422, "VALIDATION_FAILED")
    assert resp.json()["errors"][0]["field"] == field


async def test_crew_patch_rules(api: Any) -> None:
    headers = api.auth("MANAGER")
    problem(
        await api.client.patch(f"{CREWS}/999", json={"name": ""}, headers=headers), 404, "NOT_FOUND"
    )
    resp = await api.client.patch(f"{CREWS}/1", json={"zone_id": 999}, headers=headers)
    problem(resp, 422, "VALIDATION_FAILED")
    assert resp.json()["errors"][0]["field"] == "zone_id"
    problem(
        await api.client.patch(f"{CREWS}/1", json={}, headers=headers), 422, "VALIDATION_FAILED"
    )


async def test_member_add_readd_delete(api: Any) -> None:
    sub = uuid4()
    headers = api.auth("MANAGER", sub=sub)
    crew_id = (await new_crew(api, headers))["id"]
    members = f"{CREWS}/{crew_id}/members"
    lead, worker = uuid4(), uuid4()

    resp = await api.client.post(
        members, json={"user_id": str(worker), "display_name": " Omar "}, headers=headers
    )
    assert resp.status_code == 201, resp.text
    added = resp.json()
    assert {k: added[k] for k in ("crew_id", "user_id", "display_name", "is_lead")} == {
        "crew_id": crew_id,
        "user_id": str(worker),
        "display_name": "Omar",
        "is_lead": False,
    }
    assert "joined_at" in added

    # already a member: 200, is_lead changed
    resp = await api.client.post(
        members,
        json={"user_id": str(worker), "display_name": "Omar", "is_lead": True},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["is_lead"] is True
    # same values again: 200, no audit row
    resp = await api.client.post(
        members, json={"user_id": str(worker), "display_name": "Omar"}, headers=headers
    )
    assert resp.status_code == 200
    assert resp.json()["is_lead"] is True  # left out → unchanged

    await api.client.post(
        members, json={"user_id": str(lead), "display_name": "Zed", "is_lead": False},
        headers=headers,
    )  # fmt: skip
    listed = (await api.client.get(members, headers=headers)).json()
    assert [m["user_id"] for m in listed] == [str(worker), str(lead)]  # lead first

    resp = await api.client.delete(f"{members}/{worker}", headers=headers)
    assert resp.status_code == 204
    assert resp.content == b""
    problem(await api.client.delete(f"{members}/{worker}", headers=headers), 404, "NOT_FOUND")

    rows = await api.sql(
        "SELECT actor_id, action, target_id, details FROM civic.audit_log"
        " WHERE target_type = 'crew_member' AND target_id = :i ORDER BY id",
        {"i": f"{crew_id}:{worker}"},
    )
    assert [(r.action, r.details) for r in rows] == [
        ("CREW_MEMBER_ADDED", {"fields": ["display_name", "is_lead"]}),
        ("CREW_MEMBER_UPDATED", {"fields": ["is_lead"]}),
        ("CREW_MEMBER_REMOVED", {"fields": []}),
    ]
    assert {r.actor_id for r in rows} == {sub}
    assert "Omar" not in str([r.details for r in rows])


async def test_members_of_unknown_crew(api: Any) -> None:
    headers = api.auth("MANAGER")
    problem(await api.client.get(f"{CREWS}/999/members", headers=headers), 404, "NOT_FOUND")
    resp = await api.client.post(
        f"{CREWS}/999/members", json={"user_id": str(uuid4()), "display_name": "X"},
        headers=headers,
    )  # fmt: skip
    problem(resp, 404, "NOT_FOUND")
    problem(
        await api.client.delete(f"{CREWS}/999/members/{uuid4()}", headers=headers), 404, "NOT_FOUND"
    )


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"user_id": "not-a-uuid", "display_name": "X"}, "user_id"),
        ({"display_name": "X"}, "user_id"),
        ({"user_id": "00000000-0000-4000-8000-000000000001", "display_name": " "}, "display_name"),
        (
            {"user_id": "00000000-0000-4000-8000-000000000001", "display_name": "x" * 121},
            "display_name",
        ),
        (
            {"user_id": "00000000-0000-4000-8000-000000000001", "display_name": "X", "role": "W"},
            "role",
        ),
    ],
)
async def test_member_validation(api: Any, body: dict[str, Any], field: str) -> None:
    resp = await api.client.post(f"{CREWS}/1/members", json=body, headers=api.auth("MANAGER"))
    problem(resp, 422, "VALIDATION_FAILED")
    assert resp.json()["errors"][0]["field"] == field


def test_openapi_documents_the_routes(world: Any) -> None:
    paths = world.app.openapi()["paths"]
    expected = {
        ("/api/civic/crews", "post"): {"401", "403", "422"},
        ("/api/civic/crews/{crew_id}", "patch"): {"401", "403", "404", "422"},
        ("/api/civic/crews/{crew_id}/members", "get"): {"401", "403", "404", "422"},
        ("/api/civic/crews/{crew_id}/members", "post"): {"401", "403", "404", "422"},
        ("/api/civic/crews/{crew_id}/members/{user_id}", "delete"): {"401", "403", "404", "422"},
    }
    for (path, method), codes in expected.items():
        op = paths[path][method]
        assert op["tags"] == ["Admin & Analytics"]
        assert op["summary"]
        assert codes == {c for c in op["responses"] if c.startswith(("4", "5"))}
    assert "201" in paths["/api/civic/crews/{crew_id}/members"]["post"]["responses"]
    assert "204" in paths["/api/civic/crews/{crew_id}/members/{user_id}"]["delete"]["responses"]
