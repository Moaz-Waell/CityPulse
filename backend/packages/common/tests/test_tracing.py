"""Trace id round-trip (task R2 tracing / R8)."""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from citypulse_common.tracing import get_trace_id, sanitize_trace_id


def test_request_id_round_trips_to_response_header_and_handler(client: TestClient) -> None:
    resp = client.get("/trace", headers={"X-Request-ID": "gw-7f3c9a"})
    assert resp.headers["x-trace-id"] == "gw-7f3c9a"
    assert resp.json() == {"trace_id": "gw-7f3c9a"}


def test_trace_id_is_generated_when_missing(client: TestClient) -> None:
    resp = client.get("/trace")
    generated = resp.headers["x-trace-id"]
    assert re.fullmatch(r"[0-9a-f]{32}", generated)
    assert resp.json() == {"trace_id": generated}


@pytest.mark.parametrize("bad", ["", "a" * 129, "evil\nINJECTED", "x y", "<script>"])
def test_unsafe_request_id_is_replaced(bad: str) -> None:
    assert re.fullmatch(r"[0-9a-f]{32}", sanitize_trace_id(bad))


def test_trace_id_does_not_leak_outside_request(client: TestClient) -> None:
    client.get("/trace", headers={"X-Request-ID": "only-inside"})
    assert get_trace_id() is None
