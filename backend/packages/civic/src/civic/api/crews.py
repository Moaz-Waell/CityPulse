"""Admin & Analytics Controller, crews (SAD Table 4.4, tag ``Admin & Analytics``).

P5-01 built ``GET /crews`` read-only (architecture.md §20); P6-01 adds the crew writes and the
members (§21.1), MANAGER only. No crew ``DELETE``: ``PATCH {is_active: false}`` deactivates.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response

from citypulse_common.auth import Principal, require_roles
from citypulse_common.problems import problem_responses
from civic.api.deps import caller_of, get_admin_config, get_crew_reader
from civic.api.schemas.crews import CrewIn, CrewMemberIn, CrewMemberOut, CrewOut, CrewPatchIn
from civic.domain.access import MANAGER
from civic.domain.admin_config import AdminConfigService
from civic.domain.work_orders import CrewReader

router = APIRouter(tags=["Admin & Analytics"])

Manager = Annotated[Principal, Depends(require_roles(MANAGER))]
Config = Annotated[AdminConfigService, Depends(get_admin_config)]


@router.get(
    "/crews",
    summary="All crews ordered by id",
    response_model=list[CrewOut],
    responses=problem_responses(401, 403),
)
async def crews(
    _: Manager, reader: Annotated[CrewReader, Depends(get_crew_reader)]
) -> list[CrewOut]:
    """MANAGER. Every crew (active or not) with its zone and department."""
    return [CrewOut.of(c) for c in await reader.list_crews()]


@router.post(
    "/crews",
    status_code=201,
    summary="Create a crew",
    response_model=CrewOut,
    responses=problem_responses(401, 403, 422),
)
async def create_crew(principal: Manager, body: CrewIn, config: Config) -> CrewOut:
    """MANAGER. `name` 1-80; `zone_id` and `department_id` must exist (inactive allowed), else
    `422 VALIDATION_FAILED` naming the field."""
    return CrewOut.of(await config.create_crew(caller_of(principal), body.to_domain()))


@router.patch(
    "/crews/{crew_id}",
    summary="Change or deactivate a crew",
    response_model=CrewOut,
    responses=problem_responses(401, 403, 404, 422),
)
async def update_crew(
    principal: Manager, crew_id: int, body: CrewPatchIn, config: Config
) -> CrewOut:
    """MANAGER. Any of `name`, `zone_id`, `department_id`, `is_active`. An inactive crew gets no
    new assignment (`422 CREW_INACTIVE`); its `ACTIVE` work orders continue. Unknown id → `404
    NOT_FOUND`."""
    return CrewOut.of(await config.update_crew(caller_of(principal), crew_id, body.to_domain()))


@router.get(
    "/crews/{crew_id}/members",
    summary="Members of a crew (leads first)",
    response_model=list[CrewMemberOut],
    responses=problem_responses(401, 403, 404, 422),
)
async def members(_: Manager, crew_id: int, config: Config) -> list[CrewMemberOut]:
    """MANAGER. Ordered by `is_lead` desc, `joined_at`, `user_id`. Unknown crew → `404
    NOT_FOUND`."""
    return [CrewMemberOut.of(m) for m in await config.list_members(crew_id)]


@router.post(
    "/crews/{crew_id}/members",
    summary="Add a crew member, or update an existing one",
    response_model=CrewMemberOut,
    responses={
        201: {"description": "Member added", "model": CrewMemberOut},
        **problem_responses(401, 403, 404, 422),
    },
)
async def put_member(
    principal: Manager, crew_id: int, body: CrewMemberIn, config: Config, response: Response
) -> CrewMemberOut:
    """MANAGER. New member → `201`; already a member → `200` with `display_name` / `is_lead`
    updated (`is_lead` left out keeps its value). A user may be in several crews.

    Civic does not and cannot check the user's role (CLAUDE.md rule 6: no access to
    `identity_db`): the console offers only WORKER staff from
    `GET /api/identity/staff?role=WORKER` and copies `full_name` into `display_name`."""
    member, inserted = await config.put_member(caller_of(principal), crew_id, body.to_domain())
    response.status_code = 201 if inserted else 200
    return CrewMemberOut.of(member)


@router.delete(
    "/crews/{crew_id}/members/{user_id}",
    status_code=204,
    summary="Remove a crew member",
    response_class=Response,
    responses=problem_responses(401, 403, 404, 422),
)
async def remove_member(principal: Manager, crew_id: int, user_id: UUID, config: Config) -> None:
    """MANAGER. Not a member (or unknown crew) → `404 NOT_FOUND`. The worker loses the crew's
    work orders at the next `GET /work-orders/mine` and gets `403 NOT_ASSIGNED_CREW` on them."""
    await config.remove_member(caller_of(principal), crew_id, user_id)
