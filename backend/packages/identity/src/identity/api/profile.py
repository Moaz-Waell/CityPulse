"""Profile Controller (SAD Table 3.6 / 4.3, tag ``Profile``): profile, FCM device tokens and
staff accounts (MANAGER)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, Request, Response, status

from citypulse_common.auth import Principal, current_principal, require_roles
from citypulse_common.problems import NOT_FOUND, ProblemException, problem_responses
from identity.api.deps import Devices, Sessions, Staff, client_ip, validation_problem
from identity.api.onboarding import phone_or_422, phone_taken
from identity.api.schemas.address import AddressView
from identity.api.schemas.profile import DeviceRequest, MeResponse
from identity.api.schemas.staff import (
    StaffCreateRequest,
    StaffListResponse,
    StaffMemberView,
    StaffRoleName,
    StaffUpdateRequest,
    StaffUserResponse,
)
from identity.domain.session import UserNotFoundError
from identity.domain.staff import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    InvalidCursorError,
    SelfChangeError,
    StaffMember,
    StaffNotFoundError,
)
from identity.domain.users import InvalidFullNameError, PhoneAlreadyRegisteredError, Role

router = APIRouter(tags=["Profile"])

AnyRole = Annotated[Principal, Depends(current_principal)]
Manager = Annotated[Principal, Depends(require_roles("MANAGER"))]


def _not_found(detail: str) -> ProblemException:
    return ProblemException(code=NOT_FOUND, status=404, title="Not Found", detail=detail)


@router.get(
    "/me",
    summary="Current user's profile",
    response_model=MeResponse,
    responses=problem_responses(401, 404),
)
async def me(principal: AnyRole, sessions: Sessions) -> MeResponse:
    """Any signed-in role. Role and KYC status come from the database, not the token."""
    try:
        user = await sessions.me(principal.sub)
    except UserNotFoundError:
        raise _not_found("The account no longer exists.") from None
    return MeResponse(
        id=user.id,
        full_name=user.full_name,
        role=user.role.value,
        kyc_status=user.kyc_status.value,
        address=AddressView.model_validate(dict(user.address)) if user.address else None,
    )


# ------------------------------------------------------------------ devices (FR-11 push)
@router.put(
    "/me/devices",
    summary="Register this device's FCM token (upsert)",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses=problem_responses(401, 422),
)
async def put_device(body: DeviceRequest, principal: AnyRole, devices: Devices) -> Response:
    """Any role. A token already registered to another account moves to the caller."""
    await devices.register(principal.sub, body.fcm_token, body.platform)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/me/devices/{fcm_token}",
    summary="Remove one of the caller's device tokens (idempotent)",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses=problem_responses(401, 422),
)
async def delete_device(
    fcm_token: Annotated[str, Path(min_length=1, max_length=4096)],
    principal: AnyRole,
    devices: Devices,
) -> Response:
    """Any role. Only the caller's own token is removed; unknown tokens also return 204."""
    await devices.unregister(principal.sub, fcm_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------ staff (MANAGER)
def _view(member: StaffMember) -> StaffMemberView:
    return StaffMemberView(
        id=member.id,
        full_name=member.full_name,
        phone_number=member.phone_number,
        role=member.role.value,  # staff roles only
        is_active=member.is_active,
        created_at=member.created_at,
    )


@router.get(
    "/staff",
    summary="List staff accounts",
    response_model=StaffListResponse,
    responses=problem_responses(401, 403, 422),
)
async def list_staff(
    _: Manager,
    staff: Staff,
    role: Annotated[StaffRoleName | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
    cursor: Annotated[str | None, Query(max_length=512)] = None,
) -> StaffListResponse:
    """MANAGER. Workers, dispatchers and managers (never citizens), oldest first."""
    try:
        page = await staff.list_page(role=Role(role) if role else None, limit=limit, cursor=cursor)
    except InvalidCursorError:
        raise validation_problem("cursor", "Unknown cursor.") from None
    return StaffListResponse(items=[_view(m) for m in page.items], next_cursor=page.next_cursor)


@router.post(
    "/staff",
    summary="Create a staff account (sets its password through OTP RESET)",
    status_code=status.HTTP_201_CREATED,
    response_model=StaffUserResponse,
    responses=problem_responses(401, 403, 409, 422),
)
async def create_staff(
    body: StaffCreateRequest, request: Request, principal: Manager, staff: Staff
) -> StaffUserResponse:
    """MANAGER. The account has no usable password and `kyc_status` VERIFIED; the staff member
    signs in after `POST /otp/request` (RESET) + `POST /auth/password-reset`.
    409 `PHONE_ALREADY_REGISTERED`."""
    phone = phone_or_422(body.phone_number)
    try:
        member = await staff.create(
            actor_id=principal.sub,
            full_name=body.full_name,
            phone_number=phone,
            role=Role(body.role),
            ip_address=client_ip(request),
        )
    except InvalidFullNameError as exc:
        raise validation_problem("full_name", str(exc)) from None
    except PhoneAlreadyRegisteredError:
        raise phone_taken() from None
    return StaffUserResponse(user=_view(member))


@router.patch(
    "/staff/{user_id}",
    summary="Change a staff member's role or active flag",
    response_model=StaffUserResponse,
    responses=problem_responses(401, 403, 404, 422),
)
async def update_staff(
    user_id: UUID,
    body: StaffUpdateRequest,
    request: Request,
    principal: Manager,
    staff: Staff,
) -> StaffUserResponse:
    """MANAGER. A role change or a deactivation signs the user out everywhere. 404 for a citizen
    or an unknown id; 422 `VALIDATION_FAILED` when a manager changes their own role or
    deactivates themselves."""
    try:
        member = await staff.update(
            actor_id=principal.sub,
            user_id=user_id,
            role=Role(body.role) if body.role else None,
            is_active=body.is_active,
            ip_address=client_ip(request),
        )
    except StaffNotFoundError:
        raise _not_found("No staff member with this id.") from None
    except SelfChangeError as exc:
        raise validation_problem(exc.field, exc.message, "self_change") from None
    return StaffUserResponse(user=_view(member))
