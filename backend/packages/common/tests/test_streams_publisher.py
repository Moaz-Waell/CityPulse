"""publish(): XADD arguments, default caps, names from SAD Table 3.18."""

from __future__ import annotations

from typing import Any

import pytest

from citypulse_common import streams
from citypulse_common.streams import Envelope, publish


class FakeRedis:
    def __init__(self, entry_id: str | bytes = "1-0") -> None:
        self.entry_id = entry_id
        self.calls: list[tuple[str, dict[Any, Any], int | None, bool]] = []

    async def xadd(
        self,
        name: str,
        fields: dict[Any, Any],
        *,
        maxlen: int | None = None,
        approximate: bool = True,
    ) -> str | bytes:
        self.calls.append((name, fields, maxlen, approximate))
        return self.entry_id


ENV = Envelope(type="t", producer="civic", data={"a": 1}, trace_id="t1")


@pytest.mark.parametrize(
    ("stream", "cap"),
    [
        (streams.CIVIC_INTAKE, 100_000),
        (streams.KYC_VERIFY, 10_000),
        (streams.EMERGENCY_ARCHIVE, 10_000),
        (streams.NOTIFY_OUTBOUND, 10_000),
    ],
)
async def test_publish_uses_the_default_cap(stream: str, cap: int) -> None:
    redis = FakeRedis()
    assert await publish(redis, stream, ENV) == "1-0"
    assert redis.calls == [(stream, ENV.to_fields(), cap, True)]


async def test_explicit_cap_wins_and_bytes_ids_are_decoded() -> None:
    redis = FakeRedis(b"5-1")
    assert await publish(redis, "test.x", ENV, maxlen=7) == "5-1"
    assert redis.calls[0][2] == 7


def test_names_match_table_3_18() -> None:
    assert dict(streams.GROUPS) == {
        "civic.intake": "civic-workers",
        "kyc.verify": "kyc-workers",
        "emergency.archive": "archive-workers",
        "notify.outbound": "notify-workers",
    }
    assert streams.dlq("civic.intake") == "civic.intake.dlq"
