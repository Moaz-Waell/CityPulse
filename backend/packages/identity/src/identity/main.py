"""Composition root of the Identity service: builds the FastAPI app and wires adapters into ports.

Run with ``uvicorn identity.main:app``. OpenAPI 3.1 at ``/api/identity/openapi.json``.
"""

from __future__ import annotations

import logging
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx
from fastapi import FastAPI
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from citypulse_common.auth import KeySource, StaticKeySource, set_key_source
from citypulse_common.logging import configure_logging
from citypulse_common.problems import install_problem_handlers
from citypulse_common.settings import GeocoderProvider
from citypulse_common.tracing import TraceMiddleware
from identity import __version__
from identity.adapters.audit_log import SqlAuditLog
from identity.adapters.device_repository import DeviceTokenRepository
from identity.adapters.geocode_cache import CachedGeocoder
from identity.adapters.geocoder_fake import FakeGeocoder
from identity.adapters.geocoder_nominatim import CircuitBreaker, NominatimGeocoder
from identity.adapters.job_publisher import RedisJobPublisher
from identity.adapters.kyc_repository import SqlKycRepository
from identity.adapters.kyc_signer import PresignUploadSigner
from identity.adapters.otp_repository import SqlOtpRepository
from identity.adapters.password_hasher import Argon2PasswordHasher
from identity.adapters.token_signer import RsaTokenSigner
from identity.adapters.user_repository import SqlRefreshTokenRepository, SqlUserRepository
from identity.api import address, health, kyc, onboarding, profile, session
from identity.api.deps import (
    ADDRESS_SERVICE_ATTR,
    DEVICE_SERVICE_ATTR,
    OTP_SERVICE_ATTR,
    SESSION_SERVICE_ATTR,
    SIGNUP_SERVICE_ATTR,
    STAFF_SERVICE_ATTR,
)
from identity.config import Settings, get_settings
from identity.domain.address import AddressService, ReverseGeocoder
from identity.domain.devices import DeviceService
from identity.domain.jobs import Jobs
from identity.domain.kyc import KycService
from identity.domain.otp import OtpService
from identity.domain.session import SessionService
from identity.domain.signup import SignupService
from identity.domain.staff import StaffService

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
    # P2-01 (all optional so older test wiring and P2-02 additions keep working)
    otp: OtpService | None = None
    signup: SignupService | None = None
    address: AddressService | None = None
    devices: DeviceService | None = None
    staff: StaffService | None = None
    #: Job Publisher (notify.outbound, kyc.verify): reused by P2-02's KYC submit.
    jobs: Jobs | None = None
    #: P2-02 e-KYC; ``None`` → the /kyc routes answer 503.
    kyc: KycService | None = None


def build_geocoder(
    settings: Settings, redis: Redis, http: httpx.AsyncClient
) -> tuple[ReverseGeocoder, str]:
    """``GEOCODER_PROVIDER`` (CLAUDE.md §9): ``fake`` (no network) or ``nominatim`` (ADR-012)."""
    if settings.geocoder_provider is GeocoderProvider.NOMINATIM:
        nominatim = NominatimGeocoder(
            client=http,
            throttle=redis,
            base_url=settings.nominatim_base_url,
            contact_email=settings.nominatim_contact_email,
            version=__version__,
            timeout_s=settings.geocoder_timeout_s,
            retries=settings.geocoder_retries,
            breaker=CircuitBreaker(
                threshold=settings.geocoder_breaker_threshold,
                open_seconds=settings.geocoder_breaker_open_s,
            ),
        )
        return CachedGeocoder(nominatim, redis, nominatim.name), nominatim.name
    return FakeGeocoder(), FakeGeocoder.name


async def build_services(settings: Settings) -> IdentityServices:
    """Wire the PostgreSQL / Redis / RS256 / Argon2id / geocoder adapters into the use cases."""
    signer = RsaTokenSigner.from_settings(settings)
    # hide_parameters: bound values (addresses, FCM tokens, phones) never reach a StatementError
    # message or a logged traceback (CLAUDE.md §1 rule 5).
    engine = create_async_engine(
        settings.database_url(), pool_pre_ping=True, pool_size=5, hide_parameters=True
    )
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    redis = Redis.from_url(settings.redis_url())
    http = httpx.AsyncClient()
    clock = UtcClock()
    users = SqlUserRepository(sessions)
    refresh_tokens = SqlRefreshTokenRepository(sessions)
    hasher = Argon2PasswordHasher(
        time_cost=settings.argon2_time_cost,
        memory_cost_kib=settings.argon2_memory_cost_kib,
        parallelism=settings.argon2_parallelism,
    )
    audit = SqlAuditLog(sessions)
    jobs = RedisJobPublisher(redis)
    service = SessionService(
        users=users,
        refresh_tokens=refresh_tokens,
        issuer=signer,
        hasher=hasher,
        audit=audit,
        clock=clock,
    )
    otp = OtpService(
        otps=SqlOtpRepository(sessions), users=users, hasher=hasher, jobs=jobs, clock=clock
    )
    geocoder, provider = build_geocoder(settings, redis, http)
    keys = StaticKeySource(signer.public_keys)  # verify own tokens: no HTTP call to itself
    logger.info("signing key loaded", extra={"kids": keys.kids, "geocoder": provider})

    async def close() -> None:
        await http.aclose()
        await redis.aclose()
        await engine.dispose()

    return IdentityServices(
        sessions=service,
        keys=keys,
        close=close,
        otp=otp,
        signup=SignupService(
            otp=otp,
            accounts=users,
            refresh_tokens=refresh_tokens,
            sessions=service,
            hasher=hasher,
            audit=audit,
            clock=clock,
        ),
        address=AddressService(geocoder=geocoder, repository=users),
        devices=DeviceService(DeviceTokenRepository(sessions)),
        staff=StaffService(staff=users, refresh_tokens=refresh_tokens, audit=audit, clock=clock),
        jobs=jobs,
        kyc=KycService(
            repository=SqlKycRepository(sessions),
            signer=PresignUploadSigner(settings),
            jobs=jobs,
            clock=clock,
        ),
    )


# The FCM token is a path segment of DELETE /me/devices/{fcm_token}: mask it in access lines.
_DEVICE_TOKEN_PATH = re.compile(r"(/me/devices/)[^\s?\"]+")


class DeviceTokenPathFilter(logging.Filter):
    """Masks the FCM token of ``/me/devices/{fcm_token}`` in uvicorn access lines and in the
    ``path`` field the 500 handler logs (CLAUDE.md §1 rule 5)."""

    def filter(self, record: logging.LogRecord) -> bool:
        path = getattr(record, "path", None)
        if isinstance(path, str):
            record.path = _DEVICE_TOKEN_PATH.sub(r"\1[REDACTED]", path)
        if isinstance(record.args, tuple):
            record.args = tuple(
                _DEVICE_TOKEN_PATH.sub(r"\1[REDACTED]", a) if isinstance(a, str) else a
                for a in record.args
            )
        if isinstance(record.msg, str):
            record.msg = _DEVICE_TOKEN_PATH.sub(r"\1[REDACTED]", record.msg)
        return True


#: Loggers that write request paths: uvicorn access lines and the problem+json 500 handler.
PATH_LOGGERS = ("uvicorn.access", "citypulse.problems")


def install_access_log_filter() -> None:
    for name in PATH_LOGGERS:
        target = logging.getLogger(name)
        if not any(isinstance(f, DeviceTokenPathFilter) for f in target.filters):
            target.addFilter(DeviceTokenPathFilter())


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
    install_access_log_filter()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        wired = services or await build_services(settings)
        setattr(app.state, SESSION_SERVICE_ATTR, wired.sessions)
        setattr(app.state, OTP_SERVICE_ATTR, wired.otp)
        setattr(app.state, SIGNUP_SERVICE_ATTR, wired.signup)
        setattr(app.state, ADDRESS_SERVICE_ATTR, wired.address)
        setattr(app.state, DEVICE_SERVICE_ATTR, wired.devices)
        setattr(app.state, STAFF_SERVICE_ATTR, wired.staff)
        setattr(app.state, kyc.KYC_SERVICE_ATTR, wired.kyc)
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
    app.include_router(onboarding.router, prefix=API_PREFIX)
    app.include_router(address.router, prefix=API_PREFIX)
    app.include_router(session.router, prefix=API_PREFIX)
    app.include_router(profile.router, prefix=API_PREFIX)
    app.include_router(kyc.router, prefix=API_PREFIX)
    return app


app = create_app()
