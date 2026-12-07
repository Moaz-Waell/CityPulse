"""Server-side KYC object reads: missing, too large (HEAD before GET), normal (P2-02 R5)."""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from typing import Any

import pytest
from botocore.exceptions import ClientError

from worker.identity.kyc.storage import MAX_OBJECT_BYTES, ObjectTooLargeError, S3ObjectStore


def _error(code: str) -> ClientError:
    return ClientError({"Error": {"Code": code, "Message": "x"}}, "HeadObject")


@dataclass
class FakeS3:
    objects: dict[str, bytes] = field(default_factory=dict)
    sizes: dict[str, int] = field(default_factory=dict)
    gets: list[str] = field(default_factory=list)
    error: str | None = None

    def head_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:  # noqa: N803
        if self.error:
            raise _error(self.error)
        if Key not in self.objects:
            raise _error("404")
        return {"ContentLength": self.sizes.get(Key, len(self.objects[Key]))}

    def get_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:  # noqa: N803
        self.gets.append(Key)
        return {"Body": io.BytesIO(self.objects[Key])}


def store(s3: FakeS3) -> S3ObjectStore:
    client: Any = s3
    return S3ObjectStore(client, "kyc-private")


def test_fetch_reads_the_object() -> None:
    s3 = FakeS3({"u/r/selfie.jpg": b"jpeg"})
    assert store(s3).fetch("u/r/selfie.jpg") == b"jpeg"


@pytest.mark.parametrize("code", ["404", "NoSuchKey", "NotFound"])
def test_missing_is_none(code: str) -> None:
    s3 = FakeS3(error=code)
    assert store(s3).fetch("u/r/id_front.jpg") is None


def test_other_errors_propagate() -> None:
    with pytest.raises(ClientError):
        store(FakeS3(error="AccessDenied")).fetch("u/r/id_front.jpg")


def test_too_large_is_refused_before_download() -> None:
    s3 = FakeS3({"k": b"x"}, sizes={"k": MAX_OBJECT_BYTES + 1})
    with pytest.raises(ObjectTooLargeError):
        store(s3).fetch("k")
    assert s3.gets == []


def test_replaced_after_head_is_still_capped() -> None:
    s3 = FakeS3({"k": b"x" * (MAX_OBJECT_BYTES + 1)}, sizes={"k": 10})
    with pytest.raises(ObjectTooLargeError):
        store(s3).fetch("k")
