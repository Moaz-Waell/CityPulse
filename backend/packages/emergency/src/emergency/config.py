"""Emergency service settings: env vars + Docker secrets (see ``citypulse_common.settings``).

Every Phase 4 setting of architecture.md §19.10 lives here (P4-01 kernel owns this file).
``VOICE_PROVIDER``, ``WEBRTC_ICE_SERVERS`` and ``MEDIA_BUCKET`` come from the shared base settings.
"""

from __future__ import annotations

from functools import lru_cache

from citypulse_common.settings import BaseServiceSettings


class Settings(BaseServiceSettings):
    """Defaults match the compose contract; every value can be overridden by env."""

    service_name: str = "emergency"
    db_name: str | None = "citypulse_db"
    db_user: str | None = "emergency_svc"
    db_password_secret: str | None = "emergency_svc_password"  # noqa: S105 - file name

    # --- SOS intake (§19.4)
    sos_max_body_bytes: int = 10_240
    # --- Realtime store: fail fast so an SOS gets 503 SOS_UNAVAILABLE within ~1 s (§19.4)
    emergency_redis_connect_timeout_s: float = 0.5
    emergency_redis_socket_timeout_s: float = 1.0
    redis_down_memo_s: float = 5.0
    # --- WebSockets (§19.8, P4-02)
    ws_auth_timeout_s: float = 5.0
    ws_ping_interval_s: float = 20.0
    ws_max_frame_bytes: int = 16_384
    gps_min_interval_s: float = 2.0
    signal_sweep_interval_s: float = 5.0
    # --- FR-13 call timers (§19.8, P4-03)
    call_delivery_timeout_s: float = 5.0
    call_ring_timeout_s: float = 30.0
    # --- panic audio (§19.4 step 6): object = emergency_media_prefix + "sos/{id}/audio.m4a"
    emergency_media_prefix: str = "emergency-media/"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
