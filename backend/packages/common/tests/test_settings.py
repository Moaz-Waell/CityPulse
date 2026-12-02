"""Settings read env + Docker secret files (task R2 settings / R8)."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from citypulse_common.settings import (
    BaseServiceSettings,
    GeocoderProvider,
    MissingSecretError,
    PushProvider,
    SmsProvider,
    VoiceProvider,
    read_secret,
)


@pytest.fixture
def secrets_dir(tmp_path: Path) -> Path:
    (tmp_path / "civic_svc_password").write_text("p@ss/w:rd\n", encoding="utf-8")
    (tmp_path / "redis_password").write_text("r3dis\n", encoding="utf-8")
    (tmp_path / "empty_secret").write_text("  \n", encoding="utf-8")
    return tmp_path


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch, secrets_dir: Path) -> pytest.MonkeyPatch:
    for key in ("SMS_PROVIDER", "VOICE_PROVIDER", "PUSH_PROVIDER", "GEOCODER_PROVIDER"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("SECRETS_DIR", str(secrets_dir))
    monkeypatch.setenv("DB_HOST", "postgres")
    monkeypatch.setenv("DB_NAME", "citypulse_db")
    monkeypatch.setenv("DB_USER", "civic_svc")
    monkeypatch.setenv("DB_PASSWORD_SECRET", "civic_svc_password")
    monkeypatch.setenv("REDIS_HOST", "redis")
    return monkeypatch


def test_read_secret_strips_and_handles_missing(secrets_dir: Path) -> None:
    assert read_secret("civic_svc_password", secrets_dir) == "p@ss/w:rd"
    assert read_secret("empty_secret", secrets_dir) is None
    assert read_secret("nope", secrets_dir) is None
    assert read_secret("nope", secrets_dir / "missing-dir") is None


@pytest.mark.parametrize("bad", ["../etc/passwd", "a/b", "a\\b", "..", ""])
def test_read_secret_rejects_paths(secrets_dir: Path, bad: str) -> None:
    with pytest.raises(ValueError, match="plain file name"):
        read_secret(bad, secrets_dir)


def test_database_url_combines_env_and_secret_file(env: pytest.MonkeyPatch) -> None:
    settings = BaseServiceSettings()
    assert settings.database_url() == (
        "postgresql+asyncpg://civic_svc:p%40ss%2Fw%3Ard@postgres:5432/citypulse_db"
    )
    assert settings.database_url("postgresql+psycopg").startswith("postgresql+psycopg://")


def test_redis_url_uses_password_secret(env: pytest.MonkeyPatch) -> None:
    assert BaseServiceSettings().redis_url() == "redis://:r3dis@redis:6379/0"


def test_redis_url_without_secret(env: pytest.MonkeyPatch, tmp_path: Path) -> None:
    env.setenv("SECRETS_DIR", str(tmp_path / "none"))
    assert BaseServiceSettings().redis_url() == "redis://redis:6379/0"


def test_missing_db_secret_raises_without_value(env: pytest.MonkeyPatch) -> None:
    env.setenv("DB_PASSWORD_SECRET", "absent_password")
    with pytest.raises(MissingSecretError, match="absent_password"):
        BaseServiceSettings().database_url()


def test_provider_defaults_match_claude_md(env: pytest.MonkeyPatch) -> None:
    s = BaseServiceSettings()
    assert s.sms_provider is SmsProvider.CONSOLE
    assert s.voice_provider is VoiceProvider.FAKE
    assert s.push_provider is PushProvider.LOG
    assert s.geocoder_provider is GeocoderProvider.FAKE
    assert s.webrtc_ice_servers == [{"urls": "stun:stun.l.google.com:19302"}]
    assert s.map_style_url == "https://tiles.openfreemap.org/styles/liberty"


def test_demo_provider_values_from_env(env: pytest.MonkeyPatch) -> None:
    env.setenv("SMS_PROVIDER", "android_gateway")
    env.setenv("VOICE_PROVIDER", "WebRTC")
    env.setenv("PUSH_PROVIDER", "fcm")
    env.setenv("GEOCODER_PROVIDER", "nominatim")
    env.setenv("WEBRTC_ICE_SERVERS", '[{"urls": "stun:a"}, {"urls": "turn:b", "username": "u"}]')
    env.setenv("PUBLIC_BASE_URL", "")
    s = BaseServiceSettings()
    assert s.sms_provider is SmsProvider.ANDROID_GATEWAY
    assert s.voice_provider is VoiceProvider.WEBRTC
    assert s.push_provider is PushProvider.FCM
    assert s.geocoder_provider is GeocoderProvider.NOMINATIM
    assert s.webrtc_ice_servers[1]["urls"] == "turn:b"
    assert s.public_base_url is None


@pytest.mark.parametrize(
    ("var", "value"),
    [("SMS_PROVIDER", "twilio"), ("VOICE_PROVIDER", "twilio"), ("GEOCODER_PROVIDER", "mapbox")],
)
def test_unknown_provider_is_rejected(env: pytest.MonkeyPatch, var: str, value: str) -> None:
    env.setenv(var, value)
    with pytest.raises(ValidationError):
        BaseServiceSettings()
