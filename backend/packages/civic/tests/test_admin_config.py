"""P6-01 R11 (unit): admin config rules and use-case order (§21.1), on an in-memory fake."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest

from civic.domain.access import (
    CODE_ALREADY_EXISTS,
    INVALID_GEOMETRY,
    NOT_FOUND,
    VALIDATION_FAILED,
    Caller,
    InvalidInputError,
    NotFoundError,
)
from civic.domain.admin_config import (
    AdminConfigService,
    CategoryPatch,
    CodeAlreadyExistsError,
    CrewMember,
    CrewPatch,
    Department,
    DepartmentPatch,
    MemberWrite,
    NewCategory,
    NewCrew,
    ZonePatch,
    check_polygon,
    clean_name,
    normalise_code,
)
from civic.domain.categories import Zone
from civic.domain.ports import Category
from civic.domain.work_orders import Crew

NOW = datetime(2026, 12, 12, 10, 0, tzinfo=UTC)
MANAGER = Caller(sub=uuid4(), role="MANAGER", kyc_status="VERIFIED")
SQUARE = {
    "type": "Polygon",
    "coordinates": [[[10.0, 10.0], [10.01, 10.0], [10.01, 10.01], [10.0, 10.01], [10.0, 10.0]]],
}


# ---------------------------------------------------------------- pure rules
@pytest.mark.parametrize("raw", ["PARKS", "  PARKS_MAINT ", "A1", "X" + "Y" * 39])
def test_code_accepted(raw: str) -> None:
    assert normalise_code(raw) == raw.strip()


@pytest.mark.parametrize("raw", ["parks", "P", "1PARKS", "PARKS-MAINT", "", "X" * 41, "_A"])
def test_code_rejected_without_case_folding(raw: str) -> None:
    with pytest.raises(InvalidInputError) as err:
        normalise_code(raw)
    assert err.value.field == "code"
    assert err.value.code == VALIDATION_FAILED


def test_name_trimmed_and_bounded() -> None:
    assert clean_name("  Parks  ") == "Parks"
    assert clean_name("x" * 80) == "x" * 80
    for bad in ("", "   ", "x" * 81):
        with pytest.raises(InvalidInputError) as err:
            clean_name(bad)
        assert err.value.field == "name"
    assert clean_name("y" * 120, field="display_name", max_len=120) == "y" * 120
    with pytest.raises(InvalidInputError) as err:
        clean_name("y" * 121, field="display_name", max_len=120)
    assert err.value.field == "display_name"


def test_polygon_accepted_and_normalised() -> None:
    clean = check_polygon({"type": "Polygon", "coordinates": [[[1, 2], [3, 2], [3, 4], [1, 2]]]})
    assert clean == {
        "type": "Polygon",
        "coordinates": [[[1.0, 2.0], [3.0, 2.0], [3.0, 4.0], [1.0, 2.0]]],
    }


def _ring(n: int) -> list[list[float]]:
    points = [[float(i) / 1000, float(i % 2) / 1000] for i in range(n - 1)]
    return [*points, points[0]]


@pytest.mark.parametrize(
    "boundary",
    [
        None,
        "POLYGON((0 0, 1 0, 1 1, 0 0))",
        {"type": "MultiPolygon", "coordinates": [SQUARE["coordinates"]]},
        {"type": "Polygon"},
        {"type": "Polygon", "coordinates": []},
        {"type": "Polygon", "coordinates": [_ring(5), _ring(5)]},  # a hole
        {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [0, 0]]]},  # 3 positions
        {"type": "Polygon", "coordinates": [_ring(501)]},
        {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1]]]},  # open
        {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1, 5], [0, 0]]]},
        {"type": "Polygon", "coordinates": [[[0, 0], [181, 0], [1, 1], [0, 0]]]},
        {"type": "Polygon", "coordinates": [[[0, 0], [1, 91], [1, 1], [0, 0]]]},
        {"type": "Polygon", "coordinates": [[[0, 0], [True, 0], [1, 1], [0, 0]]]},
        {"type": "Polygon", "coordinates": [[[0, 0], ["1", 0], [1, 1], [0, 0]]]},
        {"type": "Polygon", "coordinates": [[[0, 0], [float("nan"), 0], [1, 1], [0, 0]]]},
        {**SQUARE, "crs": {}},
    ],
)
def test_polygon_shape_rules(boundary: Any) -> None:
    with pytest.raises(InvalidInputError) as err:
        check_polygon(boundary)
    assert err.value.field == "boundary"
    assert err.value.code == INVALID_GEOMETRY


def test_polygon_ring_limits() -> None:
    assert len(check_polygon({"type": "Polygon", "coordinates": [_ring(500)]})["coordinates"][0])
    assert check_polygon({"type": "Polygon", "coordinates": [_ring(4)]})


# ---------------------------------------------------------------- fake repository
class FakeTx:
    def __init__(self, store: FakeStore) -> None:
        self.s = store

    async def list_departments(self) -> list[Department]:
        return sorted(self.s.departments.values(), key=lambda d: d.id)

    async def department(self, department_id: int, *, lock: bool = False) -> Department | None:
        self.s.calls.append(("department", department_id))
        return self.s.departments.get(department_id)

    async def department_code_taken(self, code: str) -> bool:
        return any(d.code == code for d in self.s.departments.values())

    async def insert_department(self, code: str, name: str) -> Department:
        if self.s.race:
            raise CodeAlreadyExistsError(code)
        d = Department(len(self.s.departments) + 1, code, name, True, NOW)
        self.s.departments[d.id] = d
        return d

    async def update_department(self, department_id: int, changes: dict[str, Any]) -> Department:
        d = replace(self.s.departments[department_id], **changes)
        self.s.departments[department_id] = d
        return d

    async def list_categories(self) -> list[Category]:
        return list(self.s.categories.values())

    async def category(self, category_id: int, *, lock: bool = False) -> Category | None:
        return self.s.categories.get(category_id)

    async def category_code_taken(self, code: str) -> bool:
        return any(c.code == code for c in self.s.categories.values())

    async def insert_category(self, new: NewCategory) -> Category:
        order = new.sort_order
        if order is None:
            order = max((c.sort_order for c in self.s.categories.values()), default=0) + 1
        c = Category(
            len(self.s.categories) + 1, new.code, new.name, new.department_id, new.sla_hours, order
        )
        self.s.categories[c.id] = c
        return c

    async def update_category(self, category_id: int, changes: dict[str, Any]) -> Category:
        c = replace(self.s.categories[category_id], **changes)
        self.s.categories[category_id] = c
        return c

    async def zone_exists(self, zone_id: int) -> bool:
        return zone_id in self.s.zones

    async def zone(self, zone_id: int, *, lock: bool = False) -> Zone | None:
        return self.s.zones.get(zone_id)

    async def geometry_ok(self, boundary: dict[str, Any]) -> bool:
        self.s.calls.append(("geometry_ok", 0))
        return self.s.geometry_ok

    async def insert_zone(self, name: str, boundary: dict[str, Any]) -> Zone:
        z = Zone(len(self.s.zones) + 1, name, True, boundary)
        self.s.zones[z.id] = z
        return z

    async def update_zone(self, zone_id: int, changes: dict[str, Any]) -> Zone:
        z = replace(self.s.zones[zone_id], **changes)
        self.s.zones[zone_id] = z
        return z

    async def crew(self, crew_id: int, *, lock: bool = False) -> Crew | None:
        return self.s.crews.get(crew_id)

    async def insert_crew(self, new: NewCrew) -> Crew:
        c = Crew(len(self.s.crews) + 1, new.name, new.zone_id, new.department_id, True)
        self.s.crews[c.id] = c
        return c

    async def update_crew(self, crew_id: int, changes: dict[str, Any]) -> Crew:
        c = replace(self.s.crews[crew_id], **changes)
        self.s.crews[crew_id] = c
        return c

    async def list_members(self, crew_id: int) -> list[CrewMember]:
        return [m for (c, _), m in self.s.members.items() if c == crew_id]

    async def member(self, crew_id: int, user_id: UUID, *, lock: bool = False) -> CrewMember | None:
        return self.s.members.get((crew_id, user_id))

    async def upsert_member(self, crew_id: int, write: MemberWrite) -> tuple[CrewMember, bool]:
        old = self.s.members.get((crew_id, write.user_id))
        is_lead = write.is_lead if write.is_lead is not None else (old.is_lead if old else False)
        m = CrewMember(crew_id, write.user_id, write.display_name, is_lead, NOW)
        self.s.members[(crew_id, write.user_id)] = m
        return m, old is None

    async def delete_member(self, crew_id: int, user_id: UUID) -> bool:
        return self.s.members.pop((crew_id, user_id), None) is not None

    async def audit(
        self, actor_id: UUID, action: str, target_type: str, target_id: str, details: Any
    ) -> None:
        self.s.audits.append((actor_id, action, target_type, target_id, details))


class FakeStore:
    def __init__(self) -> None:
        self.departments = {1: Department(1, "ROADS", "Roads", True, NOW)}
        self.categories = {1: Category(1, "POTHOLE", "Pothole", 1, 72, 1)}
        self.zones = {1: Zone(1, "Downtown", True, SQUARE)}
        self.crews = {1: Crew(1, "Crew A", 1, 1, True)}
        self.members: dict[tuple[int, UUID], CrewMember] = {}
        self.audits: list[tuple[Any, ...]] = []
        self.calls: list[tuple[str, int]] = []
        self.race = False
        self.geometry_ok = True

    @asynccontextmanager
    async def begin(self) -> AsyncIterator[FakeTx]:
        yield FakeTx(self)


@pytest.fixture
def store() -> FakeStore:
    return FakeStore()


@pytest.fixture
def service(store: FakeStore) -> AdminConfigService:
    return AdminConfigService(store)


# ---------------------------------------------------------------- use cases
async def test_create_department_audits_field_names_only(
    service: AdminConfigService, store: FakeStore
) -> None:
    d = await service.create_department(MANAGER, " PARKS_MAINT ", " Parks Maintenance ")
    assert (d.code, d.name) == ("PARKS_MAINT", "Parks Maintenance")
    assert store.audits == [
        (MANAGER.sub, "CONFIG_CREATED", "department", "2", {"fields": ["code", "name"]})
    ]


async def test_duplicate_code_and_race_give_409(
    service: AdminConfigService, store: FakeStore
) -> None:
    with pytest.raises(CodeAlreadyExistsError) as err:
        await service.create_department(MANAGER, "ROADS", "Again")
    assert err.value.code == CODE_ALREADY_EXISTS
    assert "ROADS" in err.value.detail
    store.race = True
    with pytest.raises(CodeAlreadyExistsError):
        await service.create_department(MANAGER, "NEW_ONE", "New")
    assert store.audits == []


async def test_patch_unknown_id_is_404_before_range_checks(service: AdminConfigService) -> None:
    for bad_id in (99, 0, -1, 40_000):
        with pytest.raises(NotFoundError) as err:
            await service.update_category(MANAGER, bad_id, CategoryPatch(sla_hours=0))
        assert err.value.code == NOT_FOUND
    with pytest.raises(InvalidInputError) as err2:
        await service.update_category(MANAGER, 1, CategoryPatch(sla_hours=0))
    assert err2.value.field == "sla_hours"


async def test_update_department_records_changes_and_is_active(
    service: AdminConfigService, store: FakeStore
) -> None:
    d = await service.update_department(MANAGER, 1, DepartmentPatch(is_active=False))
    assert d.is_active is False
    assert store.audits[-1][1:] == (
        "CONFIG_UPDATED",
        "department",
        "1",
        {"fields": ["is_active"], "is_active": False},
    )


async def test_patch_without_change_writes_nothing(
    service: AdminConfigService, store: FakeStore
) -> None:
    await service.update_department(MANAGER, 1, DepartmentPatch(name="Roads", is_active=True))
    assert store.audits == []


async def test_category_rules(service: AdminConfigService, store: FakeStore) -> None:
    new = NewCategory(code="PARKS", name="Parks", department_id=1, sla_hours=96)
    c = await service.create_category(MANAGER, new)
    assert c.sort_order == 2  # max + 1
    assert store.audits[-1][3:] == (
        str(c.id),
        {"fields": ["code", "name", "department_id", "sla_hours", "sort_order"]},
    )
    for field, bad in (
        ("sla_hours", replace(new, code="A1", sla_hours=0)),
        ("sla_hours", replace(new, code="A1", sla_hours=721)),
        ("sort_order", replace(new, code="A1", sort_order=-1)),
        ("sort_order", replace(new, code="A1", sort_order=32_768)),
        ("department_id", replace(new, code="A1", department_id=7)),
        ("department_id", replace(new, code="A1", department_id=99_999)),
    ):
        with pytest.raises(InvalidInputError) as err:
            await service.create_category(MANAGER, bad)
        assert err.value.field == field
    with pytest.raises(InvalidInputError) as err:
        await service.update_category(MANAGER, 1, CategoryPatch(department_id=5))
    assert err.value.field == "department_id"


async def test_zone_shape_checked_before_postgis(
    service: AdminConfigService, store: FakeStore
) -> None:
    with pytest.raises(InvalidInputError):
        await service.create_zone(MANAGER, "Open ring", {"type": "Polygon", "coordinates": [[]]})
    assert ("geometry_ok", 0) not in store.calls
    store.geometry_ok = False
    with pytest.raises(InvalidInputError) as err:
        await service.create_zone(MANAGER, "Bow tie", SQUARE)
    assert err.value.code == INVALID_GEOMETRY
    store.geometry_ok = True
    zone = await service.create_zone(MANAGER, "New", SQUARE)
    assert store.audits[-1] == (
        MANAGER.sub,
        "CONFIG_CREATED",
        "zone",
        str(zone.id),
        {"fields": ["name", "boundary"]},
    )
    await service.update_zone(MANAGER, zone.id, ZonePatch(boundary=SQUARE))
    assert store.audits[-1][4] == {"fields": ["boundary"]}  # never the geometry itself


async def test_crew_references(service: AdminConfigService, store: FakeStore) -> None:
    with pytest.raises(InvalidInputError) as err:
        await service.create_crew(MANAGER, NewCrew(name="C", zone_id=9, department_id=1))
    assert err.value.field == "zone_id"
    with pytest.raises(InvalidInputError) as err:
        await service.create_crew(MANAGER, NewCrew(name="C", zone_id=1, department_id=9))
    assert err.value.field == "department_id"
    with pytest.raises(NotFoundError):
        await service.update_crew(MANAGER, 9, CrewPatch(name=""))
    crew = await service.update_crew(MANAGER, 1, CrewPatch(is_active=False))
    assert crew.is_active is False


async def test_member_add_update_remove(service: AdminConfigService, store: FakeStore) -> None:
    user = uuid4()
    _, inserted = await service.put_member(MANAGER, 1, MemberWrite(user, " Ali "))
    assert inserted
    assert store.audits[-1][1:4] == ("CREW_MEMBER_ADDED", "crew_member", f"1:{user}")
    # same values again: 200, no audit row
    count = len(store.audits)
    _, inserted = await service.put_member(MANAGER, 1, MemberWrite(user, "Ali"))
    assert not inserted
    assert len(store.audits) == count
    member, _ = await service.put_member(MANAGER, 1, MemberWrite(user, "Ali", is_lead=True))
    assert member.is_lead
    assert store.audits[-1][1] == "CREW_MEMBER_UPDATED"
    assert store.audits[-1][4] == {"fields": ["is_lead"]}
    await service.remove_member(MANAGER, 1, user)
    assert store.audits[-1][1] == "CREW_MEMBER_REMOVED"
    with pytest.raises(NotFoundError):
        await service.remove_member(MANAGER, 1, user)
    with pytest.raises(NotFoundError):
        await service.list_members(42)
    with pytest.raises(InvalidInputError) as err:
        await service.put_member(MANAGER, 1, MemberWrite(user, "x" * 121))
    assert err.value.field == "display_name"
    for audit in store.audits:
        assert "Ali" not in str(audit)
