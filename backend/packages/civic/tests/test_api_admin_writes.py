"""P6-01 R11 (API + PostGIS): departments, categories and zones writes (§21.1).

Rows created here are removed in teardown (the PostGIS server is shared by every module and
other files expect exactly the seeded 5 departments / 5 categories / 4 zones / 5 crews). Test
zones sit near 10° N 10° E, far outside the seeded city. The category cache is never cleared
(D5-2): the catalog test injects a 3 s TTL instead of 60 s.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from civic.adapters.admin_repository import SqlAdminConfig
from civic.adapters.category_cache import CachedCategoryCatalog, SqlCategoryCatalog
from civic.api.deps import CATEGORY_SERVICE_ATTR
from civic.domain.categories import CategoryService
from civic.main import API_PREFIX

DEPARTMENTS = f"{API_PREFIX}/departments"
CATEGORIES = f"{API_PREFIX}/categories"
ZONES = f"{API_PREFIX}/zones"
NON_MANAGERS = ["CITIZEN", "WORKER", "DISPATCHER"]
SQUARE = {
    "type": "Polygon",
    "coordinates": [[[10.0, 10.0], [10.01, 10.0], [10.01, 10.01], [10.0, 10.01], [10.0, 10.0]]],
}
BOW_TIE = {
    "type": "Polygon",
    "coordinates": [[[10.0, 10.0], [10.01, 10.01], [10.01, 10.0], [10.0, 10.01], [10.0, 10.0]]],
}
CLEANUP = (
    "TRUNCATE civic.tickets CASCADE",
    "DELETE FROM civic.crew_members WHERE crew_id > 5",
    "DELETE FROM civic.crews WHERE id > 5",
    "DELETE FROM civic.categories WHERE id > 5",
    "DELETE FROM civic.departments WHERE id > 5",
    "DELETE FROM civic.zones WHERE id > 4",
    "DELETE FROM civic.audit_log WHERE action IN ('CONFIG_CREATED', 'CONFIG_UPDATED',"
    " 'CREW_MEMBER_ADDED', 'CREW_MEMBER_UPDATED', 'CREW_MEMBER_REMOVED')",
)


@pytest.fixture
async def api(world: Any) -> AsyncIterator[Any]:
    """``world`` plus teardown of every config row this module creates."""
    try:
        yield world
    finally:
        for statement in CLEANUP:
            await world.sql(statement)


def manager(world: Any) -> tuple[dict[str, str], Any]:
    sub = uuid4()
    return world.auth("MANAGER", sub=sub), sub


async def audit_rows(world: Any, target_type: str, target_id: str) -> list[Any]:
    return await world.sql(
        "SELECT actor_id, action, details FROM civic.audit_log"
        " WHERE target_type = :t AND target_id = :i ORDER BY id",
        {"t": target_type, "i": target_id},
    )


def problem(resp: Any, status: int, code: str) -> dict[str, Any]:
    assert resp.status_code == status, resp.text
    assert resp.headers["content-type"] == "application/problem+json"
    body: dict[str, Any] = resp.json()
    assert body["code"] == code
    return body


# ---------------------------------------------------------------- guards
@pytest.mark.parametrize(
    ("method", "url"),
    [
        ("GET", DEPARTMENTS),
        ("POST", DEPARTMENTS),
        ("PATCH", f"{DEPARTMENTS}/1"),
        ("POST", CATEGORIES),
        ("PATCH", f"{CATEGORIES}/1"),
        ("POST", ZONES),
        ("PATCH", f"{ZONES}/1"),
    ],
)
async def test_writes_are_manager_only(api: Any, method: str, url: str) -> None:
    resp = await api.client.request(method, url, json={})
    problem(resp, 401, "AUTH_REQUIRED")
    for role in NON_MANAGERS:
        resp = await api.client.request(method, url, json={}, headers=api.auth(role))
        problem(resp, 403, "AUTH_ROLE_FORBIDDEN")


# ---------------------------------------------------------------- departments
async def test_department_create_list_patch_and_audit(api: Any) -> None:
    headers, sub = manager(api)
    resp = await api.client.post(
        DEPARTMENTS, json={"code": " T_PARKS ", "name": " Parks Maintenance "}, headers=headers
    )
    assert resp.status_code == 201, resp.text
    dept = resp.json()
    assert {k: dept[k] for k in ("code", "name", "is_active")} == {
        "code": "T_PARKS",
        "name": "Parks Maintenance",
        "is_active": True,
    }
    assert set(dept) == {"id", "code", "name", "is_active", "created_at"}

    listed = (await api.client.get(DEPARTMENTS, headers=headers)).json()
    assert [d["id"] for d in listed] == sorted(d["id"] for d in listed)
    assert listed[-1] == dept

    resp = await api.client.patch(
        f"{DEPARTMENTS}/{dept['id']}", json={"is_active": False}, headers=headers
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["is_active"] is False

    rows = await audit_rows(api, "department", str(dept["id"]))
    assert [(r.actor_id, r.action, r.details) for r in rows] == [
        (sub, "CONFIG_CREATED", {"fields": ["code", "name"]}),
        (sub, "CONFIG_UPDATED", {"fields": ["is_active"], "is_active": False}),
    ]
    assert "Parks" not in json.dumps([r.details for r in rows])


async def test_duplicate_code_is_409(api: Any) -> None:
    headers, _ = manager(api)
    seeded_code = (await api.sql("SELECT code FROM civic.departments WHERE id = 1"))[0].code
    resp = await api.client.post(
        DEPARTMENTS, json={"code": seeded_code, "name": "Again"}, headers=headers
    )
    body = problem(resp, 409, "CODE_ALREADY_EXISTS")
    assert seeded_code in body["detail"]
    assert body["type"].endswith("/code-already-exists")


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"code": "t_lower", "name": "x"}, "code"),
        ({"code": "T", "name": "x"}, "code"),
        ({"code": "T_OK", "name": "   "}, "name"),
        ({"code": "T_OK", "name": "x" * 81}, "name"),
        ({"code": "T_OK"}, "name"),
        ({"code": "T_OK", "name": "x", "is_active": True}, "is_active"),
    ],
)
async def test_department_create_validation(api: Any, body: dict[str, Any], field: str) -> None:
    headers, _ = manager(api)
    resp = await api.client.post(DEPARTMENTS, json=body, headers=headers)
    problem(resp, 422, "VALIDATION_FAILED")
    assert resp.json()["errors"][0]["field"] == field


async def test_department_patch_rules(api: Any) -> None:
    headers, _ = manager(api)
    problem(
        await api.client.patch(f"{DEPARTMENTS}/1", json={}, headers=headers),
        422,
        "VALIDATION_FAILED",
    )
    resp = await api.client.patch(f"{DEPARTMENTS}/1", json={"code": "X_NEW"}, headers=headers)
    problem(resp, 422, "VALIDATION_FAILED")
    assert resp.json()["errors"][0]["field"] == "code"
    resp = await api.client.patch(f"{DEPARTMENTS}/1", json={"name": None}, headers=headers)
    problem(resp, 422, "VALIDATION_FAILED")
    assert resp.json()["errors"][0]["field"] == "name"
    for unknown in (999, 99_999):
        resp = await api.client.patch(
            f"{DEPARTMENTS}/{unknown}", json={"name": ""}, headers=headers
        )
        problem(resp, 404, "NOT_FOUND")  # 404 before the name check


# ---------------------------------------------------------------- categories
async def _department(api: Any, headers: dict[str, str], code: str = "T_DEPT") -> int:
    resp = await api.client.post(DEPARTMENTS, json={"code": code, "name": "Dept"}, headers=headers)
    assert resp.status_code == 201, resp.text
    dept_id: int = resp.json()["id"]
    return dept_id


async def test_category_create_patch_and_inactive_list(api: Any) -> None:
    headers, sub = manager(api)
    dept_id = await _department(api, headers)
    max_order = (await api.sql("SELECT max(sort_order) AS m FROM civic.categories"))[0].m
    resp = await api.client.post(
        CATEGORIES,
        json={"code": "T_BENCHES", "name": "Benches", "department_id": dept_id, "sla_hours": 96},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    category = resp.json()
    assert category["sort_order"] == max_order + 1
    assert category["is_active"] is True
    assert set(category) == {
        "id", "code", "name", "department_id", "sla_hours", "sort_order", "is_active",
    }  # fmt: skip

    resp = await api.client.patch(
        f"{CATEGORIES}/{category['id']}",
        json={"is_active": False, "sla_hours": 48, "sort_order": 0},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    assert (resp.json()["sla_hours"], resp.json()["sort_order"]) == (48, 0)

    everything = await api.client.get(f"{CATEGORIES}?include_inactive=true", headers=headers)
    assert everything.status_code == 200
    rows = everything.json()
    assert rows[0]["id"] == category["id"]  # sort_order 0 first
    assert rows[0]["is_active"] is False
    assert len(rows) == 6
    rows = await audit_rows(api, "category", str(category["id"]))
    assert [r.details for r in rows] == [
        {"fields": ["code", "name", "department_id", "sla_hours", "sort_order"]},
        {"fields": ["is_active", "sla_hours", "sort_order"], "is_active": False},
    ]
    assert {r.actor_id for r in rows} == {sub}


@pytest.mark.parametrize("role", NON_MANAGERS)
async def test_include_inactive_is_manager_only(api: Any, role: str) -> None:
    resp = await api.client.get(f"{CATEGORIES}?include_inactive=true", headers=api.auth(role))
    problem(resp, 403, "AUTH_ROLE_FORBIDDEN")
    resp = await api.client.get(f"{CATEGORIES}?include_inactive=false", headers=api.auth(role))
    assert resp.status_code == 200
    assert all(c["is_active"] for c in resp.json())


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"sla_hours": 0}, "sla_hours"),
        ({"sla_hours": 721}, "sla_hours"),
        ({"sort_order": -1}, "sort_order"),
        ({"sort_order": 32_768}, "sort_order"),
        ({"department_id": 999}, "department_id"),
        ({"code": "T_C2"}, "code"),
    ],
)
async def test_category_patch_validation(api: Any, body: dict[str, Any], field: str) -> None:
    headers, _ = manager(api)
    resp = await api.client.patch(f"{CATEGORIES}/1", json=body, headers=headers)
    problem(resp, 422, "VALIDATION_FAILED")
    assert resp.json()["errors"][0]["field"] == field


async def test_category_create_codes(api: Any) -> None:
    headers, _ = manager(api)
    base = {"name": "x", "department_id": 1, "sla_hours": 24}
    resp = await api.client.post(
        CATEGORIES, json={**base, "code": "ROADS_PAVEMENT"}, headers=headers
    )
    problem(resp, 409, "CODE_ALREADY_EXISTS")
    resp = await api.client.post(
        CATEGORIES, json={**base, "code": "T_NEW", "department_id": 999}, headers=headers
    )
    problem(resp, 422, "VALIDATION_FAILED")
    assert resp.json()["errors"][0]["field"] == "department_id"
    problem(
        await api.client.patch(f"{CATEGORIES}/999", json={"sla_hours": 0}, headers=headers),
        404,
        "NOT_FOUND",
    )


async def test_catalog_hides_categories_of_inactive_departments(api: Any, api_db: Any) -> None:
    """``GET /categories`` = active categories of active departments, after the cache TTL."""
    engine = create_async_engine(api_db.url("civic_svc"), poolclass=NullPool)
    short = CategoryService(
        CachedCategoryCatalog(api.redis, SqlCategoryCatalog(engine, timeout_s=2.0), ttl_s=3),
        all_reader=SqlAdminConfig(engine),
    )
    setattr(api.app.state, CATEGORY_SERVICE_ATTR, short)
    try:
        headers, _ = manager(api)
        dept_id = await _department(api, headers, "T_HIDE")
        resp = await api.client.post(
            CATEGORIES,
            json={"code": "T_HIDDEN", "name": "Hidden", "department_id": dept_id, "sla_hours": 9},
            headers=headers,
        )
        category_id = resp.json()["id"]
        citizen = api.auth("CITIZEN")
        assert category_id in [
            c["id"] for c in (await api.client.get(CATEGORIES, headers=citizen)).json()
        ]
        await api.client.patch(
            f"{DEPARTMENTS}/{dept_id}", json={"is_active": False}, headers=headers
        )
        # still cached (no explicit clear, D5-2) ...
        assert category_id in [
            c["id"] for c in (await api.client.get(CATEGORIES, headers=citizen)).json()
        ]
        async with asyncio.timeout(10):  # ... until the (injected) TTL runs out
            while True:
                listed = (await api.client.get(CATEGORIES, headers=citizen)).json()
                if category_id not in [c["id"] for c in listed]:
                    break
                await asyncio.sleep(0.2)
        assert len(listed) == 5
    finally:
        await engine.dispose()


# ---------------------------------------------------------------- zones
async def test_zone_create_patch_and_geometry(api: Any) -> None:
    headers, _ = manager(api)
    resp = await api.client.post(
        ZONES, json={"name": "T Zone", "boundary": SQUARE}, headers=headers
    )
    assert resp.status_code == 201, resp.text
    zone = resp.json()
    assert zone["boundary"]["type"] == "Polygon"
    assert zone["boundary"]["coordinates"][0][0] == [10.0, 10.0]

    resp = await api.client.patch(
        f"{ZONES}/{zone['id']}", json={"is_active": False}, headers=headers
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["is_active"] is False

    moved = json.loads(json.dumps(SQUARE).replace("10.01", "10.02"))
    resp = await api.client.patch(
        f"{ZONES}/{zone['id']}", json={"boundary": moved}, headers=headers
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["boundary"]["coordinates"][0][1] == [10.02, 10.0]

    rows = await audit_rows(api, "zone", str(zone["id"]))
    assert [r.details for r in rows] == [
        {"fields": ["name", "boundary"]},
        {"fields": ["is_active"], "is_active": False},
        {"fields": ["boundary"]},
    ]


async def test_bow_tie_is_rejected_by_st_isvalid(api: Any) -> None:
    headers, _ = manager(api)
    resp = await api.client.post(ZONES, json={"name": "Bow", "boundary": BOW_TIE}, headers=headers)
    body = problem(resp, 422, "INVALID_GEOMETRY")
    assert body["errors"][0]["field"] == "boundary"
    assert body["errors"][0]["code"] == "INVALID_GEOMETRY"
    resp = await api.client.patch(f"{ZONES}/1", json={"boundary": BOW_TIE}, headers=headers)
    problem(resp, 422, "INVALID_GEOMETRY")
    assert (await api.sql("SELECT count(*) AS n FROM civic.zones"))[0].n == 4


@pytest.mark.parametrize(
    "boundary",
    [
        {"type": "MultiPolygon", "coordinates": [SQUARE["coordinates"]]},
        {"type": "Polygon", "coordinates": [[[10.0, 10.0], [10.01, 10.0], [10.0, 10.0]]]},
        {
            "type": "Polygon",
            "coordinates": [
                [[10.0, 10.0], [10.01, 10.0], [10.02, 10.0], [10.0, 10.0]]  # collinear: no area
            ],
        },
        {"type": "Polygon", "coordinates": [[[10, 10], [10, 10], [10, 10], [10, 10]]]},
    ],
)
async def test_zone_shape_problems(api: Any, boundary: Any) -> None:
    headers, _ = manager(api)
    resp = await api.client.post(ZONES, json={"name": "Bad", "boundary": boundary}, headers=headers)
    problem(resp, 422, "INVALID_GEOMETRY")


async def test_zone_patch_unknown_is_404(api: Any) -> None:
    headers, _ = manager(api)
    resp = await api.client.patch(f"{ZONES}/999", json={"boundary": BOW_TIE}, headers=headers)
    problem(resp, 404, "NOT_FOUND")


def test_openapi_documents_the_routes(world: Any) -> None:
    paths = world.app.openapi()["paths"]
    expected = {
        ("/api/civic/departments", "get"): {"401", "403"},
        ("/api/civic/departments", "post"): {"401", "403", "409", "422"},
        ("/api/civic/departments/{department_id}", "patch"): {"401", "403", "404", "422"},
        ("/api/civic/categories", "get"): {"401", "403", "422", "503"},
        ("/api/civic/categories", "post"): {"401", "403", "409", "422"},
        ("/api/civic/categories/{category_id}", "patch"): {"401", "403", "404", "422"},
        ("/api/civic/zones", "post"): {"401", "403", "422"},
        ("/api/civic/zones/{zone_id}", "patch"): {"401", "403", "404", "422"},
    }
    for (path, method), codes in expected.items():
        op = paths[path][method]
        assert op["tags"] == ["Admin & Analytics"]
        assert op["summary"]
        assert codes == {c for c in op["responses"] if c.startswith(("4", "5"))}
