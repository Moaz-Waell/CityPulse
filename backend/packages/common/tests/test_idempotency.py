"""``citypulse_common.idempotency`` (P3-01 R10): canonical JSON, body hash, stored record."""

from __future__ import annotations

import hashlib

import pytest

from citypulse_common.idempotency import (
    IDEMPOTENCY_TTL_S,
    IdempotencyRecord,
    body_hash,
    canonical_json,
)


def test_canonical_json_sorts_keys_without_spaces_or_escapes() -> None:
    body = {"b": 1, "a": {"y": None, "x": [3, 2]}, "landmark_text": "قرب المترو"}
    assert canonical_json(body) == (
        '{"a":{"x":[3,2],"y":null},"b":1,"landmark_text":"قرب المترو"}'.encode()
    )


def test_body_hash_is_sha256_hex_of_the_canonical_form() -> None:
    body = {"location": {"lng": 31.2357, "lat": 30.0444}, "category_id": 1}
    expected = hashlib.sha256(b'{"category_id":1,"location":{"lat":30.0444,"lng":31.2357}}')
    assert body_hash(body) == expected.hexdigest()
    assert len(body_hash(body)) == 64


def test_key_order_does_not_change_the_hash_but_values_do() -> None:
    assert body_hash({"a": 1, "b": 2}) == body_hash({"b": 2, "a": 1})
    assert body_hash({"a": 1}) != body_hash({"a": 2})
    assert body_hash({"k": ["x", "y"]}) != body_hash({"k": ["y", "x"]})  # list order counts


def test_nan_is_rejected() -> None:
    with pytest.raises(ValueError, match="JSON compliant"):
        canonical_json({"lat": float("nan")})


def test_record_round_trip_with_the_service_field_name() -> None:
    receipt_id = "5f0c1d2e-0000-4000-8000-000000000001"
    record = IdempotencyRecord(resource_id=receipt_id, body_hash="ab" * 32)
    raw = record.dumps("receipt_id")
    assert raw == '{"receipt_id":"' + receipt_id + '","body_hash":"' + "ab" * 32 + '"}'
    assert IdempotencyRecord.loads(raw, "receipt_id") == record
    assert IdempotencyRecord.loads(raw.encode(), "receipt_id") == record
    assert IdempotencyRecord.loads(record.dumps()) == record  # default field name


@pytest.mark.parametrize("raw", ["nope", "[]", '{"receipt_id": 1, "body_hash": "x"}', "{}"])
def test_record_loads_rejects_garbage(raw: str) -> None:
    with pytest.raises(ValueError, match="idempotency record"):
        IdempotencyRecord.loads(raw, "receipt_id")


def test_ttl_is_24_hours() -> None:
    assert IDEMPOTENCY_TTL_S == 24 * 3600
