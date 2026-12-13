"""Admin & Analytics Controller (SAD Table 3.4 / 4.4, tag ``Admin & Analytics``).

P3-01 built the reads ``GET /categories`` (any role, FR-03) and ``GET /zones`` (MANAGER).
P6-01 adds the config writes of architecture.md §21.1 (ADR-009, QA 5.5): departments,
categories and zones (MANAGER only). No ``DELETE``: ``PATCH {is_active: false}`` deactivates.
Every write adds one ``civic.audit_log`` row in the same transaction. The category cache is never
cleared (D5-2): a change reaches ``GET /categories`` within 60 s.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from citypulse_common.auth import Principal, current_principal, require_roles
from citypulse_common.problems import problem_responses
from civic.api.deps import caller_of, get_admin_config, get_category_service, get_zone_reader
from civic.api.schemas.admin import (
    CategoryIn,
    CategoryOut,
    CategoryPatchIn,
    DepartmentIn,
    DepartmentOut,
    DepartmentPatchIn,
    ZoneIn,
    ZoneOut,
    ZonePatchIn,
)
from civic.domain.access import AUTH_ROLE_FORBIDDEN, MANAGER, ForbiddenError
from civic.domain.admin_config import AdminConfigService
from civic.domain.categories import CategoryService, ZoneReader

router = APIRouter(tags=["Admin & Analytics"])

Categories = Annotated[CategoryService, Depends(get_category_service)]
Zones = Annotated[ZoneReader, Depends(get_zone_reader)]
Config = Annotated[AdminConfigService, Depends(get_admin_config)]
Manager = Annotated[Principal, Depends(require_roles(MANAGER))]


# ---------------------------------------------------------------- categories
@router.get(
    "/categories",
    summary="Report categories (active, cached 60 s; or every category for managers)",
    response_model=list[CategoryOut],
    responses=problem_responses(401, 403, 422, 503),
)
async def categories(
    principal: Annotated[Principal, Depends(current_principal)],
    service: Categories,
    include_inactive: Annotated[
        bool,
        Query(description="MANAGER only: every category, read from PostgreSQL (not the cache)."),
    ] = False,
) -> list[CategoryOut]:
    """Any signed-in role: active categories of active departments ordered by `sort_order`, `id`
    (Redis `civic:categories`, 60 s, D5-2; never cleared explicitly).

    `include_inactive=true`: MANAGER only (else `403 AUTH_ROLE_FORBIDDEN`); every category ordered
    by `sort_order`, `id`, read from PostgreSQL."""
    if include_inactive:
        if principal.role != MANAGER:
            raise ForbiddenError(AUTH_ROLE_FORBIDDEN, "Only managers can list inactive categories.")
        return [CategoryOut.of(c) for c in await service.all_for_manager()]
    return [CategoryOut.of(c) for c in await service.active()]


@router.post(
    "/categories",
    status_code=201,
    summary="Create a report category",
    response_model=CategoryOut,
    responses=problem_responses(401, 403, 409, 422),
)
async def create_category(principal: Manager, body: CategoryIn, config: Config) -> CategoryOut:
    """MANAGER. `code` `^[A-Z][A-Z0-9_]{1,39}$` (never changed later; duplicate → `409
    CODE_ALREADY_EXISTS`); `name` 1-80; `department_id` must exist (inactive allowed); `sla_hours`
    1-720; `sort_order` 0-32 767, default the largest + 1. Visible in `GET /categories` within
    60 s."""
    return CategoryOut.of(await config.create_category(caller_of(principal), body.to_domain()))


@router.patch(
    "/categories/{category_id}",
    summary="Change or deactivate a report category",
    response_model=CategoryOut,
    responses=problem_responses(401, 403, 404, 422),
)
async def update_category(
    principal: Manager, category_id: int, body: CategoryPatchIn, config: Config
) -> CategoryOut:
    """MANAGER. Any of `name`, `department_id`, `sla_hours`, `sort_order`, `is_active` (at least
    one; `code` cannot change). Unknown category → `404 NOT_FOUND`. Existing tickets keep their
    category."""
    category = await config.update_category(caller_of(principal), category_id, body.to_domain())
    return CategoryOut.of(category)


# ---------------------------------------------------------------- departments
@router.get(
    "/departments",
    summary="All departments ordered by id",
    response_model=list[DepartmentOut],
    responses=problem_responses(401, 403),
)
async def departments(_: Manager, config: Config) -> list[DepartmentOut]:
    """MANAGER. Every department (active or not)."""
    return [DepartmentOut.of(d) for d in await config.list_departments()]


@router.post(
    "/departments",
    status_code=201,
    summary="Create a department",
    response_model=DepartmentOut,
    responses=problem_responses(401, 403, 409, 422),
)
async def create_department(
    principal: Manager, body: DepartmentIn, config: Config
) -> DepartmentOut:
    """MANAGER. `code` `^[A-Z][A-Z0-9_]{1,39}$` (never changed later; duplicate → `409
    CODE_ALREADY_EXISTS`); `name` 1-80 (QA 5.5: no code change, no restart)."""
    department = await config.create_department(caller_of(principal), body.code, body.name)
    return DepartmentOut.of(department)


@router.patch(
    "/departments/{department_id}",
    summary="Rename or deactivate a department",
    response_model=DepartmentOut,
    responses=problem_responses(401, 403, 404, 422),
)
async def update_department(
    principal: Manager, department_id: int, body: DepartmentPatchIn, config: Config
) -> DepartmentOut:
    """MANAGER. `name` and/or `is_active`. Deactivating hides the department's categories from
    `GET /categories` (within 60 s) and intake rejects them. Unknown id → `404 NOT_FOUND`."""
    department = await config.update_department(
        caller_of(principal), department_id, body.to_domain()
    )
    return DepartmentOut.of(department)


# ---------------------------------------------------------------- zones
@router.get(
    "/zones",
    summary="City zones with their GeoJSON boundary",
    response_model=list[ZoneOut],
    responses=problem_responses(401, 403),
)
async def zones(_: Manager, reader: Zones) -> list[ZoneOut]:
    """MANAGER. Every zone (active or not) ordered by `id`; `boundary` is a GeoJSON Polygon."""
    return [ZoneOut.of(z) for z in await reader.list_zones()]


@router.post(
    "/zones",
    status_code=201,
    summary="Create a city zone",
    response_model=ZoneOut,
    responses=problem_responses(401, 403, 422),
)
async def create_zone(principal: Manager, body: ZoneIn, config: Config) -> ZoneOut:
    """MANAGER. `name` 1-80; `boundary` a valid GeoJSON Polygon (one closed ring, 4-500
    positions, no self-intersection, area > 0) else `422 INVALID_GEOMETRY` (field `boundary`).
    Overlapping zones are allowed."""
    return ZoneOut.of(await config.create_zone(caller_of(principal), body.name, body.boundary))


@router.patch(
    "/zones/{zone_id}",
    summary="Change or deactivate a city zone",
    response_model=ZoneOut,
    responses=problem_responses(401, 403, 404, 422),
)
async def update_zone(
    principal: Manager, zone_id: int, body: ZonePatchIn, config: Config
) -> ZoneOut:
    """MANAGER. Any of `name`, `boundary`, `is_active`. A new boundary does not re-zone existing
    tickets. Unknown id → `404 NOT_FOUND`."""
    return ZoneOut.of(await config.update_zone(caller_of(principal), zone_id, body.to_domain()))
