"""dlq_cli: metadata only on ``list``; exit code 1 when an id is gone."""

from __future__ import annotations

from typing import Any

import pytest

from worker import dlq_cli
from worker.runtime.dlq import DeadLetter

DEAD = DeadLetter("9-0", "kyc.submitted", "2026-12-05T10:00:00Z", "RuntimeError", "5", "1-0")
NO_REDIS: Any = None


@pytest.fixture(autouse=True)
def fake_dlq(monkeypatch: pytest.MonkeyPatch) -> None:
    async def list_dead(_redis: Any, _stream: str) -> list[DeadLetter]:
        return [DEAD]

    async def replay(_redis: Any, _stream: str, entry_id: str) -> str | None:
        return "10-0" if entry_id == DEAD.id else None

    monkeypatch.setattr(dlq_cli, "list_dead", list_dead)
    monkeypatch.setattr(dlq_cli, "replay", replay)


async def test_list_prints_metadata(capsys: pytest.CaptureFixture[str]) -> None:
    assert await dlq_cli.run_list(NO_REDIS, "kyc.verify") == 0
    out = capsys.readouterr().out
    assert "9-0  type=kyc.submitted  error=RuntimeError  deliveries=5" in out
    assert "1 dead letter(s) in kyc.verify.dlq" in out


async def test_replay_all_and_one_missing(capsys: pytest.CaptureFixture[str]) -> None:
    assert await dlq_cli.run_replay(NO_REDIS, "kyc.verify", None) == 0
    assert "9-0 -> 10-0" in capsys.readouterr().out
    assert await dlq_cli.run_replay(NO_REDIS, "kyc.verify", "8-0") == 1


def test_unknown_stream_is_refused() -> None:
    with pytest.raises(SystemExit):
        dlq_cli.main(["list", "nope"])
