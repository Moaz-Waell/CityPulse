"""Health check exit code follows Redis ``PING``."""

from __future__ import annotations

import socket
from pathlib import Path
from unittest.mock import Mock

import pytest
from redis import Redis

from worker import healthcheck


def test_healthy_when_redis_answers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Redis, "ping", Mock(return_value=True))
    assert healthcheck.main() == 0


def test_unhealthy_when_redis_is_unreachable(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with socket.socket() as s:  # a port nobody listens on
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    (tmp_path / "redis_password").write_text("pw-secret")
    monkeypatch.setenv("SECRETS_DIR", str(tmp_path))
    monkeypatch.setenv("REDIS_HOST", "127.0.0.1")
    monkeypatch.setenv("REDIS_PORT", str(port))
    assert healthcheck.main() == 1
    err = capsys.readouterr().err
    assert "redis not reachable" in err
    assert "pw-secret" not in err
