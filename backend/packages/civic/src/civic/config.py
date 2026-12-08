"""Civic service settings: env vars + Docker secrets (see ``citypulse_common.settings``)."""

from __future__ import annotations

from functools import lru_cache

from citypulse_common.settings import BaseServiceSettings


class Settings(BaseServiceSettings):
    """Defaults match the compose contract; every value can be overridden by env."""

    service_name: str = "civic"
    db_name: str | None = "citypulse_db"
    db_user: str | None = "civic_svc"
    db_password_secret: str | None = "civic_svc_password"  # noqa: S105 - file name

    # --- P3-01 intake: a stopped Redis must fail fast (503 INTAKE_UNAVAILABLE), not hang
    redis_socket_timeout_s: float = 2.0
    redis_connect_timeout_s: float = 2.0
    redis_retries: int = 1
    db_pool_size: int = 5

    # --- P3-06: no intake request waits on PostgreSQL or on a stopped Redis (architecture §18)
    category_db_timeout_s: float = 0.3  # CATEGORY_DB_TIMEOUT_S
    redis_down_memo_s: float = 5.0  # REDIS_DOWN_MEMO_S


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
