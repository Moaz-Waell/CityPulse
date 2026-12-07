"""P3-01 AC5: the 30 m query uses the GiST index ``ix_tickets_location`` on a realistic table.

A near-empty table would be scanned sequentially, so the test spreads a few thousand tickets over
Greater Cairo with ``ST_Project``, runs ``ANALYZE``, then ``EXPLAIN (ANALYZE)`` of the exact
``NEARBY_SQL`` with bound values. Run with ``-s`` to print the plan (pasted in the report).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from civic.adapters.geo_queries import NEARBY_SQL

ROWS = 5000
FILL = text(
    """
    INSERT INTO civic.tickets (intake_receipt_id, reporter_id, category_id, status, location)
    SELECT gen_random_uuid(), gen_random_uuid(), 1 + (g % 5),
           (ARRAY['SUBMITTED','TRIAGED','ASSIGNED','RESOLVED','CLOSED_VERIFIED','REJECTED'])
             [1 + (g % 6)]::civic.ticket_status,
           ST_Project(ST_SetSRID(ST_MakePoint(31.2357, 30.0444), 4326)::geography,
                      (random() * 15000)::float8, radians((random() * 360)::float8))
    FROM generate_series(1, :rows) AS g
    """
)


async def test_nearby_query_uses_the_gist_index(api_db: Any) -> None:
    admin = create_async_engine(api_db.url("postgres"), poolclass=NullPool)
    try:
        async with admin.begin() as conn:
            await conn.execute(text("TRUNCATE civic.tickets CASCADE"))
            await conn.execute(FILL, {"rows": ROWS})
        async with admin.connect() as conn:
            await conn.execute(text("COMMIT"))
            await conn.execute(text("ANALYZE civic.tickets"))
        async with admin.connect() as conn:
            explain = text("EXPLAIN (ANALYZE, BUFFERS OFF) " + str(NEARBY_SQL))
            params = {"lat": 30.0444, "lng": 31.2357, "category_id": 1, "radius_m": 30.0}
            plan = "\n".join(row[0] for row in (await conn.execute(explain, params)).all())
        print(f"\n--- EXPLAIN (ANALYZE) of NEARBY_SQL on {ROWS} tickets ---\n{plan}")
        assert "ix_tickets_location" in plan
        assert "Seq Scan on tickets" not in plan
    finally:
        async with admin.begin() as conn:
            await conn.execute(text("TRUNCATE civic.tickets CASCADE"))
        await admin.dispose()
