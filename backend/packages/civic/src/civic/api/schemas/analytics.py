"""FR-14 analytics DTOs (P6-01, architecture.md §21.2).

The heatmap is an RFC 7946 ``FeatureCollection`` with the foreign members ``cell_size_deg``,
``source`` and ``truncated``. ``group`` is a crew id or a category id; clients take the names from
``GET /crews`` and ``GET /categories?include_inactive=true``. ``overall`` is ``null`` when no row
falls in the window.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from civic.domain.analytics import (
    CELL_SIZE_DEG,
    CrewRatings,
    Heatmap,
    HeatmapSource,
    ResponseTimes,
)


class PointGeometry(BaseModel):
    type: Literal["Point"] = "Point"
    coordinates: list[float] = Field(
        description="[lng, lat] of the grid point of the cell (6 decimals).",
        min_length=2,
        max_length=2,
    )


class HeatProperties(BaseModel):
    category_id: int | None = Field(
        description="The `category_id` filter, or null when the cells sum every category."
    )
    open_count: int


class HeatFeature(BaseModel):
    type: Literal["Feature"] = "Feature"
    geometry: PointGeometry
    properties: HeatProperties


class HeatmapOut(BaseModel):
    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[HeatFeature] = Field(description="At most 5 000, largest `open_count` first.")
    cell_size_deg: float = Field(default=CELL_SIZE_DEG, examples=[CELL_SIZE_DEG])
    source: HeatmapSource = Field(
        description="`view`: open now (materialized view, up to 5 min old). `live`: open now and "
        "reported in `[from, to)`."
    )
    truncated: bool = Field(description="True when more than 5 000 cells matched.")

    @classmethod
    def of(cls, h: Heatmap) -> HeatmapOut:
        return cls(
            features=[
                HeatFeature(
                    geometry=PointGeometry(coordinates=[c.lng, c.lat]),
                    properties=HeatProperties(category_id=c.category_id, open_count=c.open_count),
                )
                for c in h.cells
            ],
            cell_size_deg=CELL_SIZE_DEG,
            source=h.source,
            truncated=h.truncated,
        )


class TimeStatsOut(BaseModel):
    p50_minutes: float
    p90_minutes: float
    count: int


class TimeRowOut(BaseModel):
    group: int = Field(description="Crew id or category id (per `group_by`).")
    p50_minutes: float
    p90_minutes: float
    count: int


class ResponseTimesOut(BaseModel):
    rows: list[TimeRowOut]
    overall: TimeStatsOut | None

    @classmethod
    def of(cls, r: ResponseTimes) -> ResponseTimesOut:
        return cls(
            rows=[
                TimeRowOut(
                    group=row.group,
                    p50_minutes=row.p50_minutes,
                    p90_minutes=row.p90_minutes,
                    count=row.count,
                )
                for row in r.rows
            ],
            overall=None
            if r.overall is None
            else TimeStatsOut(
                p50_minutes=r.overall.p50_minutes,
                p90_minutes=r.overall.p90_minutes,
                count=r.overall.count,
            ),
        )


class RatingStatsOut(BaseModel):
    avg_speed: float
    avg_quality: float
    count: int


class RatingRowOut(BaseModel):
    crew_id: int
    avg_speed: float
    avg_quality: float
    count: int


class CrewRatingsOut(BaseModel):
    rows: list[RatingRowOut]
    overall: RatingStatsOut | None

    @classmethod
    def of(cls, r: CrewRatings) -> CrewRatingsOut:
        return cls(
            rows=[
                RatingRowOut(
                    crew_id=row.crew_id,
                    avg_speed=row.avg_speed,
                    avg_quality=row.avg_quality,
                    count=row.count,
                )
                for row in r.rows
            ],
            overall=None
            if r.overall is None
            else RatingStatsOut(
                avg_speed=r.overall.avg_speed,
                avg_quality=r.overall.avg_quality,
                count=r.overall.count,
            ),
        )
