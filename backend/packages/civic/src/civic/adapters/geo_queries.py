"""The 30 m spatial deduplication query (architecture.md §3.A, ADR-003, FR-05).

One function, used by ``GET /tickets/nearby`` and by the ``civic.intake`` worker inside its
transaction (CLAUDE.md §13: never write a second one). ``ST_DWithin`` on ``geography`` with a
bound radius in metres uses the GiST index ``ix_tickets_location``. No ``FOR UPDATE``: the worker
serialises writers with advisory locks on geohash cells (``civic.domain.geo``) instead.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, AsyncSession

from civic.domain.geo import DEDUP_RADIUS_M, NearbyRow
from civic.domain.tickets import OPEN_STATUSES

# The status list is a constant of the domain (never user input), so it is inlined like §3.A.
_OPEN = ", ".join(f"'{s.value}'" for s in OPEN_STATUSES)

NEARBY_SQL = text(
    f"""
    SELECT id, status::text AS status, upvote_count,
           ST_Distance(location, ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography)
             AS distance_m
    FROM civic.tickets
    WHERE category_id = :category_id
      AND status IN ({_OPEN})
      AND ST_DWithin(
            location,
            ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography,
            :radius_m
          )
    ORDER BY distance_m
    LIMIT 1
    """  # noqa: S608 - _OPEN is built from an enum, every value is bound
)


async def find_open_nearby(
    conn: AsyncConnection | AsyncSession,
    *,
    lat: float,
    lng: float,
    category_id: int,
    radius_m: float = DEDUP_RADIUS_M,
) -> NearbyRow | None:
    """Closest open ticket of ``category_id`` within ``radius_m`` metres of the point, or None."""
    result = await conn.execute(
        NEARBY_SQL,
        {"lat": lat, "lng": lng, "category_id": category_id, "radius_m": float(radius_m)},
    )
    row = result.first()
    if row is None:
        return None
    return NearbyRow(
        ticket_id=row.id if isinstance(row.id, UUID) else UUID(str(row.id)),
        status=row.status,
        distance_m=float(row.distance_m),
        upvote_count=int(row.upvote_count),
    )


class SqlNearbyFinder:
    """:class:`civic.domain.ports.NearbyFinder` on an engine (one short connection per call)."""

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def find_open_nearby(
        self, *, lat: float, lng: float, category_id: int
    ) -> NearbyRow | None:
        async with self._engine.connect() as conn:
            return await find_open_nearby(conn, lat=lat, lng=lng, category_id=category_id)


__all__ = ["NEARBY_SQL", "NearbyRow", "SqlNearbyFinder", "find_open_nearby"]
