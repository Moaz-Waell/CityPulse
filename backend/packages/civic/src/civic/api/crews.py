"""Admin & Analytics Controller, crews (SAD Table 4.4, tag ``Admin & Analytics``).

P5-01 builds ``GET /crews`` read-only (architecture.md §20); P6-01 adds the writes and members.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from citypulse_common.auth import Principal, require_roles
from citypulse_common.problems import problem_responses
from civic.api.deps import get_crew_reader
from civic.api.schemas.crews import CrewOut
from civic.domain.access import MANAGER
from civic.domain.work_orders import CrewReader

router = APIRouter(tags=["Admin & Analytics"])


@router.get(
    "/crews",
    summary="All crews ordered by id",
    response_model=list[CrewOut],
    responses=problem_responses(401, 403),
)
async def crews(
    _: Annotated[Principal, Depends(require_roles(MANAGER))],
    reader: Annotated[CrewReader, Depends(get_crew_reader)],
) -> list[CrewOut]:
    """MANAGER. Every crew (active or not) with its zone and department."""
    return [CrewOut.of(c) for c in await reader.list_crews()]
