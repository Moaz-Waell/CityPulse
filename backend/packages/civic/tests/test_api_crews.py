"""P5-01 R11: ``GET /crews`` (MANAGER, tag ``Admin & Analytics``)."""

from __future__ import annotations

from typing import Any

import pytest

from civic.main import API_PREFIX

CREWS = f"{API_PREFIX}/crews"


async def test_manager_lists_every_crew_by_id(world: Any) -> None:
    await world.sql("UPDATE civic.crews SET is_active = false WHERE id = 3")
    try:
        resp = await world.client.get(CREWS, headers=world.auth("MANAGER"))
    finally:
        await world.sql("UPDATE civic.crews SET is_active = true WHERE id = 3")
    assert resp.status_code == 200, resp.text
    crews = resp.json()
    assert [c["id"] for c in crews] == [1, 2, 3, 4, 5]
    assert crews[0] == {
        "id": 1,
        "name": "Downtown Roads Crew",
        "zone_id": 1,
        "department_id": 1,
        "is_active": True,
    }
    assert crews[2]["is_active"] is False


async def test_crews_guards(world: Any) -> None:
    resp = await world.client.get(CREWS)
    assert resp.status_code == 401
    assert resp.json()["code"] == "AUTH_REQUIRED"


@pytest.mark.parametrize("role", ["CITIZEN", "WORKER", "DISPATCHER"])
async def test_crews_is_for_managers(world: Any, role: str) -> None:
    resp = await world.client.get(CREWS, headers=world.auth(role))
    assert resp.status_code == 403
    assert resp.json()["code"] == "AUTH_ROLE_FORBIDDEN"


def test_openapi_tag(world: Any) -> None:
    op = world.app.openapi()["paths"]["/api/civic/crews"]["get"]
    assert op["tags"] == ["Admin & Analytics"]
    assert op["summary"]
    assert {"401", "403"} <= set(op["responses"])
