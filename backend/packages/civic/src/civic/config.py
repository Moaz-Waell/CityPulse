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
    #: Per try, DNS included. 2 tries + the pause must stay under the 4 s of §18 (P7-07).
    redis_connect_timeout_s: float = 1.0
    redis_retries: int = 1
    db_pool_size: int = 5

    # --- P3-06: no intake request waits on PostgreSQL or on a stopped Redis (architecture §18)
    category_db_timeout_s: float = 0.3  # CATEGORY_DB_TIMEOUT_S
    redis_down_memo_s: float = 5.0  # REDIS_DOWN_MEMO_S: until the first probe
    # --- P7-07: while Redis is marked down one background PING looks for it, requests never do
    redis_probe_every_s: float = 1.0  # after a failed probe
    redis_probe_timeout_s: float = 0.5  # connect and read, each


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
