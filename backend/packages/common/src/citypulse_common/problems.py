"""RFC 9457 problem details for every CityPulse HTTP error (D6-4, SAD §4.7, CLAUDE.md §5).

Body = RFC 9457 members (``type``, ``title``, ``status``, ``detail``, ``instance``) plus CityPulse's
``code``, ``trace_id`` and ``retryable``, plus any extension members (e.g. ``distance_m``).
Media type ``application/problem+json``. No body ever carries a stack trace, SQL, token or PII.

Usage in a controller::

    raise ProblemException(code="OUTSIDE_GEOFENCE", status=422,
                           title="Photo taken outside the work site", detail="…", distance_m=63.4)

and once per app: ``install_problem_handlers(app)``.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from citypulse_common.tracing import (
    TRACE_ID_HEADER,
    get_trace_id,
    new_trace_id,
    trace_id_from_scope,
)

logger = logging.getLogger("citypulse.problems")

PROBLEM_MEDIA_TYPE = "application/problem+json"
PROBLEM_TYPE_BASE = "https://citypulse.local/problems/"

# Shared codes (SAD §4.7 and Table 4.10 "Shared" row).
VALIDATION_FAILED = "VALIDATION_FAILED"
INTERNAL_ERROR = "INTERNAL_ERROR"
# Generic HTTP codes for framework-level errors that have no SAD code (proposed in P0-02 report).
NOT_FOUND = "NOT_FOUND"
METHOD_NOT_ALLOWED = "METHOD_NOT_ALLOWED"
HTTP_ERROR = "HTTP_ERROR"

_HTTP_STATUS_CODES: dict[int, str] = {404: NOT_FOUND, 405: METHOD_NOT_ALLOWED}
_RETRYABLE_STATUSES = frozenset({502, 503, 504})

# Members that extension kwargs may not overwrite.
_RESERVED = frozenset(
    {"type", "title", "status", "detail", "instance", "code", "trace_id", "retryable"}
)


#: Path parameters that are secrets: ``instance`` shows ``{name}`` instead of the value (P6-04 R6).
SECRET_PATH_PARAMS = frozenset({"fcm_token"})


def problem_type(code: str) -> str:
    """``OUTSIDE_GEOFENCE`` → ``https://citypulse.local/problems/outside-geofence``."""
    return PROBLEM_TYPE_BASE + code.strip().lower().replace("_", "-")


def _status_title(status: int) -> str:
    try:
        return HTTPStatus(status).phrase
    except ValueError:
        return "Error"


class FieldError(BaseModel):
    """One entry of ``errors`` on a 422 validation problem."""

    field: str
    code: str
    message: str


class Problem(BaseModel):
    """RFC 9457 problem details + CityPulse members. Extra members are allowed."""

    model_config = ConfigDict(extra="allow")

    type: str = Field(description="URI identifying the problem type")
    title: str
    status: int
    detail: str | None = None
    instance: str | None = None
    code: str = Field(description="Stable machine-readable error code (SAD Tables 4.10-4.11)")
    trace_id: str
    retryable: bool = False
    errors: list[FieldError] | None = None

    def to_body(self) -> dict[str, Any]:
        """Serialize, dropping unset optional members."""
        return self.model_dump(mode="json", exclude_none=True)


class ProblemException(Exception):  # noqa: N818 - name fixed by the task contract
    """Raise from any layer above the domain to return a problem+json response."""

    def __init__(
        self,
        *,
        code: str,
        status: int,
        title: str | None = None,
        detail: str | None = None,
        retryable: bool = False,
        headers: Mapping[str, str] | None = None,
        **extensions: Any,
    ) -> None:
        clash = _RESERVED.intersection(extensions)
        if clash:
            raise ValueError(f"extension members clash with reserved names: {sorted(clash)}")
        super().__init__(detail or title or code)
        self.code = code
        self.status = status
        self.title = title or _status_title(status)
        self.detail = detail
        self.retryable = retryable
        self.headers = dict(headers or {})
        self.extensions = extensions


def _instance(request: Request) -> str:
    """The request path, with the value of every secret path parameter replaced by its template
    name: ``/api/identity/me/devices/{fcm_token}``. Every other route keeps its real path."""
    secrets = {
        str(value): f"{{{name}}}"
        for name, value in request.scope.get("path_params", {}).items()
        if name in SECRET_PATH_PARAMS
    }
    path = request.url.path
    if not secrets:
        return path
    return "/".join(secrets.get(segment, segment) for segment in path.split("/"))


def problem_response(
    request: Request,
    *,
    code: str,
    status: int,
    title: str | None = None,
    detail: str | None = None,
    retryable: bool = False,
    headers: Mapping[str, str] | None = None,
    errors: list[FieldError] | None = None,
    **extensions: Any,
) -> JSONResponse:
    """Build an ``application/problem+json`` response for ``request``."""
    trace_id = trace_id_from_scope(request.scope) or get_trace_id() or new_trace_id()
    problem = Problem(
        type=problem_type(code),
        title=title or _status_title(status),
        status=status,
        detail=detail,
        instance=_instance(request),
        code=code,
        trace_id=trace_id,
        retryable=retryable,
        errors=errors,
        **extensions,
    )
    response_headers = dict(headers or {})
    # The 500 handler runs outside TraceMiddleware, so always set the header here too.
    response_headers.setdefault(TRACE_ID_HEADER, trace_id)
    return JSONResponse(
        problem.to_body(),
        status_code=status,
        media_type=PROBLEM_MEDIA_TYPE,
        headers=response_headers,
    )


async def _handle_problem(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, ProblemException):  # pragma: no cover - registration guarantees the type
        raise exc
    return problem_response(
        request,
        code=exc.code,
        status=exc.status,
        title=exc.title,
        detail=exc.detail,
        retryable=exc.retryable,
        headers=exc.headers,
        **exc.extensions,
    )


#: Request locations FastAPI puts first in a validation error's ``loc`` (dropped from ``field``).
_LOCATIONS = frozenset({"body", "query", "path", "header", "cookie"})


def field_path(loc: Sequence[Any]) -> str:
    """``("body", "home", "lat")`` → ``"home.lat"``; ``("query", "lat")`` → ``"lat"``.

    Bare field path, nested parts joined with ``.`` (decided in the P2-01 architect review).
    When the location itself is the error (e.g. a missing JSON body, ``("body",)``), it is kept.
    """
    parts = [str(part) for part in loc]
    if len(parts) > 1 and parts[0] in _LOCATIONS:
        parts = parts[1:]
    return ".".join(parts)


async def _handle_validation(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(
        exc, RequestValidationError
    ):  # pragma: no cover - registration guarantees the type
        raise exc
    errors = [
        FieldError(
            field=field_path(err.get("loc", ())),
            code=str(err.get("type", "invalid")),
            message=str(err.get("msg", "Invalid value")),
        )
        for err in exc.errors()
    ]
    # Never echo the rejected input back: it may contain personal data.
    return problem_response(
        request,
        code=VALIDATION_FAILED,
        status=422,
        title="Request validation failed",
        detail="One or more fields are invalid.",
        errors=errors,
    )


async def _handle_http(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(
        exc, StarletteHTTPException
    ):  # pragma: no cover - registration guarantees the type
        raise exc
    status = exc.status_code
    title = _status_title(status)
    detail = exc.detail if isinstance(exc.detail, str) and exc.detail != title else None
    return problem_response(
        request,
        code=_HTTP_STATUS_CODES.get(status, HTTP_ERROR),
        status=status,
        title=title,
        detail=detail,
        retryable=status in _RETRYABLE_STATUSES,
        headers=exc.headers,
    )


async def _handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
    logger.error(
        "unhandled exception",
        exc_info=(type(exc), exc, exc.__traceback__),
        extra={"path": request.url.path, "method": request.method},
    )
    return problem_response(
        request,
        code=INTERNAL_ERROR,
        status=500,
        title="Internal server error",
        detail="An unexpected error occurred.",
    )


def install_problem_handlers(app: FastAPI) -> None:
    """Register problem+json handlers for every error path of ``app``."""
    app.add_exception_handler(ProblemException, _handle_problem)
    app.add_exception_handler(RequestValidationError, _handle_validation)
    app.add_exception_handler(StarletteHTTPException, _handle_http)
    app.add_exception_handler(Exception, _handle_unexpected)


def problem_responses(*statuses: int) -> dict[int | str, dict[str, Any]]:
    """OpenAPI ``responses=`` entries documenting problem+json errors for a route."""
    return {
        status: {
            "model": Problem,
            "description": _status_title(status),
            "content": {PROBLEM_MEDIA_TYPE: {}},
        }
        for status in statuses
    }
