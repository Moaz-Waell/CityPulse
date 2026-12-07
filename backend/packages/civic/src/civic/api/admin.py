"""Admin & Analytics Controller (SAD Table 3.4 / 4.4, tag ``Admin & Analytics``).

P3-01 builds the reads only: ``GET /categories`` (any role, FR-03) and ``GET /zones`` (MANAGER,
the console zone filter). P6-01 adds the writes and the analytics.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from citypulse_common.auth import Principal, current_principal, require_roles
from citypulse_common.problems import problem_responses
from civic.api.deps import get_category_service, get_zone_reader
from civic.api.schemas.admin import CategoryOut, ZoneOut
from civic.domain.access import MANAGER
from civic.domain.categories import CategoryService, ZoneReader

router = APIRouter(tags=["Admin & Analytics"])

Categories = Annotated[CategoryService, Depends(get_category_service)]
Zones = Annotated[ZoneReader, Depends(get_zone_reader)]


@router.get(
    "/categories",
    summary="Active report categories (cached 60 s)",
    response_model=list[CategoryOut],
    responses=problem_responses(401),
)
async def categories(
    _: Annotated[Principal, Depends(current_principal)], service: Categories
) -> list[CategoryOut]:
    """Any signed-in role. Active categories ordered by `sort_order` (Redis `civic:categories`,
    60 s, D5-2; read from PostgreSQL when Redis is down)."""
    return [CategoryOut.of(c) for c in await service.active()]


@router.get(
    "/zones",
    summary="City zones with their GeoJSON boundary",
    response_model=list[ZoneOut],
    responses=problem_responses(401, 403),
)
async def zones(
    _: Annotated[Principal, Depends(require_roles(MANAGER))], reader: Zones
) -> list[ZoneOut]:
    """MANAGER. Every zone (active or not) ordered by `id`; `boundary` is a GeoJSON Polygon."""
    return [ZoneOut.of(z) for z in await reader.list_zones()]
