"""``S3MediaInspector`` (P3-02 R2 step 3) with a fake S3 client: prefix + bucket, size and type
limits, retry rounds of only the missing keys, transient errors raised. No network."""

from __future__ import annotations

from typing import Any, cast

import pytest
from botocore.exceptions import ClientError

from civic.adapters.media_inspector import ATTEMPTS, S3MediaInspector, StorageError
from civic.domain.media import MAX_BYTES

A = "uploads/5a5a5a5a-0000-4000-8000-000000000001/00000000-0000-4000-8000-00000000000a.jpg"
B = "uploads/5a5a5a5a-0000-4000-8000-000000000001/00000000-0000-4000-8000-00000000000b.jpg"


def client_error(code: str) -> ClientError:
    return ClientError({"Error": {"Code": code, "Message": "x"}}, "HeadObject")


class FakeS3:
    def __init__(self, objects: dict[str, dict[str, Any]], appear_after: int = 0) -> None:
        self.objects = objects
        self.appear_after = appear_after  # missing objects appear on this round (0 = never)
        self.calls: list[tuple[str, str]] = []
        self.error: str | None = None

    def head_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:  # noqa: N803 - boto3 API
        self.calls.append((Bucket, Key))
        if self.error is not None:
            raise client_error(self.error)
        meta = self.objects.get(Key)
        if meta is None:
            raise client_error("404")
        return meta


JPEG = {"ContentLength": 400_000, "ContentType": "image/jpeg"}


def inspector(s3: FakeS3, sleeps: list[float]) -> S3MediaInspector:
    async def sleep(seconds: float) -> None:
        sleeps.append(seconds)

    return S3MediaInspector(cast(Any, s3), "media", sleep=sleep)


async def test_all_present_uses_media_bucket_and_civic_prefix() -> None:
    s3 = FakeS3({f"civic-media/{A}": JPEG, f"civic-media/{B}": JPEG})
    sleeps: list[float] = []
    assert await inspector(s3, sleeps).all_ready([A, B])
    assert sorted(s3.calls) == [("media", f"civic-media/{A}"), ("media", f"civic-media/{B}")]
    assert sleeps == []


async def test_retries_only_missing_keys_in_one_round_then_fails() -> None:
    s3 = FakeS3({f"civic-media/{A}": JPEG})
    sleeps: list[float] = []
    assert not await inspector(s3, sleeps).all_ready([A, B])
    keys = [k for _, k in s3.calls]
    assert keys.count(f"civic-media/{A}") == 1
    assert keys.count(f"civic-media/{B}") == ATTEMPTS == 3
    assert sleeps == [1.0, 1.0]  # ~2 s worst case per message, not per key


async def test_object_that_appears_during_retries_is_accepted() -> None:
    s3 = FakeS3({})
    sleeps: list[float] = []
    insp = inspector(s3, sleeps)

    async def sleep(seconds: float) -> None:
        sleeps.append(seconds)
        s3.objects[f"civic-media/{A}"] = JPEG

    insp._sleep = sleep
    assert await insp.all_ready([A])
    assert sleeps == [1.0]


@pytest.mark.parametrize(
    "meta",
    [
        {"ContentLength": MAX_BYTES + 1, "ContentType": "image/jpeg"},
        {"ContentLength": 1000, "ContentType": "image/png"},
        {"ContentLength": 1000},
    ],
)
async def test_too_large_or_wrong_type_is_not_ready_without_retry(meta: dict[str, Any]) -> None:
    s3 = FakeS3({f"civic-media/{A}": meta})
    sleeps: list[float] = []
    assert not await inspector(s3, sleeps).all_ready([A])
    assert sleeps == []


async def test_exactly_max_bytes_and_type_parameters_are_accepted() -> None:
    meta = {"ContentLength": MAX_BYTES, "ContentType": "image/jpeg; charset=binary"}
    s3 = FakeS3({f"civic-media/{A}": meta})
    assert await inspector(s3, []).all_ready([A])


@pytest.mark.parametrize("code", ["InternalError", "503", "AccessDenied"])
async def test_other_storage_errors_raise_without_the_key(code: str) -> None:
    s3 = FakeS3({})
    s3.error = code
    with pytest.raises(StorageError) as info:
        await inspector(s3, []).all_ready([A])
    assert A not in str(info.value)
    assert "uploads" not in str(info.value)
