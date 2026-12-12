"""Admin configuration writes (P6-01, architecture.md §21.1, ADR-009, QA 5.5): departments,
categories, zones, crews and crew members. Pure Python: rules, ports, use cases.

Check order of every write (the first failure answers): unknown id in the path → ``404
NOT_FOUND`` → shape and range rules (``code``, names, ``sla_hours``, ``sort_order``, zone ring) →
``422 VALIDATION_FAILED`` / ``INVALID_GEOMETRY`` → duplicate ``code`` → ``409 CODE_ALREADY_EXISTS``
→ unknown ``department_id`` / ``zone_id`` → ``422 VALIDATION_FAILED`` (field named) → PostGIS
``ST_IsValid`` + area → write + one ``civic.audit_log`` row, all in **one** transaction.

The request DTOs check only types, required fields and ``extra="forbid"``; every range lives here
so it runs after the ``404`` (same order rule as P5-02). Audit ``details`` carry field **names**
only (and the new ``is_active``): never a name, a ``display_name`` or a geometry.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol
from uuid import UUID

from civic.domain.access import (
    CODE_ALREADY_EXISTS,
    INVALID_GEOMETRY,
    NOT_FOUND,
    Caller,
    ConflictError,
    InvalidInputError,
    NotFoundError,
)
from civic.domain.categories import Zone
from civic.domain.ports import Category
from civic.domain.work_orders import Crew

CODE_RE = re.compile(r"^[A-Z][A-Z0-9_]{1,39}$")
NAME_MAX = 80
DISPLAY_NAME_MAX = 120
SLA_HOURS_MIN, SLA_HOURS_MAX = 1, 720
SORT_ORDER_MIN, SORT_ORDER_MAX = 0, 32_767
RING_MIN, RING_MAX = 4, 500
#: Largest id of a SMALLINT (departments, categories) and INT (zones, crews) primary key: a path
#: or body id beyond it cannot exist, so it is answered like any unknown id (never a DB error).
SMALLINT_MAX = 32_767
INT_MAX = 2_147_483_647

# civic.audit_log values (§21.1)
CONFIG_CREATED = "CONFIG_CREATED"
CONFIG_UPDATED = "CONFIG_UPDATED"
CREW_MEMBER_ADDED = "CREW_MEMBER_ADDED"
CREW_MEMBER_UPDATED = "CREW_MEMBER_UPDATED"
CREW_MEMBER_REMOVED = "CREW_MEMBER_REMOVED"
DEPARTMENT, CATEGORY, ZONE, CREW, CREW_MEMBER = (
    "department",
    "category",
    "zone",
    "crew",
    "crew_member",
)


# ---------------------------------------------------------------- entities
@dataclass(frozen=True, slots=True)
class Department:
    id: int
    code: str
    name: str
    is_active: bool
    created_at: datetime


@dataclass(frozen=True, slots=True)
class CrewMember:
    """``civic.crew_members``; ``display_name`` is a snapshot of the staff ``full_name``."""

    crew_id: int
    user_id: UUID
    display_name: str
    is_lead: bool
    joined_at: datetime


# ---------------------------------------------------------------- inputs (None = not given)
@dataclass(frozen=True, slots=True)
class DepartmentPatch:
    name: str | None = None
    is_active: bool | None = None


@dataclass(frozen=True, slots=True)
class NewCategory:
    code: str
    name: str
    department_id: int
    sla_hours: int
    sort_order: int | None = None


@dataclass(frozen=True, slots=True)
class CategoryPatch:
    name: str | None = None
    department_id: int | None = None
    sla_hours: int | None = None
    sort_order: int | None = None
    is_active: bool | None = None


@dataclass(frozen=True, slots=True)
class ZonePatch:
    name: str | None = None
    boundary: Any = None
    is_active: bool | None = None


@dataclass(frozen=True, slots=True)
class NewCrew:
    name: str
    zone_id: int
    department_id: int


@dataclass(frozen=True, slots=True)
class CrewPatch:
    name: str | None = None
    zone_id: int | None = None
    department_id: int | None = None
    is_active: bool | None = None


@dataclass(frozen=True, slots=True)
class MemberWrite:
    user_id: UUID
    display_name: str
    is_lead: bool | None = None


# ---------------------------------------------------------------- errors
class CodeAlreadyExistsError(ConflictError):
    """``409 CODE_ALREADY_EXISTS``; ``detail`` names the code (a config key, never PII)."""

    def __init__(self, code: str) -> None:
        super().__init__(CODE_ALREADY_EXISTS, f"The code {code} is already in use.")


def invalid_geometry(detail: str) -> InvalidInputError:
    return InvalidInputError("boundary", detail, code=INVALID_GEOMETRY)


def not_found(what: str) -> NotFoundError:
    return NotFoundError(NOT_FOUND, f"No {what} with this id.")


# ---------------------------------------------------------------- pure rules
def normalise_code(value: str) -> str:
    """Trimmed ``code``; must match ``^[A-Z][A-Z0-9_]{1,39}$`` (no case folding)."""
    code = value.strip()
    if not CODE_RE.fullmatch(code):
        raise InvalidInputError(
            "code",
            "Use 2-40 capital letters, digits or underscores, starting with a letter.",
        )
    return code


def clean_name(value: str, *, field: str = "name", max_len: int = NAME_MAX) -> str:
    """Trimmed text of 1..``max_len`` characters."""
    text = value.strip()
    if not 1 <= len(text) <= max_len:
        raise InvalidInputError(field, f"Use 1 to {max_len} characters.")
    return text


def check_range(field: str, value: int, low: int, high: int) -> int:
    if not low <= value <= high:
        raise InvalidInputError(field, f"Use a whole number from {low} to {high}.")
    return value


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)


def check_polygon(boundary: Any) -> dict[str, Any]:
    """The shape rules of §21.1 that need no database, else ``422 INVALID_GEOMETRY``.

    GeoJSON ``Polygon`` with exactly one ring (no holes in M3); ring closed (first = last
    position); 4-500 positions; each ``[lng, lat]`` with lng -180..180, lat -90..90. Returns a
    clean ``{"type": "Polygon", "coordinates": [[[lng, lat], ...]]}`` (floats only).
    PostGIS ``ST_IsValid`` and the area are checked by the adapter afterwards.
    """
    if not isinstance(boundary, dict) or boundary.get("type") != "Polygon":
        raise invalid_geometry("The boundary must be a GeoJSON Polygon.")
    if set(boundary) - {"type", "coordinates", "bbox"}:
        raise invalid_geometry("The boundary has unknown members.")
    rings = boundary.get("coordinates")
    if not isinstance(rings, list) or len(rings) != 1 or not isinstance(rings[0], list):
        raise invalid_geometry("The boundary must have exactly one ring (no holes).")
    ring = rings[0]
    if not RING_MIN <= len(ring) <= RING_MAX:
        raise invalid_geometry(f"The ring must have {RING_MIN} to {RING_MAX} positions.")
    positions: list[list[float]] = []
    for position in ring:
        if (
            not isinstance(position, list)
            or len(position) != 2
            or not all(_is_number(v) for v in position)
        ):
            raise invalid_geometry("Each position must be [lng, lat].")
        lng, lat = float(position[0]), float(position[1])
        if not (-180 <= lng <= 180 and -90 <= lat <= 90):
            raise invalid_geometry("A position is outside lng -180..180 / lat -90..90.")
        positions.append([lng, lat])
    if positions[0] != positions[-1]:
        raise invalid_geometry("The ring must be closed (first position = last position).")
    return {"type": "Polygon", "coordinates": [positions]}


def details(fields: Sequence[str], is_active: bool | None = None) -> dict[str, Any]:
    """Audit ``details``: changed field names, plus the new ``is_active`` when it changed."""
    out: dict[str, Any] = {"fields": list(fields)}
    if is_active is not None:
        out["is_active"] = is_active
    return out


def _changes(current: Any, given: dict[str, Any]) -> dict[str, Any]:
    """Given values that differ from ``current`` (attribute access); ``None`` = not given."""
    return {k: v for k, v in given.items() if v is not None and getattr(current, k) != v}


# ---------------------------------------------------------------- ports
class AdminConfigTx(Protocol):
    """One open transaction (READ COMMITTED). ``lock=True`` reads ``FOR UPDATE``."""

    # departments
    async def list_departments(self) -> list[Department]: ...
    async def department(self, department_id: int, *, lock: bool = False) -> Department | None: ...
    async def department_code_taken(self, code: str) -> bool: ...
    async def insert_department(self, code: str, name: str) -> Department:
        """:class:`CodeAlreadyExistsError` on a unique violation (race)."""
        ...

    async def update_department(
        self, department_id: int, changes: dict[str, Any]
    ) -> Department: ...

    # categories
    async def list_categories(self) -> list[Category]:
        """Every category, ordered by ``sort_order``, ``id``."""
        ...

    async def category(self, category_id: int, *, lock: bool = False) -> Category | None: ...
    async def category_code_taken(self, code: str) -> bool: ...
    async def insert_category(self, new: NewCategory) -> Category:
        """``sort_order`` None → ``COALESCE(max(sort_order), 0) + 1`` in the same statement.

        :class:`CodeAlreadyExistsError` on a unique violation (race)."""
        ...

    async def update_category(self, category_id: int, changes: dict[str, Any]) -> Category: ...

    # zones
    async def zone_exists(self, zone_id: int) -> bool: ...
    async def zone(self, zone_id: int, *, lock: bool = False) -> Zone | None: ...
    async def geometry_ok(self, boundary: dict[str, Any]) -> bool:
        """PostGIS ``ST_IsValid`` and ``ST_Area > 0`` of the (shape-checked) polygon."""
        ...

    async def insert_zone(self, name: str, boundary: dict[str, Any]) -> Zone: ...
    async def update_zone(self, zone_id: int, changes: dict[str, Any]) -> Zone: ...

    # crews
    async def crew(self, crew_id: int, *, lock: bool = False) -> Crew | None: ...
    async def insert_crew(self, new: NewCrew) -> Crew: ...
    async def update_crew(self, crew_id: int, changes: dict[str, Any]) -> Crew: ...

    # members
    async def list_members(self, crew_id: int) -> list[CrewMember]:
        """Ordered by ``is_lead`` desc, ``joined_at``, ``user_id``."""
        ...

    async def member(
        self, crew_id: int, user_id: UUID, *, lock: bool = False
    ) -> CrewMember | None: ...

    async def upsert_member(self, crew_id: int, write: MemberWrite) -> tuple[CrewMember, bool]:
        """``INSERT … ON CONFLICT DO UPDATE``; the flag is ``True`` when a row was inserted."""
        ...

    async def delete_member(self, crew_id: int, user_id: UUID) -> bool: ...

    # audit
    async def audit(
        self,
        actor_id: UUID,
        action: str,
        target_type: str,
        target_id: str,
        details: dict[str, Any],
    ) -> None: ...


class AdminConfigRepository(Protocol):
    def begin(self) -> AbstractAsyncContextManager[AdminConfigTx]:
        """One transaction: commits on a clean exit, rolls back on any exception."""
        ...


# ---------------------------------------------------------------- use cases
class AdminConfigService:
    """The MANAGER config writes of §21.1 (the role is checked by the controller)."""

    def __init__(self, repo: AdminConfigRepository) -> None:
        self._repo = repo

    # ------------------------------------------------ departments
    async def list_departments(self) -> list[Department]:
        async with self._repo.begin() as tx:
            return await tx.list_departments()

    async def create_department(self, caller: Caller, code: str, name: str) -> Department:
        code, name = normalise_code(code), clean_name(name)
        async with self._repo.begin() as tx:
            if await tx.department_code_taken(code):
                raise CodeAlreadyExistsError(code)
            department = await tx.insert_department(code, name)
            await tx.audit(
                caller.sub,
                CONFIG_CREATED,
                DEPARTMENT,
                str(department.id),
                details(["code", "name"]),
            )
            return department

    async def update_department(
        self, caller: Caller, department_id: int, patch: DepartmentPatch
    ) -> Department:
        async with self._repo.begin() as tx:
            current = (
                await tx.department(department_id, lock=True)
                if 1 <= department_id <= SMALLINT_MAX
                else None
            )
            if current is None:
                raise not_found("department")
            given = {
                "name": None if patch.name is None else clean_name(patch.name),
                "is_active": patch.is_active,
            }
            changes = _changes(current, given)
            if not changes:
                return current
            department = await tx.update_department(department_id, changes)
            await self._audit_update(tx, caller, DEPARTMENT, department_id, changes)
            return department

    # ------------------------------------------------ categories
    async def list_categories(self) -> list[Category]:
        """Every category (active or not) for the manager, from PostgreSQL (not the cache)."""
        async with self._repo.begin() as tx:
            return await tx.list_categories()

    async def create_category(self, caller: Caller, new: NewCategory) -> Category:
        clean = NewCategory(
            code=normalise_code(new.code),
            name=clean_name(new.name),
            department_id=new.department_id,
            sla_hours=check_range("sla_hours", new.sla_hours, SLA_HOURS_MIN, SLA_HOURS_MAX),
            sort_order=None
            if new.sort_order is None
            else check_range("sort_order", new.sort_order, SORT_ORDER_MIN, SORT_ORDER_MAX),
        )
        async with self._repo.begin() as tx:
            if await tx.category_code_taken(clean.code):
                raise CodeAlreadyExistsError(clean.code)
            await self._require_department(tx, clean.department_id)
            category = await tx.insert_category(clean)
            await tx.audit(
                caller.sub,
                CONFIG_CREATED,
                CATEGORY,
                str(category.id),
                details(["code", "name", "department_id", "sla_hours", "sort_order"]),
            )
            return category

    async def update_category(
        self, caller: Caller, category_id: int, patch: CategoryPatch
    ) -> Category:
        async with self._repo.begin() as tx:
            current = (
                await tx.category(category_id, lock=True)
                if 1 <= category_id <= SMALLINT_MAX
                else None
            )
            if current is None:
                raise not_found("category")
            given = {
                "name": None if patch.name is None else clean_name(patch.name),
                "department_id": patch.department_id,
                "sla_hours": None
                if patch.sla_hours is None
                else check_range("sla_hours", patch.sla_hours, SLA_HOURS_MIN, SLA_HOURS_MAX),
                "sort_order": None
                if patch.sort_order is None
                else check_range("sort_order", patch.sort_order, SORT_ORDER_MIN, SORT_ORDER_MAX),
                "is_active": patch.is_active,
            }
            changes = _changes(current, given)
            if "department_id" in changes:
                await self._require_department(tx, changes["department_id"])
            if not changes:
                return current
            category = await tx.update_category(category_id, changes)
            await self._audit_update(tx, caller, CATEGORY, category_id, changes)
            return category

    # ------------------------------------------------ zones
    async def create_zone(self, caller: Caller, name: str, boundary: Any) -> Zone:
        clean_name_ = clean_name(name)
        polygon = check_polygon(boundary)  # before any PostGIS call (it raises on bad input)
        async with self._repo.begin() as tx:
            await self._require_valid_geometry(tx, polygon)
            zone = await tx.insert_zone(clean_name_, polygon)
            await tx.audit(
                caller.sub, CONFIG_CREATED, ZONE, str(zone.id), details(["name", "boundary"])
            )
            return zone

    async def update_zone(self, caller: Caller, zone_id: int, patch: ZonePatch) -> Zone:
        """A new boundary never re-zones existing tickets (§21.1)."""
        async with self._repo.begin() as tx:
            current = await tx.zone(zone_id, lock=True) if 1 <= zone_id <= INT_MAX else None
            if current is None:
                raise not_found("zone")
            name = None if patch.name is None else clean_name(patch.name)
            polygon = None if patch.boundary is None else check_polygon(patch.boundary)
            changes = _changes(current, {"name": name, "is_active": patch.is_active})
            if polygon is not None:
                await self._require_valid_geometry(tx, polygon)
                changes["boundary"] = polygon  # geometry: always written when given
            if not changes:
                return current
            zone = await tx.update_zone(zone_id, changes)
            await self._audit_update(tx, caller, ZONE, zone_id, changes)
            return zone

    # ------------------------------------------------ crews
    async def create_crew(self, caller: Caller, new: NewCrew) -> Crew:
        clean = NewCrew(
            name=clean_name(new.name), zone_id=new.zone_id, department_id=new.department_id
        )
        async with self._repo.begin() as tx:
            await self._require_zone(tx, clean.zone_id)
            await self._require_department(tx, clean.department_id)
            crew = await tx.insert_crew(clean)
            await tx.audit(
                caller.sub,
                CONFIG_CREATED,
                CREW,
                str(crew.id),
                details(["name", "zone_id", "department_id"]),
            )
            return crew

    async def update_crew(self, caller: Caller, crew_id: int, patch: CrewPatch) -> Crew:
        """Deactivating never touches work orders (new assignments get ``422 CREW_INACTIVE``)."""
        async with self._repo.begin() as tx:
            current = await self._require_crew(tx, crew_id, lock=True)
            given = {
                "name": None if patch.name is None else clean_name(patch.name),
                "zone_id": patch.zone_id,
                "department_id": patch.department_id,
                "is_active": patch.is_active,
            }
            changes = _changes(current, given)
            if "zone_id" in changes:
                await self._require_zone(tx, changes["zone_id"])
            if "department_id" in changes:
                await self._require_department(tx, changes["department_id"])
            if not changes:
                return current
            crew = await tx.update_crew(crew_id, changes)
            await self._audit_update(tx, caller, CREW, crew_id, changes)
            return crew

    # ------------------------------------------------ members
    async def list_members(self, crew_id: int) -> list[CrewMember]:
        async with self._repo.begin() as tx:
            await self._require_crew(tx, crew_id)
            return await tx.list_members(crew_id)

    async def put_member(
        self, caller: Caller, crew_id: int, write: MemberWrite
    ) -> tuple[CrewMember, bool]:
        """Add (``True``) or update (``False``) a membership. Civic cannot check the user's role
        (CLAUDE.md rule 6): the console offers only WORKER staff."""
        async with self._repo.begin() as tx:
            await self._require_crew(tx, crew_id)
            clean = MemberWrite(
                user_id=write.user_id,
                display_name=clean_name(
                    write.display_name, field="display_name", max_len=DISPLAY_NAME_MAX
                ),
                is_lead=write.is_lead,
            )
            # The pre-read only tells whether a value changed; created-or-not comes from upsert.
            before = await tx.member(crew_id, clean.user_id, lock=True)
            member, inserted = await tx.upsert_member(crew_id, clean)
            target = f"{crew_id}:{member.user_id}"
            if inserted:
                await tx.audit(
                    caller.sub,
                    CREW_MEMBER_ADDED,
                    CREW_MEMBER,
                    target,
                    details(["display_name", "is_lead"]),
                )
            else:
                changed = [
                    f
                    for f in ("display_name", "is_lead")
                    if before is None or getattr(before, f) != getattr(member, f)
                ]
                if changed:
                    await tx.audit(
                        caller.sub, CREW_MEMBER_UPDATED, CREW_MEMBER, target, details(changed)
                    )
            return member, inserted

    async def remove_member(self, caller: Caller, crew_id: int, user_id: UUID) -> None:
        async with self._repo.begin() as tx:
            await self._require_crew(tx, crew_id)
            if not await tx.delete_member(crew_id, user_id):
                raise not_found("crew member")
            await tx.audit(
                caller.sub, CREW_MEMBER_REMOVED, CREW_MEMBER, f"{crew_id}:{user_id}", details([])
            )

    # ------------------------------------------------ helpers
    @staticmethod
    async def _audit_update(
        tx: AdminConfigTx, caller: Caller, target_type: str, target_id: int, changes: dict[str, Any]
    ) -> None:
        await tx.audit(
            caller.sub,
            CONFIG_UPDATED,
            target_type,
            str(target_id),
            details(sorted(changes), changes.get("is_active")),
        )

    @staticmethod
    async def _require_department(tx: AdminConfigTx, department_id: int) -> None:
        if not 1 <= department_id <= SMALLINT_MAX or await tx.department(department_id) is None:
            raise InvalidInputError("department_id", "Choose an existing department.")

    @staticmethod
    async def _require_zone(tx: AdminConfigTx, zone_id: int) -> None:
        if not 1 <= zone_id <= INT_MAX or not await tx.zone_exists(zone_id):
            raise InvalidInputError("zone_id", "Choose an existing zone.")

    @staticmethod
    async def _require_crew(tx: AdminConfigTx, crew_id: int, *, lock: bool = False) -> Crew:
        crew = await tx.crew(crew_id, lock=lock) if 1 <= crew_id <= INT_MAX else None
        if crew is None:
            raise not_found("crew")
        return crew

    @staticmethod
    async def _require_valid_geometry(tx: AdminConfigTx, polygon: dict[str, Any]) -> None:
        if not await tx.geometry_ok(polygon):
            raise invalid_geometry(
                "The boundary is not a valid polygon (it crosses itself or has no area)."
            )


__all__ = [
    "AdminConfigRepository",
    "AdminConfigService",
    "AdminConfigTx",
    "CategoryPatch",
    "CodeAlreadyExistsError",
    "CrewMember",
    "CrewPatch",
    "Department",
    "DepartmentPatch",
    "MemberWrite",
    "NewCategory",
    "NewCrew",
    "ZonePatch",
    "check_polygon",
    "check_range",
    "clean_name",
    "normalise_code",
]
