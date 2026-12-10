"""PII-safe JSON logging (CLAUDE.md §1 rule 5, QA 5.3).

One JSON object per line on stdout: ``ts``, ``level``, ``service``, ``trace_id``, ``msg`` plus any
``extra=`` fields (and ``exc`` for tracebacks). Before a line is written, :func:`redact` masks:

* Egyptian phone numbers (``+20…``, ``0020…``, ``01…``),
* 14-digit National IDs,
* JWTs (``eyJ…``) and ``Authorization`` / ``Bearer`` values,
* presigned URL query strings (anything carrying ``X-Amz-*``),
* values under keys named ``otp``, ``code``, ``password``, ``token``, ``sdp``, ``candidate``
  (also ``*_token`` / ``*_password``), whether in ``extra`` dicts or ``key=value`` text.

The masking runs on the message, on every extra value and once more on the serialized line, so
tracebacks and uvicorn access lines are covered too. ``configure_logging`` also takes over the
``uvicorn`` loggers, whose default format would otherwise bypass it, and makes uvicorn access
lines carry the **path only**: the query string is dropped (P3-01 R11), so the ``lat``/``lng`` of
``/address/lookup`` and ``/tickets/nearby`` never reach a log.

``botocore`` and ``boto3`` are pinned at ``WARNING`` whatever ``LOG_LEVEL`` is (P4-06 R8): at
``DEBUG`` they would print every presign canonical request (``X-Amz-*``), headers and credentials
scope.

Exception: the dev ``ConsoleSmsSender`` prints the OTP on purpose when ``APP_ENV=local``
(CLAUDE.md §9); it must write through its own explicit channel, not through this formatter.
"""

from __future__ import annotations

import json
import logging
import re
import sys
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any, TextIO

from citypulse_common.tracing import get_trace_id

REDACTED = "[REDACTED]"

SENSITIVE_KEYS = frozenset(
    {"otp", "code", "password", "token", "sdp", "candidate", "authorization"}
)
_SENSITIVE_SUFFIXES = ("_token", "_password", "_otp", "_secret")

_KEY_ALT = "|".join(sorted(SENSITIVE_KEYS | {r"\w+_token", r"\w+_password"}, key=len, reverse=True))

# (pattern, replacement) — applied in this order.
_TEXT_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    # Presigned URLs: drop the whole query string once it carries X-Amz-* parameters.
    (re.compile(r"\?[^\s\"'<>]*X-Amz-[^\s\"'<>]*", re.IGNORECASE), "?" + REDACTED),
    # Any stray X-Amz-<Name>=value pair (e.g. a query without the leading '?').
    (re.compile(r"(X-Amz-[A-Za-z-]+=)[^&\s\"'<>]*", re.IGNORECASE), r"\1" + REDACTED),
    # Authorization header values (with or without the Bearer scheme).
    (
        re.compile(r"(authorization[\"']?\s*[:=]\s*[\"']?)(?:bearer\s+)?[^\s\"',;}]+", re.I),
        r"\1" + REDACTED,
    ),
    (re.compile(r"(\bbearer\s+)[A-Za-z0-9._~+/=-]+", re.IGNORECASE), r"\1" + REDACTED),
    # JWT / JWS (header always starts with base64url('{"') = 'eyJ').
    (re.compile(r"\beyJ[A-Za-z0-9_-]{5,}(?:\.[A-Za-z0-9_-]*){0,2}"), REDACTED),
    # Sensitive JSON members and key=value / key: value pairs in free text.
    (
        re.compile(rf"(\"(?:{_KEY_ALT})\"\s*:\s*)(\"(?:[^\"\\]|\\.)*\"|[^,}}\s]+)", re.I),
        r"\1" + f'"{REDACTED}"',
    ),
    (
        re.compile(rf"(\b(?:{_KEY_ALT})\b\s*[=:]\s*)(?![\"{{\[])[^\s,;&}}]+", re.IGNORECASE),
        r"\1" + REDACTED,
    ),
    # Egyptian National ID: exactly 14 digits.
    # Letter/digit boundaries so hex ids (trace ids, UUIDs) are not touched.
    (re.compile(r"(?<![A-Za-z0-9])\d{14}(?![A-Za-z0-9])"), REDACTED),
    # Egyptian mobile numbers: +20 / 0020 / 0 prefix, then 1[0125] and 8 digits.
    (
        re.compile(r"(?<![\w+])(?:(?:\+|00)20[\s-]?|0)1[0125](?:[\s-]?\d){8}(?![A-Za-z0-9])"),
        REDACTED,
    ),
)


def _is_sensitive_key(key: str) -> bool:
    k = key.lower()
    return k in SENSITIVE_KEYS or k.endswith(_SENSITIVE_SUFFIXES)


def redact_text(text: str) -> str:
    """Mask every PII / secret pattern in a string."""
    for pattern, replacement in _TEXT_RULES:
        text = pattern.sub(replacement, text)
    return text


def redact(value: Any) -> Any:
    """Recursively mask PII / secrets in strings, mappings and sequences."""
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, Mapping):
        return {
            str(k): (REDACTED if _is_sensitive_key(str(k)) else redact(v)) for k, v in value.items()
        }
    if isinstance(value, list | tuple | set | frozenset):
        return [redact(v) for v in value]
    if isinstance(value, bytes):
        return REDACTED
    if value is None or isinstance(value, bool | int | float):
        # Integers can be PII too (e.g. a phone stored as int): check their text form.
        if isinstance(value, int) and not isinstance(value, bool):
            text = str(value)
            return REDACTED if redact_text(text) != text else value
        return value
    return redact_text(str(value))


# Attributes every LogRecord has; anything else came from ``extra=``.
_STANDARD_ATTRS = frozenset(
    vars(logging.LogRecord("", 0, "", 0, "", (), None)).keys() | {"message", "asctime", "taskName"}
)


class JsonFormatter(logging.Formatter):
    """Format records as one redacted JSON object per line."""

    def __init__(self, service: str) -> None:
        super().__init__()
        self.service = service

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, tz=UTC)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z"),
            "level": record.levelname,
            "service": self.service,
            "trace_id": getattr(record, "trace_id", None) or get_trace_id(),
            "msg": redact_text(record.getMessage()),
            "logger": record.name,
        }
        for key, value in vars(record).items():
            if key in _STANDARD_ATTRS or key in payload or key.startswith("_"):
                continue
            payload[key] = REDACTED if _is_sensitive_key(key) else redact(value)
        if record.exc_info:
            payload["exc"] = redact_text(self.formatException(record.exc_info))
        line = json.dumps(payload, ensure_ascii=False, default=str)
        # Final pass over the serialized line: catches anything a nested repr let through.
        return redact_text(line)


_HANDLER_MARK = "_citypulse_handler"
_UVICORN_LOGGERS = ("uvicorn", "uvicorn.error", "uvicorn.access")
#: Third-party loggers kept at WARNING at any service log level (presign canonical requests).
QUIET_LOGGERS = ("botocore", "boto3")
ACCESS_LOGGER = "uvicorn.access"
#: Position of the request target in uvicorn's access record args
#: ``(client_addr, method, full_path, http_version, status_code)``.
_ACCESS_PATH_ARG = 2


def strip_query(target: str) -> str:
    """``/api/civic/tickets/nearby?lat=30.1&lng=31.2`` → ``/api/civic/tickets/nearby``."""
    return target.split("?", 1)[0].split("#", 1)[0]


class PathOnlyAccessFilter(logging.Filter):
    """Drops the query string from uvicorn access lines (path only, every service)."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) > _ACCESS_PATH_ARG:
            target = args[_ACCESS_PATH_ARG]
            if isinstance(target, str) and ("?" in target or "#" in target):
                record.args = (
                    *args[:_ACCESS_PATH_ARG],
                    strip_query(target),
                    *args[_ACCESS_PATH_ARG + 1 :],
                )
        return True


def install_path_only_access_log() -> None:
    """Add :class:`PathOnlyAccessFilter` to ``uvicorn.access`` once (idempotent)."""
    access = logging.getLogger(ACCESS_LOGGER)
    if not any(isinstance(f, PathOnlyAccessFilter) for f in access.filters):
        access.addFilter(PathOnlyAccessFilter())


def configure_logging(
    service: str, level: str | int = "INFO", stream: TextIO | None = None
) -> None:
    """Route all logging (root + uvicorn) through one redacting JSON handler on stdout.

    Safe to call more than once: it replaces the handler it installed earlier.
    """
    handler = logging.StreamHandler(stream or sys.stdout)
    handler.setFormatter(JsonFormatter(service))
    setattr(handler, _HANDLER_MARK, True)

    root = logging.getLogger()
    for existing in list(root.handlers):
        if getattr(existing, _HANDLER_MARK, False):
            root.removeHandler(existing)
    root.addHandler(handler)
    root.setLevel(level)

    for name in _UVICORN_LOGGERS:
        uv_logger = logging.getLogger(name)
        uv_logger.handlers.clear()
        uv_logger.propagate = True
    for name in QUIET_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)
    install_path_only_access_log()


__all__ = [
    "ACCESS_LOGGER",
    "QUIET_LOGGERS",
    "REDACTED",
    "SENSITIVE_KEYS",
    "JsonFormatter",
    "PathOnlyAccessFilter",
    "configure_logging",
    "install_path_only_access_log",
    "redact",
    "redact_text",
    "strip_query",
]
