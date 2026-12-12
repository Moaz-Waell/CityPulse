"""FR-14 manager analytics (P6-01, architecture.md §21.2): heatmap, response times, crew ratings.

Pure Python: window and bbox rules, result rows, the :class:`AnalyticsReader` port and
:class:`AnalyticsService`. The adapter runs every query with ``SET LOCAL statement_timeout =
'5s'``; a timeout or a lost database becomes :class:`AnalyticsUnavailableError` → ``503
SERVICE_UNAVAILABLE`` (``retryable: true``).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Literal, Protocol

from civic.domain.access import SERVICE_UNAVAILABLE, InvalidInputError, UnavailableError
from civic.domain.work_orders import utc_now

DEFAULT_WINDOW = timedelta(days=30)
MAX_WINDOW = timedelta(days=90)
#: Largest number of heatmap features returned (``truncated: true`` when cut).
MAX_FEATURES = 5_000
CELL_SIZE_DEG = 0.002
COORD_DECIMALS = 6
RETRY_AFTER_S = 5
#: ``civic.categories.id`` is a SMALLINT: a larger id cannot exist (never sent to PostgreSQL).
CATEGORY_ID_MAX = 32_767

HeatmapSource = Literal["view", "live"]


class GroupBy(StrEnum):
    CREW = "crew"
    CATEGORY = "category"


@dataclass(frozen=True, slots=True)
class Window:
    """Half-open ``[start, end)``, both timezone-aware."""

    start: datetime
    end: datetime


@dataclass(frozen=True, slots=True)
class BBox:
    min_lng: float
    min_lat: float
    max_lng: float
    max_lat: float


@dataclass(frozen=True, slots=True)
class HeatCell:
    lng: float
    lat: float
    category_id: int | None
    open_count: int


@dataclass(frozen=True, slots=True)
class Heatmap:
    cells: list[HeatCell]
    source: HeatmapSource
    truncated: bool


@dataclass(frozen=True, slots=True)
class TimeStats:
    p50_minutes: float
    p90_minutes: float
    count: int


@dataclass(frozen=True, slots=True)
class TimeRow:
    group: int
    p50_minutes: float
    p90_minutes: float
    count: int


@dataclass(frozen=True, slots=True)
class ResponseTimes:
    rows: list[TimeRow]
    overall: TimeStats | None


@dataclass(frozen=True, slots=True)
class RatingStats:
    avg_speed: float
    avg_quality: float
    count: int


@dataclass(frozen=True, slots=True)
class RatingRow:
    crew_id: int
    avg_speed: float
    avg_quality: float
    count: int


@dataclass(frozen=True, slots=True)
class CrewRatings:
    rows: list[RatingRow]
    overall: RatingStats | None


# ---------------------------------------------------------------- pure rules
def parse_window(start: datetime | None, end: datetime | None, now: datetime) -> Window:
    """``from`` / ``to`` with an offset or ``Z`` (naive → ``422``). Defaults: ``to`` = now,
    ``from`` = ``to`` - 30 days. ``from ≥ to`` or a window over 90 days → ``422`` (field
    ``from``)."""
    for field, value in (("from", start), ("to", end)):
        if value is not None and value.utcoffset() is None:
            raise InvalidInputError(field, "Give the time with an offset or Z (UTC).")
    end = end or now
    start = start or end - DEFAULT_WINDOW
    if start >= end:
        raise InvalidInputError("from", "`from` must be before `to`.")
    if end - start > MAX_WINDOW:
        raise InvalidInputError("from", "The period can be at most 90 days.")
    return Window(start=start, end=end)


def parse_bbox(raw: str | None) -> BBox | None:
    """``min_lng,min_lat,max_lng,max_lat`` (4 numbers, valid ranges, min < max) else ``422``."""
    if raw is None:
        return None
    parts = raw.split(",")
    try:
        values = [float(p) for p in parts]
    except ValueError:
        values = []
    if len(parts) != 4 or len(values) != 4 or not all(math.isfinite(v) for v in values):
        raise InvalidInputError("bbox", "Use bbox=min_lng,min_lat,max_lng,max_lat.")
    min_lng, min_lat, max_lng, max_lat = values
    if not (-180 <= min_lng < max_lng <= 180 and -90 <= min_lat < max_lat <= 90):
        raise InvalidInputError("bbox", "The bbox corners are out of range or not min < max.")
    return BBox(min_lng, min_lat, max_lng, max_lat)


# ---------------------------------------------------------------- port
class AnalyticsUnavailableError(Exception):
    """Statement timeout or a lost database (never carries PII)."""


class AnalyticsReader(Protocol):
    """Each method: one read transaction with ``SET LOCAL statement_timeout = '5s'``."""

    async def heatmap_view(
        self, *, category_id: int | None, bbox: BBox | None, limit: int
    ) -> list[HeatCell]:
        """``mv_defect_heatmap``, summed per cell unless ``category_id``; largest first."""
        ...

    async def heatmap_live(
        self, *, category_id: int | None, bbox: BBox | None, window: Window, limit: int
    ) -> list[HeatCell]:
        """``civic.tickets`` open now and ``created_at`` in the window; same grid as the view."""
        ...

    async def response_times(self, *, group_by: GroupBy, window: Window) -> ResponseTimes: ...

    async def crew_ratings(self, *, window: Window) -> CrewRatings: ...


# ---------------------------------------------------------------- use cases
def _unavailable() -> UnavailableError:
    return UnavailableError(
        SERVICE_UNAVAILABLE,
        "Analytics cannot be read right now. Try again shortly.",
        retry_after_s=RETRY_AFTER_S,
    )


class AnalyticsService:
    def __init__(
        self,
        reader: AnalyticsReader,
        *,
        clock: Callable[[], datetime] = utc_now,
        max_features: int = MAX_FEATURES,
    ) -> None:
        self._reader = reader
        self._clock = clock
        self._max_features = max_features

    async def heatmap(
        self,
        *,
        category_id: int | None,
        start: datetime | None,
        end: datetime | None,
        bbox: str | None,
    ) -> Heatmap:
        """No ``from``/``to`` → the view (``source: "view"``); either given → live query."""
        box = parse_bbox(bbox)
        live = start is not None or end is not None
        window = parse_window(start, end, self._clock()) if live else None
        source: HeatmapSource = "live" if live else "view"
        if category_id is not None and not 1 <= category_id <= CATEGORY_ID_MAX:
            # No SMALLINT category id can hold it: an unknown category → empty, no query.
            return Heatmap(cells=[], source=source, truncated=False)
        limit = self._max_features + 1
        try:
            if window is None:
                cells = await self._reader.heatmap_view(
                    category_id=category_id, bbox=box, limit=limit
                )
            else:
                cells = await self._reader.heatmap_live(
                    category_id=category_id, bbox=box, window=window, limit=limit
                )
        except AnalyticsUnavailableError:
            raise _unavailable() from None
        truncated = len(cells) > self._max_features
        rounded = [
            HeatCell(
                lng=round(c.lng, COORD_DECIMALS),
                lat=round(c.lat, COORD_DECIMALS),
                category_id=c.category_id,
                open_count=c.open_count,
            )
            for c in cells[: self._max_features]
        ]
        return Heatmap(cells=rounded, source=source, truncated=truncated)

    async def response_times(
        self, *, group_by: GroupBy, start: datetime | None, end: datetime | None
    ) -> ResponseTimes:
        window = parse_window(start, end, self._clock())
        try:
            return await self._reader.response_times(group_by=group_by, window=window)
        except AnalyticsUnavailableError:
            raise _unavailable() from None

    async def crew_ratings(self, *, start: datetime | None, end: datetime | None) -> CrewRatings:
        window = parse_window(start, end, self._clock())
        try:
            return await self._reader.crew_ratings(window=window)
        except AnalyticsUnavailableError:
            raise _unavailable() from None


__all__ = [
    "AnalyticsReader",
    "AnalyticsService",
    "AnalyticsUnavailableError",
    "BBox",
    "CrewRatings",
    "GroupBy",
    "HeatCell",
    "Heatmap",
    "RatingRow",
    "RatingStats",
    "ResponseTimes",
    "TimeRow",
    "TimeStats",
    "Window",
    "parse_bbox",
    "parse_window",
]
