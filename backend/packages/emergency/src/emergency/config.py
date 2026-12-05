"""Emergency service settings: env vars + Docker secrets (see ``citypulse_common.settings``)."""

from __future__ import annotations

from functools import lru_cache

from citypulse_common.settings import BaseServiceSettings


class Settings(BaseServiceSettings):
    """Defaults match the compose contract; every value can be overridden by env."""

    service_name: str = "emergency"
    db_name: str | None = "citypulse_db"
    db_user: str | None = "emergency_svc"
    db_password_secret: str | None = "emergency_svc_password"  # noqa: S105 - file name


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
