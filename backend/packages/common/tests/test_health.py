from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from citypulse_common.health import make_health_router


def test_healthz_reports_service_and_version() -> None:
    app = FastAPI()
    app.include_router(make_health_router("demo", "1.2.3"))
    resp = TestClient(app).get("/healthz")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "service": "demo", "version": "1.2.3"}
    assert "/healthz" not in app.openapi()["paths"]
