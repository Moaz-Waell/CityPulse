"""P3-01 R12b / QA 5.3: the civic flows log no coordinates, presigned URL, token or media key."""

from __future__ import annotations

import io
import logging
from collections.abc import Iterator
from typing import Any
from uuid import uuid4

import pytest

from citypulse_common.logging import configure_logging
from civic.main import API_PREFIX

LAT, LNG = "30.0444", "31.2357"


@pytest.fixture
def log_lines() -> Iterator[io.StringIO]:
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    stream = io.StringIO()
    configure_logging("civic", "DEBUG", stream=stream)
    # The test's own HTTP client logs its request lines (with the query string): that is the
    # caller, not the service, so it is silenced. The service makes no outgoing HTTP calls here.
    quiet = {name: logging.getLogger(name).level for name in ("httpx", "httpcore")}
    for name in quiet:
        logging.getLogger(name).setLevel(logging.WARNING)
    for noisy in ("asyncio", "botocore", "boto3", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.INFO)
    yield stream
    for name, old in quiet.items():
        logging.getLogger(name).setLevel(old)
    root.handlers[:] = handlers
    root.setLevel(level)


async def test_flows_leak_nothing_into_logs(
    world: Any, log_lines: io.StringIO, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    sub = uuid4()
    token = world.token(sub=sub)
    auth = {"Authorization": f"Bearer {token}"}

    # upload URLs -> report -> replay -> nearby -> receipt -> detail -> errors
    resp = await world.client.post(
        f"{API_PREFIX}/media/upload-urls", json={"media_type": "INITIAL", "count": 2}, headers=auth
    )
    items = resp.json()["items"]
    keys = [i["key"] for i in items]
    body = {
        "category_id": 1,
        "location": {"lat": float(LAT), "lng": float(LNG)},
        "media_keys": keys,
    }
    headers = {**auth, "Idempotency-Key": str(uuid4())}
    queued = await world.client.post(f"{API_PREFIX}/tickets", json=body, headers=headers)
    assert queued.status_code == 202
    assert (
        await world.client.post(f"{API_PREFIX}/tickets", json=body, headers=headers)
    ).status_code == 202
    ticket = await world.ticket(sub, distance_m=5)
    photo_key = await world.photo(ticket, sub)
    params = {"lat": LAT, "lng": LNG, "category_id": 1}
    near = await world.client.get(f"{API_PREFIX}/tickets/nearby", params=params, headers=auth)
    assert near.json()["match"]["photo_url"]
    await world.client.get(f"{API_PREFIX}/receipts/{queued.json()['receipt_id']}", headers=auth)
    detail = await world.client.get(f"{API_PREFIX}/tickets/{ticket}", headers=auth)
    assert detail.status_code == 200
    other = {**body, "media_keys": [f"uploads/{uuid4()}/{uuid4()}.jpg"]}
    await world.client.post(
        f"{API_PREFIX}/tickets", json=other, headers={**auth, "Idempotency-Key": str(uuid4())}
    )
    # an uvicorn access line of the nearby call, as uvicorn would write it
    logging.getLogger("uvicorn.access").info(
        '%s - "%s %s HTTP/%s" %d', "10.0.0.7:5000", "GET",
        f"/api/civic/tickets/nearby?lat={LAT}&lng={LNG}&category_id=1", "1.1", 200,
    )  # fmt: skip

    written = log_lines.getvalue()
    raw = "\n".join(f"{r.getMessage()} {r.__dict__}" for r in caplog.records)
    assert "ticket submission queued" in written
    assert "ticket submission replayed" in written
    for text in (written, raw):
        for secret in (
            LAT,
            LNG,
            token,
            "X-Amz-Signature",
            *keys,
            photo_key,
            items[0]["url"],
            near.json()["match"]["photo_url"],
            "+201000000009",
        ):
            assert secret not in text, secret
    assert "/api/civic/tickets/nearby HTTP/1.1" in written  # path kept, query dropped
