"""Emergency service skeleton (task R3, R8)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from citypulse_common.problems import ProblemException
from emergency.main import API_PREFIX, create_app

EXPECTED_TAGS = ["SOS Intake", "Lifecycle", "Call"]


@pytest.fixture
def client() -> TestClient:
    app = create_app()

    # Test-only route: never registered in the real app.
    @app.get(f"{API_PREFIX}/work-orders/{{wo_id}}/completion")
    async def geofence(wo_id: str) -> None:
        raise ProblemException(
            code="OUTSIDE_GEOFENCE",
            status=422,
            title="Photo taken outside the work site",
            detail="The completion photo was taken 63.4 m from the ticket location (limit 50 m).",
            distance_m=63.4,
        )

    return TestClient(app, raise_server_exceptions=False)


def test_healthz_is_ok(client: TestClient) -> None:
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "service": "emergency", "version": "0.1.0"}


def test_healthz_is_not_under_api_prefix(client: TestClient) -> None:
    assert client.get(f"{API_PREFIX}/healthz").status_code == 404


def test_openapi_lists_predeclared_tags(client: TestClient) -> None:
    resp = client.get("/api/emergency/openapi.json")
    assert resp.status_code == 200
    doc = resp.json()
    assert doc["openapi"].startswith("3.1")
    assert doc["info"]["title"] == "CityPulse Emergency API"
    assert [t["name"] for t in doc["tags"]] == EXPECTED_TAGS
    assert all(t["description"] for t in doc["tags"])


def test_docs_served_and_redoc_disabled(client: TestClient) -> None:
    assert client.get("/api/emergency/docs").status_code == 200
    assert client.get("/redoc").status_code == 404


def test_unknown_api_route_is_404_problem_json(client: TestClient) -> None:
    # P4-01 added GET /{id}, so a one-segment path now reaches that route (404
    # EMERGENCY_NOT_FOUND for a non-UUID id); a path no route matches keeps NOT_FOUND.
    resp = client.get("/api/emergency/nope/x/y", headers={"X-Request-ID": "req-404"})
    assert resp.status_code == 404
    assert resp.headers["content-type"] == "application/problem+json"
    assert resp.headers["x-trace-id"] == "req-404"
    assert resp.json() == {
        "type": "https://citypulse.local/problems/not-found",
        "title": "Not Found",
        "status": 404,
        "instance": "/api/emergency/nope/x/y",
        "code": "NOT_FOUND",
        "trace_id": "req-404",
        "retryable": False,
    }


def test_problem_exception_matches_claude_md_shape(client: TestClient) -> None:
    path = "/api/emergency/work-orders/7b1c/completion"
    resp = client.get(path, headers={"X-Request-ID": "4f9e2c"})
    assert resp.status_code == 422
    assert resp.headers["content-type"] == "application/problem+json"
    body = resp.json()
    assert body == {
        "type": "https://citypulse.local/problems/outside-geofence",
        "title": "Photo taken outside the work site",
        "status": 422,
        "detail": "The completion photo was taken 63.4 m from the ticket location (limit 50 m).",
        "instance": path,
        "code": "OUTSIDE_GEOFENCE",
        "trace_id": "4f9e2c",
        "retryable": False,
        "distance_m": 63.4,
    }
    # Same member order as the CLAUDE.md §5 example.
    assert list(body) == [
        "type",
        "title",
        "status",
        "detail",
        "instance",
        "code",
        "trace_id",
        "retryable",
        "distance_m",
    ]
