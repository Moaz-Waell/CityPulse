"""Stream names (SAD Table 3.18) and :func:`publish`."""

from __future__ import annotations

from collections.abc import Awaitable, Mapping
from types import MappingProxyType
from typing import Any, Protocol

from citypulse_common.streams.envelope import Envelope

CIVIC_INTAKE = "civic.intake"
KYC_VERIFY = "kyc.verify"
EMERGENCY_ARCHIVE = "emergency.archive"
NOTIFY_OUTBOUND = "notify.outbound"

#: Stream -> its one consumer group.
GROUPS: Mapping[str, str] = MappingProxyType(
    {
        CIVIC_INTAKE: "civic-workers",
        KYC_VERIFY: "kyc-workers",
        EMERGENCY_ARCHIVE: "archive-workers",
        NOTIFY_OUTBOUND: "notify-workers",
    }
)

DEFAULT_MAXLEN = 10_000
_MAXLEN: Mapping[str, int] = MappingProxyType({CIVIC_INTAKE: 100_000})


def dlq(stream: str) -> str:
    """Name of the dead-letter stream of ``stream`` (D6-7)."""
    return f"{stream}.dlq"


def default_maxlen(stream: str) -> int:
    return _MAXLEN.get(stream, DEFAULT_MAXLEN)


class StreamWriter(Protocol):
    """The one command :func:`publish` needs; ``redis.asyncio.Redis`` satisfies it."""

    def xadd(
        self,
        name: str,
        fields: dict[Any, Any],
        *,
        maxlen: int | None = None,
        approximate: bool = True,
    ) -> Awaitable[Any]: ...


async def publish(
    redis: StreamWriter, stream: str, envelope: Envelope, maxlen: int | None = None
) -> str:
    """Append ``envelope`` to ``stream`` (``MAXLEN ~``) and return the entry id."""
    cap = default_maxlen(stream) if maxlen is None else maxlen
    entry_id = await redis.xadd(stream, dict(envelope.to_fields()), maxlen=cap, approximate=True)
    return entry_id.decode() if isinstance(entry_id, bytes) else str(entry_id)


__all__ = [
    "CIVIC_INTAKE",
    "DEFAULT_MAXLEN",
    "EMERGENCY_ARCHIVE",
    "GROUPS",
    "KYC_VERIFY",
    "NOTIFY_OUTBOUND",
    "StreamWriter",
    "default_maxlen",
    "dlq",
    "publish",
]
