"""Session Controller (SAD Table 3.6 / 4.3, tag ``Session``): login, refresh, logout, JWKS."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status

from citypulse_common.auth import (
    TOKEN_EXPIRED,
    TOKEN_INVALID,
    TOKEN_REVOKED,
    Principal,
    current_principal,
)
from citypulse_common.problems import ProblemException, problem_responses
from identity.api.deps import Sessions, Signups, client_ip
from identity.api.onboarding import otp_problem, weak_password
from identity.api.schemas.session import (
    Jwk,
    JwksResponse,
    LoginRequest,
    LoginResponse,
    LogoutRequest,
    PasswordResetRequest,
    RefreshRequest,
    TokenPairResponse,
    UserSummary,
)
from identity.domain.otp import OtpError
from identity.domain.passwords import WeakPasswordError
from identity.domain.session import (
    AccountDisabledError,
    InvalidCredentialsError,
    RefreshTokenExpiredError,
    RefreshTokenInvalidError,
    RefreshTokenReusedError,
)

router = APIRouter(tags=["Session"])

INVALID_CREDENTIALS = "INVALID_CREDENTIALS"
ACCOUNT_DISABLED = "ACCOUNT_DISABLED"
JWKS_CACHE_CONTROL = "public, max-age=300"


def _account_disabled() -> ProblemException:
    return ProblemException(
        code=ACCOUNT_DISABLED,
        status=403,
        title="Account disabled",
        detail="This account is disabled. Contact your manager.",
    )


@router.post(
    "/auth/login",
    summary="Sign in with phone number and password",
    response_model=LoginResponse,
    responses=problem_responses(401, 403, 422),
)
async def login(body: LoginRequest, request: Request, sessions: Sessions) -> LoginResponse:
    """Returns an access token (900 s) and a refresh token (30 days, rotating).

    401 `INVALID_CREDENTIALS` for an unknown phone or a wrong password (same response);
    403 `ACCOUNT_DISABLED` when the account is disabled.
    """
    try:
        result = await sessions.login(
            body.phone_number,
            body.password,
            ip_address=request.client.host if request.client else None,
        )
    except InvalidCredentialsError:
        raise ProblemException(
            code=INVALID_CREDENTIALS,
            status=401,
            title="Wrong phone number or password",
            detail="Check the phone number and password and try again.",
        ) from None
    except AccountDisabledError:
        raise _account_disabled() from None
    user = result.user
    return LoginResponse(
        access_token=result.tokens.access_token,
        refresh_token=result.tokens.refresh_token,
        expires_in=result.tokens.expires_in,
        user=UserSummary(
            id=user.id,
            full_name=user.full_name,
            role=user.role.value,
            kyc_status=user.kyc_status.value,
        ),
    )


@router.post(
    "/auth/refresh",
    summary="Rotate the refresh token and get a new access token",
    response_model=TokenPairResponse,
    responses=problem_responses(401, 403, 422),
)
async def refresh(body: RefreshRequest, sessions: Sessions) -> TokenPairResponse:
    """The presented refresh token is revoked and replaced in one transaction.

    Presenting an already revoked token again revokes **all** the user's refresh tokens and
    returns 401 `TOKEN_REVOKED`. Unknown → 401 `TOKEN_INVALID`; expired → 401 `TOKEN_EXPIRED`;
    disabled account → 403 `ACCOUNT_DISABLED`.
    """
    try:
        pair = await sessions.refresh(body.refresh_token)
    except RefreshTokenReusedError:
        raise ProblemException(
            code=TOKEN_REVOKED,
            status=401,
            title="Session revoked",
            detail="This refresh token was already used. Sign in again.",
        ) from None
    except RefreshTokenExpiredError:
        raise ProblemException(
            code=TOKEN_EXPIRED,
            status=401,
            title="Session expired",
            detail="The refresh token has expired. Sign in again.",
        ) from None
    except RefreshTokenInvalidError:
        raise ProblemException(
            code=TOKEN_INVALID,
            status=401,
            title="Invalid refresh token",
            detail="Sign in again.",
        ) from None
    except AccountDisabledError:
        raise _account_disabled() from None
    return TokenPairResponse(access_token=pair.access_token, refresh_token=pair.refresh_token)


@router.post(
    "/auth/logout",
    summary="Revoke a refresh token (idempotent)",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses=problem_responses(401, 422),
)
async def logout(
    body: LogoutRequest,
    principal: Annotated[Principal, Depends(current_principal)],
    sessions: Sessions,
) -> Response:
    """Any signed-in role. Revokes the given refresh token if it belongs to the caller; an
    unknown or already revoked token also returns 204."""
    await sessions.logout(principal.sub, body.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/auth/password-reset",
    summary="Set a new password with a RESET code; signs out every session",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses=problem_responses(410, 422, 429),
)
async def password_reset(
    body: PasswordResetRequest, request: Request, signups: Signups
) -> Response:
    """Public. Uses an OTP from `POST /otp/request` with purpose RESET; also how a staff member
    created by a manager sets the first password. Revokes all the user's refresh tokens.

    422 `OTP_INVALID`; 410 `OTP_EXPIRED`; 429 `OTP_ATTEMPTS_EXCEEDED`; 422 `VALIDATION_FAILED`
    (weak password).
    """
    try:
        await signups.reset_password(
            otp_id=body.otp_id,
            code=body.code,
            new_password=body.new_password,
            ip_address=client_ip(request),
        )
    except WeakPasswordError as exc:
        raise weak_password("new_password", exc) from None
    except OtpError as exc:
        raise otp_problem(exc) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/.well-known/jwks.json",
    summary="Public keys for verifying access tokens (JWKS)",
    response_model=JwksResponse,
)
async def jwks(response: Response, sessions: Sessions) -> JwksResponse:
    """Current public key plus the previous one during a rotation (ADR-008). Other services
    fetch this once at startup and cache it."""
    response.headers["Cache-Control"] = JWKS_CACHE_CONTROL
    return JwksResponse(keys=[Jwk.model_validate(dict(k)) for k in sessions.jwks()])
