"""P6-01 R11 (unit): analytics windows, bbox parsing and service mapping (§21.2)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest

from civic.domain.access import SERVICE_UNAVAILABLE, InvalidInputError, UnavailableError
from civic.domain.analytics import (
    AnalyticsService,
    AnalyticsUnavailableError,
    BBox,
    CrewRatings,
    GroupBy,
    HeatCell,
    ResponseTimes,
    Window,
    parse_bbox,
    parse_window,
)

NOW = datetime(2026, 12, 12, 10, 0, tzinfo=UTC)


def test_window_defaults_to_last_30_days() -> None:
    assert parse_window(None, None, NOW) == Window(NOW - timedelta(days=30), NOW)
    end = NOW - timedelta(days=1)
    assert parse_window(None, end, NOW) == Window(end - timedelta(days=30), end)


def test_window_accepts_offsets() -> None:
    cairo = timezone(timedelta(hours=2))
    start = datetime(2026, 12, 1, tzinfo=cairo)
    assert parse_window(start, None, NOW).start == start


@pytest.mark.parametrize(
    ("start", "end", "field"),
    [
        (datetime(2026, 12, 1), None, "from"),  # naive
        (None, datetime(2026, 12, 1), "to"),  # naive
        (NOW, NOW, "from"),  # from = to
        (NOW, NOW - timedelta(seconds=1), "from"),
        (NOW - timedelta(days=90, seconds=1), NOW, "from"),
    ],
)
def test_window_rules(start: datetime | None, end: datetime | None, field: str) -> None:
    with pytest.raises(InvalidInputError) as err:
        parse_window(start, end, NOW)
    assert err.value.field == field


def test_window_of_exactly_90_days() -> None:
    assert parse_window(NOW - timedelta(days=90), NOW, NOW).end == NOW


def test_bbox() -> None:
    assert parse_bbox(None) is None
    assert parse_bbox("31.2, 30.0,31.3,30.1") == BBox(31.2, 30.0, 31.3, 30.1)


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "1,2,3",
        "1,2,3,4,5",
        "a,b,c,d",
        "31.3,30,31.2,30.1",
        "0,1,1,0",
        "-181,0,1,1",
        "0,-91,1,1",
        "nan,0,1,1",
        "0,0,inf,1",
    ],
)
def test_bbox_rejected(raw: str) -> None:
    with pytest.raises(InvalidInputError) as err:
        parse_bbox(raw)
    assert err.value.field == "bbox"


class FakeReader:
    def __init__(self, cells: int = 3, fail: bool = False) -> None:
        self.cells = cells
        self.fail = fail
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def _maybe_fail(self) -> None:
        if self.fail:
            raise AnalyticsUnavailableError("timeout")

    async def heatmap_view(self, **kw: Any) -> list[HeatCell]:
        self.calls.append(("view", kw))
        self._maybe_fail()
        return [
            HeatCell(31.1234567, 30.0444449, None, 9 - i)
            for i in range(min(self.cells, kw["limit"]))
        ]

    async def heatmap_live(self, **kw: Any) -> list[HeatCell]:
        self.calls.append(("live", kw))
        self._maybe_fail()
        return []

    async def response_times(self, **kw: Any) -> ResponseTimes:
        self.calls.append(("times", kw))
        self._maybe_fail()
        return ResponseTimes(rows=[], overall=None)

    async def crew_ratings(self, **kw: Any) -> CrewRatings:
        self.calls.append(("ratings", kw))
        self._maybe_fail()
        return CrewRatings(rows=[], overall=None)


async def test_heatmap_source_and_truncation() -> None:
    reader = FakeReader(cells=3)
    service = AnalyticsService(reader, clock=lambda: NOW, max_features=2)
    result = await service.heatmap(category_id=None, start=None, end=None, bbox=None)
    assert result.source == "view"
    assert result.truncated is True
    assert len(result.cells) == 2
    assert reader.calls[0][1]["limit"] == 3  # limit + 1 tells "truncated"
    assert (result.cells[0].lng, result.cells[0].lat) == (31.123457, 30.044445)

    reader = FakeReader(cells=2)
    service = AnalyticsService(reader, clock=lambda: NOW, max_features=2)
    assert (
        await service.heatmap(category_id=1, start=None, end=None, bbox=None)
    ).truncated is False

    live = await service.heatmap(category_id=None, start=None, end=NOW, bbox="0,0,1,1")
    assert live.source == "live"
    assert reader.calls[-1][1]["window"] == Window(NOW - timedelta(days=30), NOW)
    assert reader.calls[-1][1]["bbox"] == BBox(0, 0, 1, 1)


async def test_validation_runs_before_the_database() -> None:
    reader = FakeReader()
    service = AnalyticsService(reader, clock=lambda: NOW)
    with pytest.raises(InvalidInputError):
        await service.heatmap(category_id=None, start=None, end=None, bbox="1,2")
    with pytest.raises(InvalidInputError):
        await service.response_times(group_by=GroupBy.CREW, start=NOW, end=NOW)
    assert reader.calls == []


async def test_unavailable_maps_to_503() -> None:
    service = AnalyticsService(FakeReader(fail=True), clock=lambda: NOW)
    calls = [
        service.heatmap(category_id=None, start=None, end=None, bbox=None),
        service.heatmap(category_id=None, start=NOW - timedelta(days=1), end=None, bbox=None),
        service.response_times(group_by=GroupBy.CATEGORY, start=None, end=None),
        service.crew_ratings(start=None, end=None),
    ]
    for call in calls:
        with pytest.raises(UnavailableError) as err:
            await call
        assert err.value.code == SERVICE_UNAVAILABLE
