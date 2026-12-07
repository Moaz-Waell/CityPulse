"""Identity service settings: env vars + Docker secrets (see ``citypulse_common.settings``)."""

from __future__ import annotations

from functools import lru_cache

from pydantic import SecretStr, field_validator

from citypulse_common.settings import BaseServiceSettings

DEFAULT_SEED_USER_PASSWORD = "CityPulse-dev-2026"  # noqa: S105 - documented local-only default


class Settings(BaseServiceSettings):
    """Defaults match the compose contract; every value can be overridden by env."""

    service_name: str = "identity"
    db_name: str | None = "identity_db"
    db_user: str | None = "identity_svc"
    db_password_secret: str | None = "identity_svc_password"  # noqa: S105 - file name

    # --- Token Issuer (ADR-008): names of the Docker secret files in SECRETS_DIR.
    jwt_private_secret: str = "jwt_private"  # noqa: S105 - file name
    jwt_public_secret: str = "jwt_public"  # noqa: S105 - file name
    #: Optional previous public key, published in the JWKS during a key rotation (not mounted in
    #: M3, so the JWKS has one key). Names a secret file, e.g. ``jwt_public_previous``.
    jwt_public_previous_secret: str | None = None

    # --- Argon2id cost (RFC 9106 low-memory profile = argon2-cffi defaults).
    argon2_time_cost: int = 3
    argon2_memory_cost_kib: int = 65536
    argon2_parallelism: int = 4

    # --- Reverse geocoding (ADR-012, SAD Table 4.12); provider + contact email are shared settings.
    nominatim_base_url: str = "https://nominatim.openstreetmap.org"
    geocoder_timeout_s: float = 2.0
    geocoder_retries: int = 1
    geocoder_breaker_threshold: int = 5
    geocoder_breaker_open_s: float = 30.0

    # --- identity.cli seed-users (compose job seed-identity)
    seed_user_password: SecretStr | None = None

    @field_validator("jwt_public_previous_secret", "seed_user_password", mode="before")
    @classmethod
    def _blank_is_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
