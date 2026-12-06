"""Composition root of the Identity service: builds the FastAPI app and wires adapters into ports.

Run with ``uvicorn identity.main:app``. OpenAPI 3.1 at ``/api/identity/openapi.json``.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from citypulse_common.auth import KeySource, StaticKeySource, set_key_source
from citypulse_common.logging import configure_logging
from citypulse_common.problems import install_problem_handlers
from citypulse_common.tracing import TraceMiddleware
from identity import __version__
from identity.adapters.audit_log import SqlAuditLog
from identity.adapters.password_hasher import Argon2PasswordHasher
from identity.adapters.token_signer import RsaTokenSigner
from identity.adapters.user_repository import SqlRefreshTokenRepository, SqlUserRepository
from identity.api import health, profile, session
from identity.api.deps import SESSION_SERVICE_ATTR
from identity.config import Settings, get_settings
from identity.domain.session import SessionService

API_PREFIX = "/api/identity"

logger = logging.getLogger("identity")


class UtcClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


@dataclass
class IdentityServices:
    """Everything the routes need, built at startup (or injected by tests)."""

    sessions: SessionService
    keys: KeySource
    close: Callable[[], Awaitable[None]] | None = None


async def build_services(settings: Settings) -> IdentityServices:
    """Wire the PostgreSQL / RS256 / Argon2id adapters into the session use cases."""
    signer = RsaTokenSigner.from_settings(settings)
    engine = create_async_engine(settings.database_url(), pool_pre_ping=True, pool_size=5)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    service = SessionService(
        users=SqlUserRepository(sessions),
        refresh_tokens=SqlRefreshTokenRepository(sessions),
        issuer=signer,
        hasher=Argon2PasswordHasher(
            time_cost=settings.argon2_time_cost,
            memory_cost_kib=settings.argon2_memory_cost_kib,
            parallelism=settings.argon2_parallelism,
        ),
        audit=SqlAuditLog(sessions),
        clock=UtcClock(),
    )
    keys = StaticKeySource(signer.public_keys)  # verify own tokens: no HTTP call to itself
    logger.info("signing key loaded", extra={"kids": keys.kids})
    return IdentityServices(sessions=service, keys=keys, close=engine.dispose)


# One tag per L3 controller (SAD Table 3.6, CLAUDE.md §4.1).
OPENAPI_TAGS: list[dict[str, Any]] = [
    {
        "name": "Onboarding",
        "description": (
            "Onboarding Controller (SAD Table 3.6): sign-up, OTP request + verify, kyc-private "
            "upload URLs, KYC submission and status (FR-01, FR-02)."
        ),
    },
    {
        "name": "Address",
        "description": ("Address Controller (SAD Table 3.6): home pin + manual details (FR-01)."),
    },
    {
        "name": "Session",
        "description": (
            "Session Controller (SAD Table 3.6): login, refresh, logout, JWKS public keys "
            "(ADR-008)."
        ),
    },
    {
        "name": "Profile",
        "description": (
            "Profile Controller (SAD Table 3.6): profile, FCM device tokens, staff accounts and "
            "roles."
        ),
    },
]


def create_app(
    settings: Settings | None = None, *, services: IdentityServices | None = None
) -> FastAPI:
    """Build the Identity API application.

    No side effects: keys, the database engine and the use cases are created in the lifespan
    (so the OpenAPI export and tests need no secrets). Tests pass ``services`` with fakes.
    """
    settings = settings or get_settings()
    configure_logging(settings.service_name, settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        wired = services or await build_services(settings)
        setattr(app.state, SESSION_SERVICE_ATTR, wired.sessions)
        set_key_source(app, wired.keys)
        try:
            yield
        finally:
            if wired.close is not None:
                await wired.close()

    app = FastAPI(
        title="CityPulse Identity API",
        version=__version__,
        openapi_url=f"{API_PREFIX}/openapi.json",
        docs_url=f"{API_PREFIX}/docs",
        redoc_url=None,
        openapi_tags=OPENAPI_TAGS,
        lifespan=lifespan,
    )
    install_problem_handlers(app)
    app.add_middleware(TraceMiddleware)
    app.include_router(health.router)
    app.include_router(session.router, prefix=API_PREFIX)
    app.include_router(profile.router, prefix=API_PREFIX)
    return app


app = create_app()
