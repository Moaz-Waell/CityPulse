"""Local RS256 access-token verification (ADR-008, D6-2, D-M3-18).

Every service verifies the access JWT itself with Identity's public key(s); nothing here signs a
token (signing lives only in the Identity service's Token Issuer). The verifier is pure plumbing:
it checks the signature and the standard claims and turns the token into a :class:`Principal`.
Which role may call which endpoint is decided by the services (``require_roles``).

Rules: algorithm **RS256 only** (an ``HS256`` or ``none`` header is rejected before any key is
used); required claims ``exp``, ``iat``, ``sub``, ``iss``, ``aud``, ``role``, ``kyc_status``,
``phone``; ``iss = citypulse-identity``, ``aud = citypulse``; 30 s leeway on ``exp``/``iat``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Final, Protocol
from uuid import UUID

import jwt

ISSUER: Final = "citypulse-identity"
AUDIENCE: Final = "citypulse"
ALGORITHM: Final = "RS256"
LEEWAY_SECONDS: Final = 30
REQUIRED_CLAIMS: Final = ("exp", "iat", "sub", "iss", "aud", "role", "kyc_status", "phone")

ROLES: Final = frozenset({"CITIZEN", "DISPATCHER", "WORKER", "MANAGER"})
KYC_STATUSES: Final = frozenset({"UNVERIFIED", "PENDING", "VERIFIED", "REJECTED"})

# Guard problem codes (D-M3-18, SAD Table 4.10 "AUTH*, TOKEN*").
AUTH_REQUIRED: Final = "AUTH_REQUIRED"
TOKEN_INVALID: Final = "TOKEN_INVALID"  # noqa: S105 - problem code
TOKEN_EXPIRED: Final = "TOKEN_EXPIRED"  # noqa: S105 - problem code
TOKEN_REVOKED: Final = "TOKEN_REVOKED"  # noqa: S105 - problem code
AUTH_ROLE_FORBIDDEN: Final = "AUTH_ROLE_FORBIDDEN"
KYC_REQUIRED: Final = "KYC_REQUIRED"
SERVICE_UNAVAILABLE: Final = "SERVICE_UNAVAILABLE"  # shared code: no verification key yet


class AuthError(Exception):
    """A token could not be accepted. ``code`` is a D-M3-18 problem code; no token in the text."""

    def __init__(self, code: str, status: int, title: str, detail: str | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.status = status
        self.title = title
        self.detail = detail


def _invalid(detail: str) -> AuthError:
    return AuthError(TOKEN_INVALID, 401, "Invalid access token", detail)


def keys_unavailable() -> AuthError:
    return AuthError(
        SERVICE_UNAVAILABLE,
        503,
        "Sign-in check unavailable",
        "The service has not loaded the token-signing keys yet. Try again shortly.",
    )


@dataclass(frozen=True, slots=True)
class Principal:
    """The signed-in caller, from the access token. ``phone`` is kept out of ``repr`` (PII)."""

    sub: UUID
    role: str
    kyc_status: str
    phone: str = field(repr=False)


class KeySource(Protocol):
    """Where verification keys come from: a cached JWKS (other services) or static keys
    (Identity verifying its own tokens)."""

    async def get_key(self, kid: str) -> Any | None:
        """Public key for ``kid``, or ``None`` if unknown (may refetch, rate-limited)."""
        ...

    def has_keys(self) -> bool:
        """``False`` while no key was ever loaded (Identity unreachable since startup)."""
        ...


async def verify_access_token(token: str, keys: KeySource) -> Principal:
    """Verify an RS256 access JWT and return its :class:`Principal`.

    Raises :class:`AuthError` with ``TOKEN_INVALID`` / ``TOKEN_EXPIRED`` (401) or
    ``SERVICE_UNAVAILABLE`` (503, no key loaded yet).
    """
    try:
        header = jwt.get_unverified_header(token)
    except jwt.InvalidTokenError as exc:
        raise _invalid("The access token is malformed.") from exc
    if header.get("alg") != ALGORITHM:
        raise _invalid("The access token uses an unsupported algorithm.")
    kid = header.get("kid")
    if not isinstance(kid, str) or not kid:
        raise _invalid("The access token has no key id.")

    key = await keys.get_key(kid)
    if key is None:
        if not keys.has_keys():
            raise keys_unavailable()
        raise _invalid("The access token was signed with an unknown key.")

    try:
        claims: dict[str, Any] = jwt.decode(
            token,
            key,
            algorithms=[ALGORITHM],
            audience=AUDIENCE,
            issuer=ISSUER,
            leeway=LEEWAY_SECONDS,
            options={"require": list(REQUIRED_CLAIMS)},
        )
    except jwt.ExpiredSignatureError as exc:
        raise AuthError(
            TOKEN_EXPIRED, 401, "Access token expired", "Refresh the session and retry."
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise _invalid("The access token failed verification.") from exc

    return _principal(claims)


def _principal(claims: dict[str, Any]) -> Principal:
    sub, role, kyc, phone = (claims.get(k) for k in ("sub", "role", "kyc_status", "phone"))
    if not isinstance(sub, str):
        raise _invalid("The access token subject is invalid.")
    try:
        user_id = UUID(sub)
    except ValueError as exc:
        raise _invalid("The access token subject is invalid.") from exc
    if role not in ROLES or kyc not in KYC_STATUSES or not isinstance(phone, str) or not phone:
        raise _invalid("The access token claims are invalid.")
    return Principal(sub=user_id, role=str(role), kyc_status=str(kyc), phone=phone)


__all__ = [
    "ALGORITHM",
    "AUDIENCE",
    "AUTH_REQUIRED",
    "AUTH_ROLE_FORBIDDEN",
    "ISSUER",
    "KYC_REQUIRED",
    "KYC_STATUSES",
    "LEEWAY_SECONDS",
    "REQUIRED_CLAIMS",
    "ROLES",
    "SERVICE_UNAVAILABLE",
    "TOKEN_EXPIRED",
    "TOKEN_INVALID",
    "TOKEN_REVOKED",
    "AuthError",
    "KeySource",
    "Principal",
    "keys_unavailable",
    "verify_access_token",
]
