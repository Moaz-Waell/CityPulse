"""PII-safe JSON logging (task R2 logging / R8, AC7, QA 5.3)."""

from __future__ import annotations

import io
import json
import logging
from collections.abc import Iterator

import pytest

from citypulse_common.logging import (
    REDACTED,
    JsonFormatter,
    PathOnlyAccessFilter,
    configure_logging,
    redact,
    redact_text,
    strip_query,
)
from citypulse_common.tracing import set_trace_id

JWT = (
    "eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9."
    "eyJzdWIiOiIxMjMiLCJyb2xlIjoiQ0lUSVpFTiJ9."
    "c2lnbmF0dXJlLXZhbHVlLWhlcmU"
)
PRESIGNED = (
    "http://localhost:9000/media/civic-media/u1/p.jpg?X-Amz-Algorithm=AWS4-HMAC-SHA256"
    "&X-Amz-Credential=minio%2F20261202%2Fus-east-1&X-Amz-Signature=abcdef0123456789"
)

# (case id, raw text, secret fragments that must disappear, text that must survive)
TEXT_CASES = [
    ("phone +20", "call +201012345678 now", ["+201012345678", "1012345678"], "call"),
    ("phone +20 spaced", "call +20 101 234 5678 now", ["101 234 5678"], "now"),
    ("phone 0020", "sms to 00201112345678", ["1112345678"], "sms to"),
    ("phone 01x", "user phone 01234567890 verified", ["01234567890"], "verified"),
    ("phone 015", "015-1234-5678", ["1234-5678"], ""),
    ("national id", "nid 29001011234567 ok", ["29001011234567"], "ok"),
    ("jwt", f"got token {JWT} for user", ["eyJhbGciOiJSUzI1NiIs", "c2lnbmF0dXJl"], "for user"),
    ("auth header", f"Authorization: Bearer {JWT}", ["eyJ"], "Authorization"),
    ("auth header json", '{"authorization": "Bearer abc.def.ghi"}', ["abc.def.ghi"], ""),
    ("bearer alone", "sent bearer abcDEF123token", ["abcDEF123token"], "sent"),
    ("presigned url", f"PUT {PRESIGNED} 200", ["X-Amz-Signature", "abcdef0123456789"], "p.jpg"),
    ("amz pair", "X-Amz-Signature=deadbeef", ["deadbeef"], "X-Amz-Signature"),
    ("otp kv", "otp=123456 sent", ["123456"], "sent"),
    ("code kv", "code: 654321", ["654321"], "code"),
    ("password kv", "password=hunter2", ["hunter2"], "password"),
    ("refresh_token kv", "refresh_token=abc123xyz", ["abc123xyz"], "refresh_token"),
    ("sdp json", '{"sdp": "v=0 o=- 4611 IN IP4 192.168.1.5"}', ["192.168.1.5"], "sdp"),
    ("candidate json", '{"candidate": "candidate:1 udp 10.0.0.7 5000"}', ["10.0.0.7"], ""),
]


@pytest.mark.parametrize(
    ("raw", "secrets", "kept"),
    [c[1:] for c in TEXT_CASES],
    ids=[c[0] for c in TEXT_CASES],
)
def test_redact_text_masks_every_pattern(raw: str, secrets: list[str], kept: str) -> None:
    out = redact_text(raw)
    for secret in secrets:
        assert secret not in out, out
    assert REDACTED in out
    assert kept in out


@pytest.mark.parametrize(
    "safe",
    [
        "4f9e2c0123456789abcdef0123456789",  # hex trace id
        "7b1c2d3e-0101-4234-8567-012345678901",  # uuid
        "GET /api/civic/tickets/nearby?lat=30.0444&lng=31.2357 200",
        "status_code=200 retry_after=5",
        "distance 63.4 m (limit 50 m)",
    ],
)
def test_redact_text_leaves_harmless_text_alone(safe: str) -> None:
    assert redact_text(safe) == safe


@pytest.mark.parametrize(
    "key",
    [
        "otp",
        "code",
        "password",
        "token",
        "sdp",
        "candidate",
        "OTP",
        "access_token",
        "db_password",
        "Authorization",
    ],
)
def test_sensitive_keys_are_masked(key: str) -> None:
    assert redact({key: "value-123", "keep": "x"}) == {key: REDACTED, "keep": "x"}


def test_redact_walks_nested_structures() -> None:
    data = {"user": {"phone": "+201012345678", "otp": 1234}, "items": [JWT, 29001011234567]}
    out = redact(data)
    assert out["user"]["otp"] == REDACTED
    assert "+201012345678" not in json.dumps(out)
    assert out["items"] == [REDACTED, REDACTED]


def _emit(level: int, msg: str, *args: object, **extra: object) -> dict[str, object]:
    stream = io.StringIO()
    logger = logging.getLogger("test.redaction")
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter("civic"))
    logger.addHandler(handler)
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    try:
        logger.log(level, msg, *args, extra=extra)
    finally:
        logger.removeHandler(handler)
    lines = stream.getvalue().splitlines()
    assert len(lines) == 1, "exactly one JSON object per line"
    return json.loads(lines[0])


def test_json_line_has_required_fields_and_extras() -> None:
    set_trace_id("trace-abc")
    try:
        rec = _emit(logging.INFO, "ticket queued", receipt_id="r-1")
    finally:
        set_trace_id(None)
    assert rec["level"] == "INFO"
    assert rec["service"] == "civic"
    assert rec["trace_id"] == "trace-abc"
    assert rec["msg"] == "ticket queued"
    assert rec["receipt_id"] == "r-1"
    assert str(rec["ts"]).endswith("Z")


def test_formatter_redacts_message_args_and_extras() -> None:
    rec = _emit(
        logging.INFO,
        "OTP for %s: %s",
        "+201012345678",
        "123456",
        otp="123456",
        headers={"Authorization": f"Bearer {JWT}"},
        url=PRESIGNED,
    )
    line = json.dumps(rec)
    for leaked in ("+201012345678", "eyJ", "X-Amz-Signature", "abcdef0123456789"):
        assert leaked not in line, line
    assert rec["otp"] == REDACTED


def test_traceback_is_redacted() -> None:
    try:
        raise ValueError("bad phone +201012345678")
    except ValueError:
        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        handler.setFormatter(JsonFormatter("civic"))
        logger = logging.getLogger("test.tb")
        logger.addHandler(handler)
        logger.propagate = False
        logger.exception("failed")
        logger.removeHandler(handler)
    rec = json.loads(stream.getvalue())
    assert "ValueError" in rec["exc"]
    assert "+201012345678" not in stream.getvalue()


@pytest.fixture
def restore_root_logging() -> Iterator[None]:
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    yield
    root.handlers[:] = handlers
    root.setLevel(level)


@pytest.mark.usefixtures("restore_root_logging")
def test_configure_logging_takes_over_uvicorn_access_log() -> None:
    stream = io.StringIO()
    configure_logging("civic", "INFO", stream=stream)
    configure_logging("civic", "INFO", stream=stream)  # idempotent: still one handler
    logging.getLogger("uvicorn.access").info(
        '%s - "%s %s HTTP/%s" %d',
        "127.0.0.1:5000",
        "GET",
        "/media/x.jpg?" + PRESIGNED.split("?")[1],
        "1.1",
        200,
    )
    lines = stream.getvalue().splitlines()
    assert len(lines) == 1
    assert "X-Amz-Signature" not in lines[0]
    assert json.loads(lines[0])["service"] == "civic"


# ---------------------------------------------------------------- P3-01 R11: path-only access lines
def _access(stream: io.StringIO, target: str) -> dict[str, object]:
    logging.getLogger("uvicorn.access").info(
        '%s - "%s %s HTTP/%s" %d', "127.0.0.1:5000", "GET", target, "1.1", 200
    )
    line: dict[str, object] = json.loads(stream.getvalue().splitlines()[-1])
    return line


@pytest.mark.usefixtures("restore_root_logging")
def test_access_lines_carry_the_path_only() -> None:
    stream = io.StringIO()
    configure_logging("civic", "INFO", stream=stream)
    configure_logging("civic", "INFO", stream=stream)  # the filter is installed once
    access = logging.getLogger("uvicorn.access")
    assert sum(isinstance(f, PathOnlyAccessFilter) for f in access.filters) == 1

    line = _access(stream, "/api/civic/tickets/nearby?lat=30.0444&lng=31.2357&category_id=1")
    assert line["msg"] == '127.0.0.1:5000 - "GET /api/civic/tickets/nearby HTTP/1.1" 200'
    for leaked in ("30.0444", "31.2357", "lat=", "category_id"):
        assert leaked not in json.dumps(line)

    line = _access(stream, "/api/identity/address/lookup?lat=30.05&lng=31.24#frag")
    assert "30.05" not in str(line["msg"])
    assert str(line["msg"]).endswith('"GET /api/identity/address/lookup HTTP/1.1" 200')

    line = _access(stream, "/healthz")
    assert line["msg"] == '127.0.0.1:5000 - "GET /healthz HTTP/1.1" 200'


def test_path_only_filter_ignores_other_records() -> None:
    record = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, "plain %s", ("x?y",), None)
    assert PathOnlyAccessFilter().filter(record)
    assert record.args == ("x?y",)  # not an access line shape: untouched
    assert strip_query("/a/b?c=1") == "/a/b"
