"""JWT verification for every service (ADR-008, D6-2, D-M3-18).

Verifies RS256 access tokens locally, with a cached JWKS from
``GET /api/identity/.well-known/jwks.json`` (civic, emergency) or Identity's own public key
(identity), and exposes the claims ``sub``, ``role`` (CITIZEN | DISPATCHER | WORKER | MANAGER),
``kyc_status`` and ``phone`` as a :class:`Principal`, plus the FastAPI dependencies of the API
Router & Auth Guard. Signing lives only in the identity service's Token Issuer, never here.

* ``verify.py``: :func:`verify_access_token`, :class:`Principal`, guard codes.
* ``jwks.py``: :class:`JwksCache`, :class:`StaticKeySource`, RFC 7638 ``kid`` helpers.
* ``deps.py``: :func:`current_principal`, :func:`require_roles`, :func:`require_kyc_verified`,
  :func:`jwks_lifespan`, :func:`set_key_source`.
"""

from citypulse_common.auth.deps import (
    auth_problem,
    bearer_scheme,
    current_principal,
    get_key_source,
    jwks_lifespan,
    require_kyc_verified,
    require_roles,
    set_key_source,
)
from citypulse_common.auth.jwks import (
    DEFAULT_JWKS_URL,
    JwksCache,
    JwksSettings,
    StaticKeySource,
    jwk_thumbprint,
    rsa_public_jwk,
)
from citypulse_common.auth.verify import (
    ALGORITHM,
    AUDIENCE,
    AUTH_REQUIRED,
    AUTH_ROLE_FORBIDDEN,
    ISSUER,
    KYC_REQUIRED,
    KYC_STATUSES,
    LEEWAY_SECONDS,
    ROLES,
    SERVICE_UNAVAILABLE,
    TOKEN_EXPIRED,
    TOKEN_INVALID,
    TOKEN_REVOKED,
    AuthError,
    KeySource,
    Principal,
    verify_access_token,
)

__all__ = [
    "ALGORITHM",
    "AUDIENCE",
    "AUTH_REQUIRED",
    "AUTH_ROLE_FORBIDDEN",
    "DEFAULT_JWKS_URL",
    "ISSUER",
    "KYC_REQUIRED",
    "KYC_STATUSES",
    "LEEWAY_SECONDS",
    "ROLES",
    "SERVICE_UNAVAILABLE",
    "TOKEN_EXPIRED",
    "TOKEN_INVALID",
    "TOKEN_REVOKED",
    "AuthError",
    "JwksCache",
    "JwksSettings",
    "KeySource",
    "Principal",
    "StaticKeySource",
    "auth_problem",
    "bearer_scheme",
    "current_principal",
    "get_key_source",
    "jwk_thumbprint",
    "jwks_lifespan",
    "require_kyc_verified",
    "require_roles",
    "rsa_public_jwk",
    "set_key_source",
    "verify_access_token",
]
