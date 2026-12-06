"""Presigned storage URLs (ADR-005) and the internal storage client (architecture.md §3.C, §15).

* :func:`presign_put` / :func:`presign_get` sign S3-compatible (MinIO) URLs **locally** with
  SigV4: no network call. Path-style, region ``us-east-1``, host = ``STORAGE_PUBLIC_ENDPOINT``
  (what the phone or browser can reach), valid at most 15 minutes.
* :func:`key_belongs_to` re-checks that a submitted key embeds the caller's ``sub`` (or alert id).
* :func:`storage_client` talks to ``STORAGE_ENDPOINT`` (the internal Docker hostname) for
  server-side reads by the worker. Never put that endpoint in a URL given to a client.

Credentials come from the storage secret files (``minio_root_user`` / ``minio_root_password`` by
default). Presigned URLs are secrets in transit: never log them (``citypulse_common.logging``
masks any ``X-Amz-*`` query string).

Example::

    upload = presign_put("kyc-private", f"{sub}/{record_id}/id_front.jpg", settings=settings)
    upload.url, upload.method, upload.headers  # -> the app PUTs the bytes with exactly these
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import TYPE_CHECKING
from uuid import UUID

import boto3
from botocore.config import Config

from citypulse_common.settings import BaseServiceSettings

if TYPE_CHECKING:
    from types_boto3_s3.client import S3Client

#: ADR-005: presigned URLs live 15 minutes at most.
MAX_EXPIRES_S = 900
SIGNING_REGION = "us-east-1"


@dataclass(frozen=True, slots=True)
class PresignedUpload:
    """What the client needs to upload one object: ``PUT url`` with exactly ``headers``."""

    url: str = field(repr=False)
    key: str
    method: str
    headers: dict[str, str]
    expires_at: datetime


class StorageConfigError(RuntimeError):
    """Storage credentials are missing. The message names the secret file, never a value."""


def _check_expiry(expires_s: int) -> None:
    if not 1 <= expires_s <= MAX_EXPIRES_S:
        raise ValueError(f"expires_s must be between 1 and {MAX_EXPIRES_S}")


def _check_key(key: str) -> None:
    if not key or key.startswith("/") or "\\" in key:
        raise ValueError("object key must be a relative path")
    if any(part in {"", ".", ".."} for part in key.split("/")):
        raise ValueError("object key has an empty or relative segment")


@lru_cache(maxsize=8)
def _client(endpoint: str, access_key: str, secret_key: str) -> S3Client:
    # boto3 only builds objects here; signing later is pure computation (no network call).
    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name=SIGNING_REGION,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            connect_timeout=2,
            read_timeout=10,
            retries={"max_attempts": 2, "mode": "standard"},
        ),
    )


def _credentials(settings: BaseServiceSettings) -> tuple[str, str]:
    access = settings.secret(settings.storage_access_key_secret)
    secret = settings.secret(settings.storage_secret_key_secret)
    if access is None:
        raise StorageConfigError(
            f"secret file '{settings.storage_access_key_secret}' is missing or empty"
        )
    if secret is None:
        raise StorageConfigError(
            f"secret file '{settings.storage_secret_key_secret}' is missing or empty"
        )
    return access, secret


@lru_cache(maxsize=1)
def _default_settings() -> BaseServiceSettings:
    return BaseServiceSettings()


def _signer(settings: BaseServiceSettings | None) -> S3Client:
    settings = settings or _default_settings()
    access, secret = _credentials(settings)
    return _client(settings.storage_public_endpoint.rstrip("/"), access, secret)


def presign_put(
    bucket: str,
    key: str,
    *,
    content_type: str = "image/jpeg",
    expires_s: int = MAX_EXPIRES_S,
    settings: BaseServiceSettings | None = None,
) -> PresignedUpload:
    """Sign a ``PUT`` of ``bucket/key`` for the public endpoint. The client must send exactly
    the returned ``headers`` (the ``Content-Type`` is part of the signature)."""
    _check_expiry(expires_s)
    _check_key(key)
    expires_at = datetime.now(UTC).replace(microsecond=0) + timedelta(seconds=expires_s)
    url = _signer(settings).generate_presigned_url(
        ClientMethod="put_object",
        Params={"Bucket": bucket, "Key": key, "ContentType": content_type},
        ExpiresIn=expires_s,
        HttpMethod="PUT",
    )
    return PresignedUpload(
        url=url,
        key=key,
        method="PUT",
        headers={"Content-Type": content_type},
        expires_at=expires_at,
    )


def presign_get(
    bucket: str,
    key: str,
    *,
    expires_s: int = MAX_EXPIRES_S,
    settings: BaseServiceSettings | None = None,
) -> str:
    """Sign a ``GET`` of ``bucket/key`` for the public endpoint (e.g. console photos)."""
    _check_expiry(expires_s)
    _check_key(key)
    return _signer(settings).generate_presigned_url(
        ClientMethod="get_object",
        Params={"Bucket": bucket, "Key": key},
        ExpiresIn=expires_s,
        HttpMethod="GET",
    )


def key_belongs_to(key: str, owner_id: UUID | str, *, prefix: str = "") -> bool:
    """True if ``key`` (after the fixed ``prefix``, e.g. ``"civic-media/uploads/"``) starts with
    the segment ``owner_id`` and is a clean relative path."""
    if prefix:
        if not key.startswith(prefix):
            return False
        key = key[len(prefix) :]
    try:
        _check_key(key)
    except ValueError:
        return False
    first, sep, rest = key.partition("/")
    return bool(sep and rest) and first == str(owner_id)


def storage_client(settings: BaseServiceSettings | None = None) -> S3Client:
    """S3 client on the internal ``STORAGE_ENDPOINT`` for server-side object reads."""
    settings = settings or _default_settings()
    access, secret = _credentials(settings)
    return _client(settings.storage_endpoint.rstrip("/"), access, secret)


__all__ = [
    "MAX_EXPIRES_S",
    "PresignedUpload",
    "StorageConfigError",
    "key_belongs_to",
    "presign_get",
    "presign_put",
    "storage_client",
]
