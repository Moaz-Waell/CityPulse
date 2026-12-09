"""citypulse_common.presign: local SigV4 signing for the public endpoint (P2-02 R1)."""

from __future__ import annotations

import logging
import socket
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest

from citypulse_common.logging import configure_logging
from citypulse_common.presign import (
    StorageConfigError,
    key_belongs_to,
    presign_get,
    presign_put,
    storage_client,
)
from citypulse_common.settings import BaseServiceSettings


@pytest.fixture
def settings(tmp_path: Path) -> BaseServiceSettings:
    (tmp_path / "minio_root_user").write_text("citypulse-test\n", encoding="utf-8")
    (tmp_path / "minio_root_password").write_text("not-a-real-secret-0123\n", encoding="utf-8")
    return BaseServiceSettings(
        secrets_dir=tmp_path,
        storage_public_endpoint="http://192.168.1.20:9000",
        storage_endpoint="http://minio:9000",
    )


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_: Any, **__: Any) -> None:
        raise AssertionError("presign must not open a network connection")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


def _query(url: str) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}


def test_put_is_signed_for_the_public_endpoint(settings: BaseServiceSettings) -> None:
    key = f"{uuid4()}/{uuid4()}/id_front.jpg"
    before = datetime.now(UTC)
    upload = presign_put("kyc-private", key, settings=settings)
    parts = urlsplit(upload.url)
    assert (parts.scheme, parts.netloc) == ("http", "192.168.1.20:9000")
    assert parts.path == f"/kyc-private/{key}"  # path-style
    q = _query(upload.url)
    assert q["X-Amz-Algorithm"] == "AWS4-HMAC-SHA256"
    assert q["X-Amz-Expires"] == "900"
    assert "/us-east-1/s3/aws4_request" in q["X-Amz-Credential"]
    assert len(q["X-Amz-Signature"]) == 64
    assert "content-type" in q["X-Amz-SignedHeaders"].split(";")
    assert upload.method == "PUT"
    assert upload.key == key
    assert upload.headers == {"Content-Type": "image/jpeg"}
    expected = before + timedelta(seconds=900)
    assert abs((upload.expires_at - expected).total_seconds()) < 5
    assert upload.url not in repr(upload)


def test_get_and_custom_expiry(settings: BaseServiceSettings) -> None:
    url = presign_get("media", "civic-media/uploads/u/1.jpg", expires_s=60, settings=settings)
    assert urlsplit(url).netloc == "192.168.1.20:9000"
    assert _query(url)["X-Amz-Expires"] == "60"


@pytest.mark.parametrize("expires", [0, 901])
def test_expiry_is_capped_at_15_minutes(settings: BaseServiceSettings, expires: int) -> None:
    with pytest.raises(ValueError, match="expires_s"):
        presign_put("kyc-private", "a/b.jpg", expires_s=expires, settings=settings)


@pytest.mark.parametrize("key", ["", "/abs/x.jpg", "a/../b.jpg", "a//b.jpg", "a\\b.jpg"])
def test_bad_keys_are_refused(settings: BaseServiceSettings, key: str) -> None:
    with pytest.raises(ValueError, match="key"):
        presign_put("kyc-private", key, settings=settings)


def test_missing_credentials_name_the_file_only(tmp_path: Path) -> None:
    settings = BaseServiceSettings(secrets_dir=tmp_path)
    with pytest.raises(StorageConfigError, match="minio_root_user"):
        presign_put("kyc-private", "a/b.jpg", settings=settings)


def test_storage_client_uses_the_internal_endpoint(settings: BaseServiceSettings) -> None:
    client = storage_client(settings)
    assert client.meta.endpoint_url == "http://minio:9000"


def test_key_belongs_to() -> None:
    owner = uuid4()
    assert key_belongs_to(f"{owner}/r/id_front.jpg", owner)
    assert key_belongs_to(f"{owner}/r/id_front.jpg", str(owner))
    assert not key_belongs_to(f"{uuid4()}/r/id_front.jpg", owner)
    assert not key_belongs_to(f"{owner}", owner)
    assert not key_belongs_to(f"{owner}/../x/y.jpg", owner)
    assert not key_belongs_to(f"x/{owner}/y.jpg", owner)
    media = f"civic-media/uploads/{owner}/p.jpg"
    assert key_belongs_to(media, owner, prefix="civic-media/uploads/")
    assert not key_belongs_to(media, owner)
    assert not key_belongs_to(f"other/{owner}/p.jpg", owner, prefix="civic-media/uploads/")


def test_urls_are_masked_in_logs(
    settings: BaseServiceSettings, capsys: pytest.CaptureFixture[str]
) -> None:
    configure_logging("test", "INFO")
    url = presign_put("kyc-private", "a/b.jpg", settings=settings).url
    logging.getLogger("test").info("upload url %s", url, extra={"url": url})
    out = capsys.readouterr()
    text = out.out + out.err
    assert "upload url" in text
    assert _query(url)["X-Amz-Signature"] not in text


class _Raw(logging.Handler):
    """Collects the unformatted messages (no redaction), to prove the records never exist."""

    def __init__(self) -> None:
        super().__init__(logging.DEBUG)
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(f"{record.name} {record.getMessage()}")


@pytest.mark.parametrize("level", ["DEBUG", logging.DEBUG, "INFO"])
def test_debug_logging_never_prints_a_canonical_request(
    settings: BaseServiceSettings, level: str | int
) -> None:
    """P4-06 R8: botocore / boto3 stay at WARNING whatever LOG_LEVEL is."""
    import io

    stream = io.StringIO()
    raw = _Raw()
    configure_logging("test", level, stream=stream)
    logging.getLogger().addHandler(raw)
    try:
        assert logging.getLogger("botocore").getEffectiveLevel() == logging.WARNING
        assert logging.getLogger("boto3").getEffectiveLevel() == logging.WARNING
        presign_put("media", f"civic-media/uploads/{uuid4()}/{uuid4()}.jpg", settings=settings)
        presign_get("media", f"civic-media/uploads/{uuid4()}/{uuid4()}.jpg", settings=settings)
        logging.getLogger("citypulse.test").debug("still at the service level")
    finally:
        logging.getLogger().removeHandler(raw)
        configure_logging("test", "INFO", stream=io.StringIO())
    assert "x-amz-" not in stream.getvalue().lower()
    assert not [line for line in raw.lines if line.startswith(("botocore", "boto3"))]
    if level != "INFO":  # the service's own DEBUG lines still come through
        assert "still at the service level" in stream.getvalue()
