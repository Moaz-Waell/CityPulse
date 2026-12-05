"""JWT verification for every service (ADR-008, D6-2). Filled in Phase 1.

Will verify RS256 access tokens locally with a cached JWKS from
``GET /api/identity/.well-known/jwks.json`` and expose the claims ``sub``, ``role``
(CITIZEN | DISPATCHER | WORKER | MANAGER), ``kyc_status`` and ``phone``, plus FastAPI
dependencies for the API Router & Auth Guard (401 missing/invalid token, 403 wrong role).
Signing lives only in the identity service's Token Issuer, never here.
"""
