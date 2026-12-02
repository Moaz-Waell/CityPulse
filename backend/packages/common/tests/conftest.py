from __future__ import annotations

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel

from citypulse_common.problems import ProblemException, install_problem_handlers
from citypulse_common.tracing import TraceMiddleware, get_trace_id


class Item(BaseModel):
    name: str
    quantity: int


def build_app() -> FastAPI:
    app = FastAPI()
    install_problem_handlers(app)
    app.add_middleware(TraceMiddleware)

    @app.get("/problem")
    async def problem() -> None:
        raise ProblemException(
            code="ACTIVE_WORK_ORDER_EXISTS",
            status=409,
            title="Ticket already has an active work order",
            current_status="ASSIGNED",
        )

    @app.post("/items")
    async def create_item(item: Item) -> Item:
        return item

    @app.get("/http-error")
    async def http_error() -> None:
        raise HTTPException(
            status_code=503, detail="Redis unavailable", headers={"Retry-After": "5"}
        )

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("secret internals: password=hunter2")

    @app.get("/trace")
    async def trace() -> dict[str, str | None]:
        return {"trace_id": get_trace_id()}

    return app


@pytest.fixture
def client() -> TestClient:
    return TestClient(build_app(), raise_server_exceptions=False)
