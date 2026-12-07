"""Server-side reads of KYC objects from ``kyc-private`` on the internal ``STORAGE_ENDPOINT``.

The size is checked with ``HEAD`` before anything is downloaded (objects > 10 MB are refused: the
app uploads ~400 KB). Keys never appear in logs or exception messages.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Final, Protocol

from botocore.exceptions import ClientError

if TYPE_CHECKING:
    from types_boto3_s3.client import S3Client

MAX_OBJECT_BYTES: Final = 10 * 1024 * 1024
_MISSING: Final = frozenset({"404", "NoSuchKey", "NotFound"})


class ObjectTooLargeError(Exception):
    """The object is larger than :data:`MAX_OBJECT_BYTES`."""


class ObjectStore(Protocol):
    def fetch(self, key: str) -> bytes | None:
        """The object's bytes; ``None`` if it does not exist; :class:`ObjectTooLargeError`."""
        ...


def _code(exc: ClientError) -> str:
    error: dict[str, Any] = dict(exc.response.get("Error", {}))
    return str(error.get("Code", ""))


class S3ObjectStore:
    def __init__(self, client: S3Client, bucket: str) -> None:
        self._client = client
        self._bucket = bucket

    def fetch(self, key: str) -> bytes | None:
        try:
            head = self._client.head_object(Bucket=self._bucket, Key=key)
            if head["ContentLength"] > MAX_OBJECT_BYTES:
                raise ObjectTooLargeError
            body = self._client.get_object(Bucket=self._bucket, Key=key)["Body"]
            data = body.read(MAX_OBJECT_BYTES + 1)
        except ClientError as exc:
            if _code(exc) in _MISSING:
                return None
            raise
        if len(data) > MAX_OBJECT_BYTES:  # replaced between HEAD and GET
            raise ObjectTooLargeError
        return data
