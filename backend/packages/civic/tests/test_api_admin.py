"""P3-01 R1/R2: ``GET /categories`` (cache 60 s, Redis-down fallback) and ``GET /zones``."""

from __future__ import annotations

import logging
from typing import Any

import pytest

from civic.adapters.category_cache import CACHE_KEY
from civic.main import API_PREFIX

ROLES = ["CITIZEN", "WORKER", "DISPATCHER", "MANAGER"]
SEEDED = [
    {
        "id": i,
        "code": code,
        "name": name,
        "department_id": i,
        "sla_hours": sla,
        "sort_order": i,  # P6-01: additive CategoryOut fields (§21.1)
        "is_active": True,
    }
    for i, code, name, sla in (
        (1, "ROADS_PAVEMENT", "Roads & Pavement", 72),
        (2, "STREET_LIGHTING", "Street Lighting", 48),
        (3, "WATER_SEWAGE", "Water & Sewage", 24),
        (4, "WASTE_MANAGEMENT", "Waste Management", 24),
        (5, "PARKS_PUBLIC", "Parks & Public Property", 96),
    )
]


@pytest.mark.parametrize("role", ROLES)
async def test_categories_for_every_role(world: Any, role: str) -> None:
    resp = await world.client.get(f"{API_PREFIX}/categories", headers=world.auth(role))
    assert resp.status_code == 200
    assert resp.json() == SEEDED


async def test_categories_need_a_token(world: Any) -> None:
    resp = await world.client.get(f"{API_PREFIX}/categories")
    assert resp.status_code == 401
    assert resp.headers["content-type"] == "application/problem+json"
    assert resp.json()["code"] == "AUTH_REQUIRED"


async def test_category_cache_hit_and_expiry(world: Any) -> None:
    url, headers = f"{API_PREFIX}/categories", world.auth()
    assert len((await world.client.get(url, headers=headers)).json()) == 5
    assert 0 < await world.redis.ttl(CACHE_KEY) <= 60

    await world.sql("UPDATE civic.categories SET is_active = false WHERE id = 5")
    try:
        # Cached for 60 s and never cleared explicitly (D5-2): the change is not visible yet.
        assert len((await world.client.get(url, headers=headers)).json()) == 5
        await world.redis.delete(CACHE_KEY)  # = the 60 s TTL ran out
        body = (await world.client.get(url, headers=headers)).json()
        assert [c["id"] for c in body] == [1, 2, 3, 4]
    finally:
        await world.sql("UPDATE civic.categories SET is_active = true WHERE id = 5")


async def test_categories_follow_sort_order(world: Any) -> None:
    await world.sql("UPDATE civic.categories SET sort_order = 0 WHERE id = 4")
    try:
        body = (await world.client.get(f"{API_PREFIX}/categories", headers=world.auth())).json()
        assert [c["id"] for c in body] == [4, 1, 2, 3, 5]
    finally:
        await world.sql("UPDATE civic.categories SET sort_order = 4 WHERE id = 4")


async def test_categories_when_redis_is_down(
    down_world: Any, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.WARNING, logger="civic.categories")
    for _ in range(3):
        resp = await down_world.client.get(f"{API_PREFIX}/categories", headers=down_world.auth())
        assert resp.status_code == 200
        assert resp.json() == SEEDED
    warnings = [r for r in caplog.records if r.getMessage() == "category cache unavailable"]
    assert len(warnings) == 1  # at most once per minute


async def test_zones_for_managers(world: Any) -> None:
    resp = await world.client.get(f"{API_PREFIX}/zones", headers=world.auth("MANAGER"))
    assert resp.status_code == 200
    zones = resp.json()
    assert [(z["id"], z["name"]) for z in zones] == [
        (1, "Downtown"),
        (2, "Zamalek"),
        (3, "Garden City"),
        (4, "Dokki"),
    ]
    for zone in zones:
        assert zone["is_active"] is True
        assert zone["boundary"]["type"] == "Polygon"
        ring = zone["boundary"]["coordinates"][0]
        assert ring[0] == ring[-1]  # closed ring
        lng, lat = ring[0]
        assert 31 < lng < 32
        assert 29 < lat < 31


@pytest.mark.parametrize("role", ["CITIZEN", "WORKER", "DISPATCHER"])
async def test_zones_are_manager_only(world: Any, role: str) -> None:
    resp = await world.client.get(f"{API_PREFIX}/zones", headers=world.auth(role))
    assert resp.status_code == 403
    assert resp.json()["code"] == "AUTH_ROLE_FORBIDDEN"


async def test_zones_need_a_token(world: Any) -> None:
    resp = await world.client.get(f"{API_PREFIX}/zones")
    assert resp.status_code == 401
    assert resp.json()["code"] == "AUTH_REQUIRED"
