"""``HEAD`` checks of civic photos before the worker links them (architecture.md §17 "Media keys").

A presigned ``PUT`` cannot enforce size or type, so every object is checked: missing (after
:data:`ATTEMPTS` tries, :data:`RETRY_INTERVAL_S` apart — only the keys still missing are tried
again, all in one round), larger than ``MAX_BYTES``, or not ``image/jpeg`` → not ready
(``MEDIA_MISSING``). Any other storage error (connection, 5xx, credentials) is raised so the
message is retried. Uses the internal ``STORAGE_ENDPOINT`` client (``storage_client()``); boto3 is
blocking, so each call runs in a thread. Keys never appear in logs or exception messages.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Final

from botocore.exceptions import ClientError

from civic.domain.media import CONTENT_TYPE, MAX_BYTES, object_key

if TYPE_CHECKING:
    from types_boto3_s3.client import S3Client

#: Tries per message for a missing object (1 + 2 retries: ~2 s worst case per message).
ATTEMPTS: Final = 3
RETRY_INTERVAL_S: Final = 1.0
_MISSING: Final = frozenset({"404", "NoSuchKey", "NotFound"})


class ObjectState(StrEnum):
    OK = "OK"
    MISSING = "MISSING"
    INVALID = "INVALID"


class StorageError(Exception):
    """A storage failure a retry may fix. Carries only the S3 error code, never the key."""


def _code(exc: ClientError) -> str:
    error: dict[str, Any] = dict(exc.response.get("Error", {}))
    return str(error.get("Code", ""))


class S3MediaInspector:
    """:class:`civic.domain.dedup.MediaInspector` on bucket ``media`` (``civic-media/`` keys)."""

    def __init__(
        self,
        client: S3Client,
        bucket: str,
        *,
        attempts: int = ATTEMPTS,
        interval_s: float = RETRY_INTERVAL_S,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        if attempts < 1:
            raise ValueError("attempts must be at least 1")
        self._client = client
        self._bucket = bucket
        self._attempts = attempts
        self._interval_s = interval_s
        self._sleep = sleep

    async def all_ready(self, keys: Sequence[str]) -> bool:
        pending = list(keys)
        for attempt in range(self._attempts):
            if attempt:
                await self._sleep(self._interval_s)
            states = await asyncio.gather(*(asyncio.to_thread(self._head, k) for k in pending))
            if ObjectState.INVALID in states:
                return False
            pending = [k for k, s in zip(pending, states, strict=True) if s is ObjectState.MISSING]
            if not pending:
                return True
        return False

    def _head(self, key: str) -> ObjectState:
        try:
            head = self._client.head_object(Bucket=self._bucket, Key=object_key(key))
        except ClientError as exc:
            code = _code(exc)
            if code in _MISSING:
                return ObjectState.MISSING
            raise StorageError(code or type(exc).__name__) from None
        content_type = str(head.get("ContentType") or "").split(";", 1)[0].strip().lower()
        if int(head.get("ContentLength", 0)) > MAX_BYTES or content_type != CONTENT_TYPE:
            return ObjectState.INVALID
        return ObjectState.OK


__all__ = ["ATTEMPTS", "RETRY_INTERVAL_S", "ObjectState", "S3MediaInspector", "StorageError"]
