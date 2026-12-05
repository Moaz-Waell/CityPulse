"""One PostgreSQL pool per worker module, each with its owner's login, and the Redis client."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from citypulse_common.settings import BaseServiceSettings

# redis-py's default socket_timeout (5 s) equals the runtime's BLOCK 5000, so an idle XREADGROUP
# would time out on the client side. Keep it clearly above the block time.
REDIS_SOCKET_TIMEOUT_S = 15.0


@dataclass(frozen=True, slots=True)
class DbLogin:
    database: str
    user: str
    password_secret: str
    search_path: str


#: CLAUDE.md §4.3. ``public`` stays on the path of citypulse_db because PostGIS lives there.
MODULE_LOGINS: Mapping[str, DbLogin] = MappingProxyType(
    {
        "identity": DbLogin("identity_db", "identity_svc", "identity_svc_password", "public"),
        "civic": DbLogin("citypulse_db", "civic_svc", "civic_svc_password", "civic,public"),
        "emergency": DbLogin(
            "citypulse_db", "emergency_archive", "emergency_archive_password", "emergency,public"
        ),
    }
)


def create_module_engine(module: str, settings: BaseServiceSettings) -> AsyncEngine:
    """Build the pool of ``module``. Connects lazily; a missing secret file raises here."""
    login = MODULE_LOGINS[module]
    url = settings.model_copy(
        update={
            "db_name": login.database,
            "db_user": login.user,
            "db_password_secret": login.password_secret,
        }
    ).database_url()
    return create_async_engine(
        url,
        pool_size=5,
        max_overflow=5,
        pool_pre_ping=True,
        hide_parameters=True,  # bound values (phones, names) never appear in exception text
        connect_args={
            "server_settings": {
                "search_path": login.search_path,
                "application_name": f"worker-{module}",
            }
        },
    )


def create_redis(settings: BaseServiceSettings) -> Redis:
    """Client for the runtime. ``surrogateescape`` lets an entry with invalid UTF-8 be read and
    dead-lettered byte for byte; a strict decoder would fail every later read of that entry."""
    return Redis.from_url(
        settings.redis_url(),
        decode_responses=True,
        encoding_errors="surrogateescape",
        socket_timeout=REDIS_SOCKET_TIMEOUT_S,
    )


__all__ = ["MODULE_LOGINS", "DbLogin", "create_module_engine", "create_redis"]
