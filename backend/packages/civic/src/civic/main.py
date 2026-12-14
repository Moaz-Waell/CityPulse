"""Composition root of the Civic service: builds the FastAPI app and wires adapters into ports.

Run with ``uvicorn civic.main:app``. OpenAPI 3.1 at ``/api/civic/openapi.json``.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI
from redis.asyncio import Redis
from redis.asyncio.retry import Retry
from redis.backoff import ExponentialBackoff, NoBackoff
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from citypulse_common.auth import KeySource, jwks_lifespan, set_key_source
from citypulse_common.logging import configure_logging
from citypulse_common.problems import install_problem_handlers
from citypulse_common.tracing import TraceMiddleware
from civic import __version__
from civic.adapters.admin_repository import SqlAdminConfig  # P6-01
from civic.adapters.analytics_queries import SqlAnalyticsReader  # P6-01
from civic.adapters.category_cache import CachedCategoryCatalog, SqlCategoryCatalog
from civic.adapters.feedback_repository import SqlDisputeQueries, SqlFeedbackTx
from civic.adapters.geo_queries import SqlNearbyFinder
from civic.adapters.intake_publisher import ApiReceiptReader, RedisIntakeQueue
from civic.adapters.media_signer import PresignMediaSigner
from civic.adapters.notify_publisher import RedisCivicNotifier
from civic.adapters.receipt_store import RedisReceiptStore
from civic.adapters.redis_connection import ExecutorResolvedConnection
from civic.adapters.redis_health import RedisHealth
from civic.adapters.ticket_queries import SqlTicketQueries
from civic.adapters.work_order_repository import SqlAssignmentTx, SqlWorkOrderQueries
from civic.adapters.workflow_repository import SqlUnitOfWork
from civic.api import admin, analytics, crews, feedback, health, intake, media, workflow
from civic.api.deps import (
    ADMIN_CONFIG_ATTR,
    ANALYTICS_ATTR,
    ASSIGNMENT_SERVICE_ATTR,
    CATEGORY_SERVICE_ATTR,
    CREW_READER_ATTR,
    FEEDBACK_SERVICE_ATTR,
    INTAKE_SERVICE_ATTR,
    MEDIA_SERVICE_ATTR,
    RECEIPT_SERVICE_ATTR,
    TICKET_READS_ATTR,
    WORK_ORDER_SERVICE_ATTR,
    ZONE_READER_ATTR,
    civic_error_handler,
)
from civic.config import Settings, get_settings
from civic.domain.access import CivicError
from civic.domain.admin_config import AdminConfigService
from civic.domain.analytics import AnalyticsService
from civic.domain.assignment_service import AssignmentService
from civic.domain.categories import CategoryService, ZoneReader
from civic.domain.feedback_service import FeedbackService
from civic.domain.intake_service import IntakeService, ReceiptQueryService
from civic.domain.media_rules import MediaUploadService
from civic.domain.ticket_reads import TicketReadService
from civic.domain.work_orders import CrewReader, WorkOrderService

API_PREFIX = "/api/civic"

# One tag per L3 controller (SAD Table 3.4, CLAUDE.md §4.1).
OPENAPI_TAGS: list[dict[str, Any]] = [
    {
        "name": "Intake",
        "description": (
            "Intake Controller (SAD Table 3.4): nearby check, queued report/upvote (202 + "
            "receipt), receipts (FR-03, FR-05)."
        ),
    },
    {
        "name": "Workflow",
        "description": (
            "Workflow Controller (SAD Table 3.4): triage, crew assignment, crew status, "
            "completion-photo check (FR-09, FR-10)."
        ),
    },
    {
        "name": "Feedback",
        "description": (
            "Feedback Controller (SAD Table 3.4): confirm + rate, dispute with photo, manager "
            "decision (FR-11, FR-12)."
        ),
    },
    {
        "name": "Admin & Analytics",
        "description": (
            "Admin & Analytics Controller (SAD Table 3.4): departments, categories, zones, crews; "
            "heatmap and response-time analytics (FR-14)."
        ),
    },
    {
        "name": "Media",
        "description": (
            "Media Controller (SAD Table 3.4): presigned upload/download URLs, signed locally "
            "(FR-04, ADR-005)."
        ),
    },
]


@dataclass
class CivicServices:
    """The use cases the controllers reach through ``app.state`` (P3-01)."""

    categories: CategoryService
    zones: ZoneReader
    intake: IntakeService
    receipts: ReceiptQueryService
    reads: TicketReadService
    media: MediaUploadService
    assignments: AssignmentService | None = None  # P5-01
    work_orders: WorkOrderService | None = None  # P5-01
    crews: CrewReader | None = None  # P5-01
    feedback: FeedbackService | None = None  # P5-02
    admin_config: AdminConfigService | None = None  # P6-01
    analytics: AnalyticsService | None = None  # P6-01
    #: Verification keys; ``None`` → the cached JWKS from Identity (ADR-008).
    keys: KeySource | None = None
    close: Callable[[], Awaitable[None]] | None = None


def create_redis(settings: Settings) -> Redis:
    """Fail fast: short timeouts and one retry (redis-py 8 retries 10 times by default), so a
    stopped Redis gives ``503 INTAKE_UNAVAILABLE`` in about 2 s (2 tries x 1 s), not a hanging
    request. DNS is resolved in the executor so a timed-out connect leaves no unread future
    (P3-06)."""
    return Redis.from_url(
        settings.redis_url(),
        connection_class=ExecutorResolvedConnection,
        decode_responses=True,
        socket_timeout=settings.redis_socket_timeout_s,
        socket_connect_timeout=settings.redis_connect_timeout_s,
        retry=Retry(ExponentialBackoff(cap=0.2, base=0.05), settings.redis_retries),
    )


async def ping_redis(settings: Settings) -> None:
    """The probe of :class:`RedisHealth`: one ``PING`` on a connection of its own, no retry."""
    client = Redis.from_url(
        settings.redis_url(),
        connection_class=ExecutorResolvedConnection,
        socket_timeout=settings.redis_probe_timeout_s,
        socket_connect_timeout=settings.redis_probe_timeout_s,
        retry=Retry(NoBackoff(), 0),
    )
    try:
        await client.ping()
    finally:
        await client.aclose()


async def build_services(
    settings: Settings, *, engine: AsyncEngine | None = None, redis: Redis | None = None
) -> CivicServices:
    """Wire the adapters into the use cases. Clients passed in are not closed by ``close``."""
    owned_engine = engine is None
    owned_redis = redis is None
    # hide_parameters: bound values (coordinates, user ids) never reach an error or a log line.
    db = engine or create_async_engine(
        settings.database_url(),
        pool_pre_ping=True,
        pool_size=settings.db_pool_size,
        hide_parameters=True,
    )
    cache = redis or create_redis(settings)
    # One "Redis down" memo shared by the intake script and the category cache (P3-06).
    redis_health = RedisHealth(
        settings.redis_down_memo_s,
        probe=lambda: ping_redis(settings),  # P7-07: no request tests a stopped Redis
        probe_every_s=settings.redis_probe_every_s,
    )
    queue = RedisIntakeQueue(cache, health=redis_health)
    await queue.load()
    admin_config = SqlAdminConfig(db)  # P6-01
    categories = CategoryService(
        CachedCategoryCatalog(
            cache,
            SqlCategoryCatalog(db, timeout_s=settings.category_db_timeout_s),
            health=redis_health,
        ),
        all_reader=admin_config,  # P6-01: include_inactive reads PostgreSQL
    )
    queries = SqlTicketQueries(db)
    signer = PresignMediaSigner(settings)
    reads = TicketReadService(queries, SqlNearbyFinder(db), categories, signer)
    # P5-01: the workflow kernel extended with the work-order statements (§20.1)
    workflow_uow = SqlUnitOfWork(db, SqlAssignmentTx)
    work_order_queries = SqlWorkOrderQueries(db)
    notifier = RedisCivicNotifier(cache)
    # P5-02: the workflow kernel extended with the feedback statements (§20.1)
    feedback_uow = SqlUnitOfWork(db, SqlFeedbackTx)

    async def close() -> None:
        await redis_health.aclose()  # first: the probe must not outlive the clients
        if owned_redis:
            await cache.aclose()
        if owned_engine:
            await db.dispose()

    return CivicServices(
        categories=categories,
        zones=queries,
        intake=IntakeService(queue, categories),
        receipts=ReceiptQueryService(ApiReceiptReader(RedisReceiptStore(cache))),
        reads=reads,
        media=MediaUploadService(signer, queries),
        assignments=AssignmentService(workflow_uow, reads, notifier),
        work_orders=WorkOrderService(workflow_uow, work_order_queries, notifier),
        crews=work_order_queries,
        feedback=FeedbackService(feedback_uow, reads, SqlDisputeQueries(db), signer, notifier),
        admin_config=AdminConfigService(admin_config),  # P6-01
        analytics=AnalyticsService(SqlAnalyticsReader(db)),  # P6-01
        close=close,
    )


def install_services(app: FastAPI, services: CivicServices) -> None:
    """Attach the use cases (and injected keys, if any) to ``app`` (lifespan and tests)."""
    setattr(app.state, CATEGORY_SERVICE_ATTR, services.categories)
    setattr(app.state, ZONE_READER_ATTR, services.zones)
    setattr(app.state, INTAKE_SERVICE_ATTR, services.intake)
    setattr(app.state, RECEIPT_SERVICE_ATTR, services.receipts)
    setattr(app.state, TICKET_READS_ATTR, services.reads)
    setattr(app.state, MEDIA_SERVICE_ATTR, services.media)
    setattr(app.state, ASSIGNMENT_SERVICE_ATTR, services.assignments)
    setattr(app.state, WORK_ORDER_SERVICE_ATTR, services.work_orders)
    setattr(app.state, CREW_READER_ATTR, services.crews)
    setattr(app.state, FEEDBACK_SERVICE_ATTR, services.feedback)
    setattr(app.state, ADMIN_CONFIG_ATTR, services.admin_config)  # P6-01
    setattr(app.state, ANALYTICS_ATTR, services.analytics)  # P6-01
    if services.keys is not None:
        set_key_source(app, services.keys)


def create_app(
    settings: Settings | None = None, *, services: CivicServices | None = None
) -> FastAPI:
    """Build the Civic API application.

    No side effects: the database engine, Redis client, intake script and signer are created in
    the lifespan (so the OpenAPI export and tests need no secrets). Tests pass ``services``.
    """
    settings = settings or get_settings()
    configure_logging(settings.service_name, settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        wired = services or await build_services(settings)
        install_services(app, wired)
        async with AsyncExitStack() as stack:
            if wired.keys is None:
                # cached JWKS from Identity (ADR-008, P1-03)
                await stack.enter_async_context(jwks_lifespan()(app))
            try:
                yield
            finally:
                if wired.close is not None:
                    await wired.close()

    app = FastAPI(
        title="CityPulse Civic API",
        version=__version__,
        openapi_url=f"{API_PREFIX}/openapi.json",
        docs_url=f"{API_PREFIX}/docs",
        redoc_url=None,
        openapi_tags=OPENAPI_TAGS,
        lifespan=lifespan,
    )
    install_problem_handlers(app)
    app.add_exception_handler(CivicError, civic_error_handler)
    app.add_middleware(TraceMiddleware)
    app.include_router(health.router)
    app.include_router(admin.router, prefix=API_PREFIX)
    app.include_router(crews.router, prefix=API_PREFIX)
    app.include_router(media.router, prefix=API_PREFIX)
    app.include_router(intake.router, prefix=API_PREFIX)
    app.include_router(workflow.router, prefix=API_PREFIX)
    app.include_router(feedback.router, prefix=API_PREFIX)
    app.include_router(analytics.router, prefix=API_PREFIX)  # P6-01
    return app


app = create_app()
