"""P3-01 R12a: the 30 m query on real PostGIS (shared civic container, seeded config rows).

Points are made with PostGIS ``ST_Project`` (geodesic), never with "metres / 111 000"
(CLAUDE.md §13); the boundary is tested at 29 m and 31 m.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from civic.adapters.geo_queries import SqlNearbyFinder, find_open_nearby
from civic.domain.geo import geohash
from civic.domain.ports import NearbyFinder
from civic.domain.tickets import OPEN_STATUSES, TicketStatus

ORIGIN = (30.0444, 31.2357)  # lat, lng
ADMIN = "postgres"

INSERT = text(
    """
    INSERT INTO civic.tickets (intake_receipt_id, reporter_id, category_id, status, location,
                               upvote_count)
    VALUES (gen_random_uuid(), :reporter, :category_id, CAST(:status AS civic.ticket_status),
            ST_Project(ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography,
                       CAST(:distance_m AS float8), radians(CAST(:azimuth AS float8))),
            :upvotes)
    RETURNING id
    """
)


@pytest.fixture
async def engines(seeded: Any) -> AsyncIterator[tuple[AsyncEngine, AsyncEngine]]:
    """(admin engine for fixtures, civic_svc engine for the query under test)."""
    admin = create_async_engine(seeded.url(ADMIN), poolclass=NullPool)
    civic = create_async_engine(seeded.url("civic_svc"), poolclass=NullPool)
    yield admin, civic
    await admin.dispose()
    await civic.dispose()


@pytest.fixture
async def place(
    engines: tuple[AsyncEngine, AsyncEngine],
) -> AsyncIterator[Any]:
    """``await place(distance_m, ...)`` inserts a ticket that far from ORIGIN; cleaned up after."""
    admin, _ = engines
    reporter = uuid4()

    async def _place(
        distance_m: float,
        *,
        azimuth: float = 45.0,
        category_id: int = 1,
        status: str = "SUBMITTED",
        upvotes: int = 0,
    ) -> UUID:
        async with admin.begin() as conn:
            row = (
                await conn.execute(
                    INSERT,
                    {
                        "reporter": reporter,
                        "category_id": category_id,
                        "status": status,
                        "lat": ORIGIN[0],
                        "lng": ORIGIN[1],
                        "distance_m": distance_m,
                        "azimuth": azimuth,
                        "upvotes": upvotes,
                    },
                )
            ).one()
        return UUID(str(row.id))

    yield _place
    async with admin.begin() as conn:
        await conn.execute(
            text("DELETE FROM civic.tickets WHERE reporter_id = :r"), {"r": reporter}
        )


async def nearby(engine: AsyncEngine, category_id: int = 1) -> Any:
    async with engine.connect() as conn:
        return await find_open_nearby(conn, lat=ORIGIN[0], lng=ORIGIN[1], category_id=category_id)


async def test_29_m_matches(engines: tuple[AsyncEngine, AsyncEngine], place: Any) -> None:
    ticket_id = await place(29, upvotes=3)
    match = await nearby(engines[1])
    assert match is not None
    assert match.ticket_id == ticket_id
    assert match.status == "SUBMITTED"
    assert match.upvote_count == 3
    assert match.distance_m == pytest.approx(29, abs=0.05)


async def test_31_m_does_not_match(engines: tuple[AsyncEngine, AsyncEngine], place: Any) -> None:
    for azimuth in (0, 90, 180, 270):
        await place(31, azimuth=azimuth)
    assert await nearby(engines[1]) is None


async def test_closest_open_ticket_wins(
    engines: tuple[AsyncEngine, AsyncEngine], place: Any
) -> None:
    await place(25, azimuth=10)
    closest = await place(12, azimuth=200, status="IN_PROGRESS")
    await place(3, status="CLOSED_VERIFIED")
    match = await nearby(engines[1])
    assert match is not None
    assert (match.ticket_id, match.status) == (closest, "IN_PROGRESS")


async def test_other_category_does_not_match(
    engines: tuple[AsyncEngine, AsyncEngine], place: Any
) -> None:
    await place(5, category_id=2)
    assert await nearby(engines[1], category_id=1) is None
    assert await nearby(engines[1], category_id=2) is not None


@pytest.mark.parametrize("status", [s.value for s in TicketStatus])
async def test_only_open_states_match(
    engines: tuple[AsyncEngine, AsyncEngine], place: Any, status: str
) -> None:
    await place(5, status=status)
    match = await nearby(engines[1])
    assert (match is not None) == (TicketStatus(status) in OPEN_STATUSES)


async def test_works_inside_a_session_transaction(
    engines: tuple[AsyncEngine, AsyncEngine], place: Any
) -> None:
    ticket_id = await place(10)
    async with AsyncSession(engines[1]) as session, session.begin():
        match = await find_open_nearby(session, lat=ORIGIN[0], lng=ORIGIN[1], category_id=1)
    assert match is not None
    assert match.ticket_id == ticket_id


async def test_engine_finder_is_a_port(
    engines: tuple[AsyncEngine, AsyncEngine], place: Any
) -> None:
    ticket_id = await place(20)
    finder: NearbyFinder = SqlNearbyFinder(engines[1])
    match = await finder.find_open_nearby(lat=ORIGIN[0], lng=ORIGIN[1], category_id=1)
    assert match is not None
    assert match.ticket_id == ticket_id


async def test_geohash_matches_postgis(engines: tuple[AsyncEngine, AsyncEngine]) -> None:
    points = [ORIGIN, (31.2001, 29.9187), (24.0889, 32.8998), (-33.8688, 151.2093)]
    async with engines[0].connect() as conn:
        for lat, lng in points:
            ours = geohash(lat, lng, 7)
            theirs = (
                await conn.execute(
                    text("SELECT ST_GeoHash(ST_SetSRID(ST_MakePoint(:lng, :lat), 4326), 7)"),
                    {"lat": lat, "lng": lng},
                )
            ).scalar_one()
            assert ours == theirs
