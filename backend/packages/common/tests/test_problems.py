"""RFC 9457 problem+json handling (task R2 / R8)."""

from __future__ import annotations

from typing import Annotated

import pytest
from fastapi import APIRouter, FastAPI, Path
from fastapi.testclient import TestClient

from citypulse_common.problems import (
    PROBLEM_MEDIA_TYPE,
    Problem,
    ProblemException,
    field_path,
    install_problem_handlers,
    problem_responses,
    problem_type,
)


def test_problem_type_uri_is_kebab_case() -> None:
    assert problem_type("OUTSIDE_GEOFENCE") == "https://citypulse.local/problems/outside-geofence"


def test_problem_exception_returns_problem_json_with_extensions(client: TestClient) -> None:
    resp = client.get("/problem", headers={"X-Request-ID": "trace-409"})
    assert resp.status_code == 409
    assert resp.headers["content-type"] == PROBLEM_MEDIA_TYPE
    assert resp.json() == {
        "type": "https://citypulse.local/problems/active-work-order-exists",
        "title": "Ticket already has an active work order",
        "status": 409,
        "instance": "/problem",
        "code": "ACTIVE_WORK_ORDER_EXISTS",
        "trace_id": "trace-409",
        "retryable": False,
        "current_status": "ASSIGNED",
    }


def test_validation_error_is_422_with_field_errors_and_no_input_echo(client: TestClient) -> None:
    resp = client.post("/items", json={"name": "+201012345678", "quantity": "many"})
    assert resp.status_code == 422
    assert resp.headers["content-type"] == PROBLEM_MEDIA_TYPE
    body = resp.json()
    assert body["code"] == "VALIDATION_FAILED"
    assert body["type"] == "https://citypulse.local/problems/validation-failed"
    assert body["retryable"] is False
    assert body["errors"] == [
        {"field": "quantity", "code": "int_parsing", "message": body["errors"][0]["message"]}
    ]
    assert "+201012345678" not in resp.text
    assert isinstance(body["detail"], str)


def test_unknown_route_is_404_problem(client: TestClient) -> None:
    resp = client.get("/does-not-exist")
    assert resp.status_code == 404
    assert resp.headers["content-type"] == PROBLEM_MEDIA_TYPE
    assert resp.json()["code"] == "NOT_FOUND"


def test_wrong_method_is_405_problem(client: TestClient) -> None:
    resp = client.delete("/problem")
    assert resp.status_code == 405
    assert resp.json()["code"] == "METHOD_NOT_ALLOWED"
    assert "allow" in resp.headers


def test_http_exception_keeps_headers_and_marks_503_retryable(client: TestClient) -> None:
    resp = client.get("/http-error")
    assert resp.status_code == 503
    assert resp.headers["retry-after"] == "5"
    body = resp.json()
    assert body["code"] == "HTTP_ERROR"
    assert body["detail"] == "Redis unavailable"
    assert body["retryable"] is True


def test_unhandled_exception_is_500_without_internals(client: TestClient) -> None:
    resp = client.get("/boom", headers={"X-Request-ID": "trace-500"})
    assert resp.status_code == 500
    assert resp.headers["content-type"] == PROBLEM_MEDIA_TYPE
    assert resp.headers["x-trace-id"] == "trace-500"
    body = resp.json()
    assert body["code"] == "INTERNAL_ERROR"
    assert body["trace_id"] == "trace-500"
    assert "hunter2" not in resp.text
    assert "Traceback" not in resp.text
    assert "RuntimeError" not in resp.text


def _secret_path_app() -> TestClient:
    app = FastAPI()
    install_problem_handlers(app)
    router = APIRouter()

    @router.delete("/me/devices/{fcm_token}")
    async def forget(fcm_token: Annotated[str, Path(max_length=20)], mode: str = "") -> None:
        if mode == "boom":
            raise RuntimeError("down")
        raise ProblemException(code="NOT_FOUND", status=404)

    @router.get("/tickets/{ticket_id}")
    async def ticket(ticket_id: str) -> None:
        raise ProblemException(code="TICKET_NOT_FOUND", status=404)

    app.include_router(router, prefix="/api/identity")
    return TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize(
    ("token", "query", "status"),
    [("device-secret", "", 404), ("device-secret", "?mode=boom", 500), ("x" * 40, "", 422)],
    ids=["problem-exception", "unhandled-500", "validation-422"],
)
def test_instance_hides_a_secret_path_parameter(token: str, query: str, status: int) -> None:
    resp = _secret_path_app().delete(f"/api/identity/me/devices/{token}{query}")
    assert resp.status_code == status
    assert resp.json()["instance"] == "/api/identity/me/devices/{fcm_token}"
    assert token not in resp.text


def test_instance_keeps_the_real_path_of_other_routes() -> None:
    client = _secret_path_app()
    assert client.get("/api/identity/tickets/42").json()["instance"] == "/api/identity/tickets/42"
    assert client.get("/api/identity/nope").json()["instance"] == "/api/identity/nope"


def test_instance_hides_the_token_when_the_method_is_wrong() -> None:
    """405 is raised by the router before it enters the route, so no route is in the scope."""
    resp = _secret_path_app().get("/api/identity/me/devices/device-secret")
    assert resp.status_code == 405
    assert "device-secret" not in resp.text


def test_extension_cannot_overwrite_reserved_member() -> None:
    with pytest.raises(ValueError, match="reserved"):
        ProblemException(code="X", status=400, trace_id="spoofed")


def test_problem_responses_document_problem_schema() -> None:
    responses = problem_responses(401, 422)
    assert set(responses) == {401, 422}
    assert responses[422]["model"] is Problem
    assert PROBLEM_MEDIA_TYPE in responses[422]["content"]


@pytest.mark.parametrize(
    ("loc", "field"),
    [
        (("body", "quantity"), "quantity"),
        (("body", "home", "lat"), "home.lat"),
        (("body", "items", 0, "name"), "items.0.name"),
        (("query", "lat"), "lat"),
        (("path", "user_id"), "user_id"),
        (("header", "idempotency-key"), "idempotency-key"),
        (("body",), "body"),  # the whole body is missing or not an object
        (("password",), "password"),  # already bare
    ],
)
def test_field_path_drops_the_location_prefix(loc: tuple[object, ...], field: str) -> None:
    assert field_path(loc) == field
