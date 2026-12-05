"""Stream envelope: SAD §4.6 field set, validation, and no payload in error text."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta, timezone

import pytest

from citypulse_common.streams import Envelope, EnvelopeError
from citypulse_common.tracing import set_trace_id

VALID = {
    "type": "civic.report.submitted",
    "v": "1",
    "producer": "civic",
    "trace_id": "7f3c9a",
    "occurred_at": "2026-11-24T19:30:07Z",
    "data": '{"receipt_id":"r-1"}',
}


def test_to_fields_has_exactly_the_sad_fields_as_strings() -> None:
    env = Envelope(
        type="kyc.submitted",
        producer="identity",
        data={"name": "سلمى", "n": 1},
        trace_id="t1",
        occurred_at=datetime(2026, 11, 24, 19, 30, 7, tzinfo=UTC),
    )
    fields = env.to_fields()
    assert list(fields) == ["type", "v", "producer", "trace_id", "occurred_at", "data"]
    assert all(isinstance(v, str) for v in fields.values())
    assert fields["v"] == "1"
    assert fields["occurred_at"] == "2026-11-24T19:30:07Z"
    assert json.loads(fields["data"]) == {"name": "سلمى", "n": 1}


def test_round_trip_keeps_unknown_extra_fields() -> None:
    env = Envelope.from_fields({**VALID, "new_field": "x"})
    assert env.extra == {"new_field": "x"}
    assert env.to_fields() == {**VALID, "new_field": "x"}


def test_accepts_bytes_from_a_non_decoding_client() -> None:
    env = Envelope.from_fields({k.encode(): v.encode() for k, v in VALID.items()})
    assert env == Envelope.from_fields(VALID)


def test_other_offsets_are_normalised_to_utc() -> None:
    cairo = timezone(timedelta(hours=2))
    env = Envelope(
        type="t", producer="civic", data={}, occurred_at=datetime(2026, 12, 5, 12, tzinfo=cairo)
    )
    assert env.to_fields()["occurred_at"] == "2026-12-05T10:00:00Z"


def test_trace_id_defaults_to_the_current_context() -> None:
    set_trace_id("req-42")
    try:
        assert Envelope(type="t", producer="civic", data={}).trace_id == "req-42"
    finally:
        set_trace_id(None)
    assert Envelope(type="t", producer="civic", data={}).trace_id  # generated outside a request


@pytest.mark.parametrize("name", list(VALID))
def test_missing_field_is_rejected(name: str) -> None:
    fields = {k: v for k, v in VALID.items() if k != name}
    with pytest.raises(EnvelopeError, match=name):
        Envelope.from_fields(fields)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("type", ""),
        ("v", "one"),
        ("v", "0"),
        ("producer", ""),
        ("trace_id", ""),
        ("occurred_at", "yesterday"),
        ("occurred_at", "2026-11-24T19:30:07"),  # no offset
        ("data", "{not json +201012345678"),
        ("data", "[1]"),
    ],
)
def test_bad_value_is_rejected_without_leaking_it(name: str, value: str) -> None:
    with pytest.raises(EnvelopeError, match=name) as err:
        Envelope.from_fields({**VALID, name: value})
    assert "+2010" not in str(err.value)
    assert err.value.__cause__ is None


@pytest.mark.parametrize("bad", [b'{"a":"\xff"}', '{"a":"\udcff"}'])
def test_invalid_utf8_is_an_envelope_error(bad: bytes | str) -> None:
    with pytest.raises(EnvelopeError, match="UTF-8"):
        Envelope.from_fields({**VALID, "data": bad})


def test_naive_datetime_cannot_be_constructed() -> None:
    with pytest.raises(EnvelopeError, match="occurred_at"):
        Envelope(type="t", producer="civic", data={}, occurred_at=datetime(2026, 1, 1))


def test_repr_never_shows_the_payload() -> None:
    env = Envelope.from_fields({**VALID, "data": '{"phone_number":"+201012345678"}', "x": "secret"})
    assert "+2010" not in repr(env)
    assert "secret" not in repr(env)
