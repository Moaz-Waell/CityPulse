"""Admin & Analytics Controller, FR-14 analytics (P6-01, architecture.md §21.2, tag
``Admin & Analytics``). MANAGER only.

``from`` / ``to``: ISO 8601 with an offset or ``Z``; defaults ``to`` = now, ``from`` = ``to`` -
30 days; ``from ≥ to`` or a window over 90 days → ``422`` (field ``from``). Every query runs with
``SET LOCAL statement_timeout = '5s'``; a timeout or a lost database → ``503
SERVICE_UNAVAILABLE`` (``retryable: true``). The views are refreshed every 5 min (§20.5).
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from citypulse_common.auth import Principal, require_roles
from citypulse_common.problems import problem_responses
from civic.api.deps import get_analytics
from civic.api.schemas.analytics import CrewRatingsOut, HeatmapOut, ResponseTimesOut
from civic.domain.access import MANAGER
from civic.domain.analytics import AnalyticsService, GroupBy

router = APIRouter(prefix="/analytics", tags=["Admin & Analytics"])

Manager = Annotated[Principal, Depends(require_roles(MANAGER))]
Analytics = Annotated[AnalyticsService, Depends(get_analytics)]
From = Annotated[
    datetime | None,
    Query(alias="from", description="Window start (inclusive), with an offset or Z."),
]
To = Annotated[
    datetime | None,
    Query(alias="to", description="Window end (exclusive), with an offset or Z. Default: now."),
]
_ERRORS = problem_responses(401, 403, 422, 503)


@router.get(
    "/heatmap",
    summary="Open-defect heatmap (GeoJSON, 0.002° cells)",
    response_model=HeatmapOut,
    responses=_ERRORS,
)
async def heatmap(
    _: Manager,
    service: Analytics,
    start: From = None,
    end: To = None,
    category_id: Annotated[
        int | None, Query(description="One category; unknown → empty collection.")
    ] = None,
    bbox: Annotated[str | None, Query(description="`min_lng,min_lat,max_lng,max_lat`.")] = None,
) -> HeatmapOut:
    """MANAGER. No `from`/`to` → `mv_defect_heatmap`, open now (`source: "view"`). `from` or `to`
    given → live `civic.tickets`: open now and reported in `[from, to)` (`source: "live"`).
    Without `category_id` the cells sum every category (`category_id: null`). At most 5 000
    features, largest `open_count` first; `truncated: true` when cut."""
    result = await service.heatmap(category_id=category_id, start=start, end=end, bbox=bbox)
    return HeatmapOut.of(result)


@router.get(
    "/response-times",
    summary="Response-time percentiles by crew or category",
    response_model=ResponseTimesOut,
    responses=_ERRORS,
)
async def response_times(
    _: Manager,
    service: Analytics,
    group_by: Annotated[GroupBy, Query(description="`crew` or `category`.")],
    start: From = None,
    end: To = None,
) -> ResponseTimesOut:
    """MANAGER. From `mv_response_times` with `resolved_at` in `[from, to)`: p50 / p90 of the
    minutes from assignment to the first RESOLVED after it (1 decimal) and the count, per group
    (groups with no rows omitted, ordered by `group`). `overall` = the same over all rows, or
    null when there are none."""
    result = await service.response_times(group_by=group_by, start=start, end=end)
    return ResponseTimesOut.of(result)


@router.get(
    "/crew-ratings",
    summary="Average citizen ratings per crew",
    response_model=CrewRatingsOut,
    responses=_ERRORS,
)
async def crew_ratings(
    _: Manager, service: Analytics, start: From = None, end: To = None
) -> CrewRatingsOut:
    """MANAGER. Ratings with `created_at` in `[from, to)`, joined to their work order's crew:
    average speed and quality (2 decimals) and the count per crew, ordered by `crew_id`.
    `overall` = the same over all rows, or null when there are none."""
    return CrewRatingsOut.of(await service.crew_ratings(start=start, end=end))
