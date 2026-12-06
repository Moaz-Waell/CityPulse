"""FastAPI side of the API Router & Auth Guard (ADR-008, QA 5.3, D-M3-18).

Wiring, once per app:

* civic / emergency: ``FastAPI(..., lifespan=jwks_lifespan())`` starts the cached JWKS client;
* identity: ``set_key_source(app, StaticKeySource([...]))`` with its own public key(s).

Then in a controller::

    @router.get("/tickets", dependencies=[Depends(require_roles("MANAGER"))])
    async def list_tickets(...): ...

    @router.get("/me")
    async def me(principal: Annotated[Principal, Depends(current_principal)]): ...

Errors are problem+json: 401 ``AUTH_REQUIRED`` (with ``WWW-Authenticate: Bearer``), 401
``TOKEN_INVALID`` / ``TOKEN_EXPIRED``, 403 ``AUTH_ROLE_FORBIDDEN`` / ``KYC_REQUIRED``, 503
``SERVICE_UNAVAILABLE`` while no key is loaded. The token and the ``phone`` claim are never logged.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable, Coroutine
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from citypulse_common.auth.jwks import JwksCache, JwksSettings
from citypulse_common.auth.verify import (
    AUTH_REQUIRED,
    AUTH_ROLE_FORBIDDEN,
    KYC_REQUIRED,
    ROLES,
    AuthError,
    KeySource,
    Principal,
    keys_unavailable,
    verify_access_token,
)
from citypulse_common.problems import ProblemException

STATE_ATTR = "citypulse_auth_keys"
_WWW_AUTH = {"WWW-Authenticate": "Bearer"}
_WWW_AUTH_INVALID = {"WWW-Authenticate": 'Bearer error="invalid_token"'}

bearer_scheme = HTTPBearer(
    auto_error=False,
    scheme_name="BearerJWT",
    bearerFormat="JWT",
    description="Access token from POST /api/identity/auth/login (RS256, 15 min).",
)


def set_key_source(app: FastAPI, keys: KeySource) -> None:
    """Attach the verification keys to ``app`` (read by :func:`current_principal`)."""
    setattr(app.state, STATE_ATTR, keys)


def get_key_source(app: FastAPI) -> KeySource | None:
    """The app's key source, e.g. for WebSocket first-frame auth (P4-02)."""
    keys: KeySource | None = getattr(app.state, STATE_ATTR, None)
    return keys


def auth_problem(error: AuthError) -> ProblemException:
    """Map an :class:`AuthError` to the problem+json exception the handlers render."""
    headers = _WWW_AUTH_INVALID if error.status == 401 else None
    return ProblemException(
        code=error.code,
        status=error.status,
        title=error.title,
        detail=error.detail,
        retryable=error.status == 503,
        headers=headers,
    )


async def current_principal(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> Principal:
    """The verified caller; 401 without a valid ``Authorization: Bearer`` access token."""
    if credentials is None or not credentials.credentials:
        raise ProblemException(
            code=AUTH_REQUIRED,
            status=401,
            title="Sign-in required",
            detail="Send an access token in the Authorization header.",
            headers=_WWW_AUTH,
        )
    keys = get_key_source(request.app)
    try:
        if keys is None:
            raise keys_unavailable()
        return await verify_access_token(credentials.credentials, keys)
    except AuthError as exc:
        raise auth_problem(exc) from None


PrincipalDependency = Callable[..., Coroutine[Any, Any, Principal]]


def require_roles(*roles: str) -> PrincipalDependency:
    """Dependency: the caller must have one of ``roles`` (else 403 ``AUTH_ROLE_FORBIDDEN``)."""
    unknown = set(roles) - ROLES
    if not roles or unknown:
        raise ValueError(f"require_roles needs roles from {sorted(ROLES)}, got {sorted(unknown)}")
    allowed = frozenset(roles)

    async def dependency(principal: Annotated[Principal, Depends(current_principal)]) -> Principal:
        if principal.role not in allowed:
            raise ProblemException(
                code=AUTH_ROLE_FORBIDDEN,
                status=403,
                title="Not allowed for your role",
                detail="Your account role cannot use this endpoint.",
            )
        return principal

    return dependency


async def require_kyc_verified(
    principal: Annotated[Principal, Depends(current_principal)],
) -> Principal:
    """Dependency: ``kyc_status`` must be VERIFIED (else 403 ``KYC_REQUIRED``)."""
    if principal.kyc_status != "VERIFIED":
        raise ProblemException(
            code=KYC_REQUIRED,
            status=403,
            title="Identity verification required",
            detail="Verify your National ID in the app before using this feature.",
        )
    return principal


def jwks_lifespan(
    url: str | None = None, *, cache: JwksCache | None = None
) -> Callable[[FastAPI], AbstractAsyncContextManager[None]]:
    """App lifespan that starts the cached JWKS client (``JWKS_URL``) and stops it on shutdown."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        jwks = cache or JwksCache(url or JwksSettings().jwks_url)
        set_key_source(app, jwks)
        jwks.start()
        try:
            yield
        finally:
            await jwks.stop()

    return lifespan


__all__ = [
    "STATE_ATTR",
    "PrincipalDependency",
    "auth_problem",
    "bearer_scheme",
    "current_principal",
    "get_key_source",
    "jwks_lifespan",
    "require_kyc_verified",
    "require_roles",
    "set_key_source",
]
