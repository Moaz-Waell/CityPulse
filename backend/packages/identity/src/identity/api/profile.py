"""Profile Controller (SAD Table 3.6 / 4.3, tag ``Profile``): the signed-in user's profile."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from citypulse_common.auth import Principal, current_principal
from citypulse_common.problems import NOT_FOUND, ProblemException, problem_responses
from identity.api.deps import Sessions
from identity.api.schemas.profile import MeResponse
from identity.domain.session import UserNotFoundError

router = APIRouter(tags=["Profile"])


@router.get(
    "/me",
    summary="Current user's profile",
    response_model=MeResponse,
    responses=problem_responses(401, 404),
)
async def me(
    principal: Annotated[Principal, Depends(current_principal)], sessions: Sessions
) -> MeResponse:
    """Any signed-in role. Role and KYC status come from the database, not the token."""
    try:
        user = await sessions.me(principal.sub)
    except UserNotFoundError:
        raise ProblemException(
            code=NOT_FOUND, status=404, title="Not Found", detail="The account no longer exists."
        ) from None
    return MeResponse(
        id=user.id,
        full_name=user.full_name,
        role=user.role.value,
        kyc_status=user.kyc_status.value,
        address=dict(user.address) if user.address else None,
    )
