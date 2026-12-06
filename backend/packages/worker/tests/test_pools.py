"""Each module gets only its own login; passwords come from the secret files."""

from __future__ import annotations

from pathlib import Path

import pytest

from citypulse_common.settings import BaseServiceSettings, MissingSecretError
from worker.runtime.consumer import RuntimeConfig
from worker.runtime.pools import create_module_engine, create_redis


@pytest.fixture
def settings(tmp_path: Path) -> BaseServiceSettings:
    for user in ("identity_svc", "civic_svc", "emergency_archive"):
        (tmp_path / f"{user}_password").write_text(f"pw-{user}/@")
    (tmp_path / "redis_password").write_text("pw-redis")
    return BaseServiceSettings(service_name="worker", secrets_dir=tmp_path, db_host="db")


@pytest.mark.parametrize(
    ("module", "user", "database"),
    [
        ("identity", "identity_svc", "identity_db"),
        ("civic", "civic_svc", "citypulse_db"),
        ("emergency", "emergency_archive", "citypulse_db"),
    ],
)
def test_engine_uses_the_owner_login(
    settings: BaseServiceSettings, module: str, user: str, database: str
) -> None:
    url = create_module_engine(module, settings).url
    assert (url.username, url.database, url.host) == (user, database, "db")
    assert url.password == f"pw-{user}/@"


def test_missing_secret_names_the_file_only(tmp_path: Path) -> None:
    settings = BaseServiceSettings(service_name="worker", secrets_dir=tmp_path)
    with pytest.raises(MissingSecretError, match="civic_svc_password"):
        create_module_engine("civic", settings)


def test_redis_socket_timeout_is_longer_than_the_blocking_read(
    settings: BaseServiceSettings,
) -> None:
    options = create_redis(settings).connection_pool.connection_kwargs
    assert options["socket_timeout"] * 1000 > RuntimeConfig().block_ms
    assert options["password"] == "pw-redis"
