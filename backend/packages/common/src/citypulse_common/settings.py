"""Service settings: environment variables + Docker secret files (CLAUDE.md §6, §9).

* Plain settings come from env vars (case-insensitive; field ``db_host`` ↔ ``DB_HOST``).
* Secrets come from files in ``SECRETS_DIR`` (default ``/run/secrets``): compose mounts each Docker
  secret there under its own name (``civic_svc_password``, ``redis_password``, …). The env var only
  names the file (e.g. ``DB_PASSWORD_SECRET=civic_svc_password``), so no password is ever inline.
* :meth:`BaseServiceSettings.database_url` and :meth:`~BaseServiceSettings.redis_url` combine host
  and user env vars with the password file. URLs are built with :func:`urllib.parse.quote` (no
  SQLAlchemy import here, so controllers importing settings never pull in the DB driver).

Provider switches use exactly the values of CLAUDE.md §9 / ADR-011..013.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Any
from urllib.parse import quote

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_SECRETS_DIR = Path("/run/secrets")
DEFAULT_ICE_SERVERS: list[dict[str, Any]] = [{"urls": "stun:stun.l.google.com:19302"}]
DEFAULT_MAP_STYLE_URL = "https://tiles.openfreemap.org/styles/liberty"


class SmsProvider(StrEnum):
    CONSOLE = "console"
    ANDROID_GATEWAY = "android_gateway"


class VoiceProvider(StrEnum):
    FAKE = "fake"
    WEBRTC = "webrtc"


class PushProvider(StrEnum):
    LOG = "log"
    FCM = "fcm"


class GeocoderProvider(StrEnum):
    FAKE = "fake"
    NOMINATIM = "nominatim"


class MissingSecretError(RuntimeError):
    """A required secret file is absent or empty. The message names the file, never a value."""


def read_secret(name: str, secrets_dir: Path = DEFAULT_SECRETS_DIR) -> str | None:
    """Return the stripped content of ``secrets_dir/name``, or ``None`` if missing or empty."""
    if not name or "/" in name or "\\" in name or name in {".", ".."}:
        raise ValueError("secret name must be a plain file name")
    path = secrets_dir / name
    try:
        value = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError, NotADirectoryError, PermissionError:
        return None
    return value or None


class BaseServiceSettings(BaseSettings):
    """Settings shared by every service and the worker. Subclass per service to set defaults."""

    model_config = SettingsConfigDict(
        env_prefix="",
        case_sensitive=False,
        extra="ignore",
        frozen=True,
    )

    # --- runtime
    service_name: str = "citypulse"
    app_env: str = "local"
    log_level: str = "INFO"
    secrets_dir: Path = DEFAULT_SECRETS_DIR

    # --- PostgreSQL (password from the file named by db_password_secret)
    db_host: str = "postgres"
    db_port: int = 5432
    db_name: str | None = None
    db_user: str | None = None
    db_password_secret: str | None = None

    # --- Redis (password from the file named by redis_password_secret)
    redis_host: str = "redis"
    redis_port: int = 6379
    redis_db: int = 0
    redis_password_secret: str = "redis_password"  # noqa: S105 - file name

    # --- object storage (MinIO in every environment; citypulse_common.presign)
    #: Host the phone/browser reaches; presigned URLs are signed for it.
    storage_public_endpoint: str = "http://localhost:9000"
    #: Internal endpoint for server-side reads (worker). Never in a URL given to a client.
    storage_endpoint: str = "http://minio:9000"
    storage_access_key_secret: str = "minio_root_user"  # noqa: S105 - file name
    storage_secret_key_secret: str = "minio_root_password"  # noqa: S105 - file name
    kyc_bucket: str = "kyc-private"
    media_bucket: str = "media"

    # --- provider switches (CLAUDE.md §9)
    sms_provider: SmsProvider = SmsProvider.CONSOLE
    voice_provider: VoiceProvider = VoiceProvider.FAKE
    push_provider: PushProvider = PushProvider.LOG
    geocoder_provider: GeocoderProvider = GeocoderProvider.FAKE

    # --- provider details (non-secret)
    webrtc_ice_servers: list[dict[str, Any]] = Field(
        default_factory=lambda: [dict(s) for s in DEFAULT_ICE_SERVERS]
    )
    map_style_url: str = DEFAULT_MAP_STYLE_URL
    nominatim_contact_email: str | None = None
    sms_gateway_url: str | None = None
    public_base_url: str | None = None

    @field_validator(
        "db_name",
        "db_user",
        "db_password_secret",
        "nominatim_contact_email",
        "sms_gateway_url",
        "public_base_url",
        mode="before",
    )
    @classmethod
    def _empty_is_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator(
        "sms_provider", "voice_provider", "push_provider", "geocoder_provider", mode="before"
    )
    @classmethod
    def _lower_provider(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    # ------------------------------------------------------------------ secrets
    def secret(self, name: str) -> str | None:
        """Read the Docker secret ``name`` from :attr:`secrets_dir`."""
        return read_secret(name, self.secrets_dir)

    def require_secret(self, name: str) -> str:
        """Read a secret that must exist; raises :class:`MissingSecretError` otherwise."""
        value = self.secret(name)
        if value is None:
            raise MissingSecretError(f"secret file '{name}' is missing or empty in secrets_dir")
        return value

    # ------------------------------------------------------------------ URLs
    def database_url(self, driver: str = "postgresql+asyncpg") -> str:
        """``driver://user:password@host:port/db`` with the password from its secret file."""
        if not (self.db_name and self.db_user and self.db_password_secret):
            raise MissingSecretError("DB_NAME, DB_USER and DB_PASSWORD_SECRET must be set")
        password = self.require_secret(self.db_password_secret)
        return (
            f"{driver}://{quote(self.db_user, safe='')}:{quote(password, safe='')}"
            f"@{self.db_host}:{self.db_port}/{quote(self.db_name, safe='')}"
        )

    def redis_url(self) -> str:
        """``redis://:password@host:port/db`` (no password part if the secret is absent)."""
        password = self.secret(self.redis_password_secret)
        auth = f":{quote(password, safe='')}@" if password else ""
        return f"redis://{auth}{self.redis_host}:{self.redis_port}/{self.redis_db}"

    @property
    def is_local(self) -> bool:
        return self.app_env == "local"


__all__ = [
    "BaseServiceSettings",
    "GeocoderProvider",
    "MissingSecretError",
    "PushProvider",
    "SmsProvider",
    "VoiceProvider",
    "read_secret",
]
