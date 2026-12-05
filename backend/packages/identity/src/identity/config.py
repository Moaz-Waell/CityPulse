"""Identity service settings: env vars + Docker secrets (see ``citypulse_common.settings``)."""

from __future__ import annotations

from functools import lru_cache

from citypulse_common.settings import BaseServiceSettings


class Settings(BaseServiceSettings):
    """Defaults match the compose contract; every value can be overridden by env."""

    service_name: str = "identity"
    db_name: str | None = "identity_db"
    db_user: str | None = "identity_svc"
    db_password_secret: str | None = "identity_svc_password"  # noqa: S105 - file name


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
