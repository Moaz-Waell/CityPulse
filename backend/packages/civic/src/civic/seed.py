"""Deterministic civic seed: ``python -m civic.seed --manifest /seed/seed_manifest.json``.

Upserts the configuration rows of schema ``civic`` (departments, categories, zones, crews,
crew_members) with the fixed ids of ``infra/seed/seed_manifest.json``, in one transaction. Never
touches tickets. The manifest's ``users`` belong to identity (P1-03 ``identity.cli seed-users``);
here they only give each crew member a WORKER user id and a display name.

Runs as the admin login (compose job ``seed``): it inserts explicit ids into ``GENERATED ALWAYS``
identity columns (``OVERRIDING SYSTEM VALUE``), then moves every identity sequence to ``max(id)``
so a manager's next ``INSERT`` does not collide. Idempotent: a row is rewritten only when a
manifest field differs (``IS DISTINCT FROM``), so a second run changes nothing. Columns the
manifest does not carry (``is_active``) are never reset. Prints counts only, never phone numbers.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from sqlalchemy.pool import NullPool

from citypulse_common.settings import BaseServiceSettings


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class DepartmentSeed(_Strict):
    id: int = Field(gt=0)
    code: str = Field(max_length=40)
    name: str = Field(max_length=80)


class CategorySeed(_Strict):
    id: int = Field(gt=0)
    department_id: int
    code: str = Field(max_length=40)
    name: str = Field(max_length=80)
    sla_hours: int = Field(gt=0)
    sort_order: int


class BBox(_Strict):
    min_lng: float = Field(ge=-180, le=180)
    min_lat: float = Field(ge=-90, le=90)
    max_lng: float = Field(ge=-180, le=180)
    max_lat: float = Field(ge=-90, le=90)

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if not (self.min_lng < self.max_lng and self.min_lat < self.max_lat):
            raise ValueError("bbox needs min_lng < max_lng and min_lat < max_lat")
        return self

    def ewkt(self) -> str:
        """Closed, counter-clockwise rectangle, longitude first."""
        ring = [
            (self.min_lng, self.min_lat),
            (self.max_lng, self.min_lat),
            (self.max_lng, self.max_lat),
            (self.min_lng, self.max_lat),
            (self.min_lng, self.min_lat),
        ]
        return "SRID=4326;POLYGON((" + ", ".join(f"{x} {y}" for x, y in ring) + "))"


class ZoneSeed(_Strict):
    id: int = Field(gt=0)
    name: str = Field(max_length=80)
    bbox: BBox


class UserSeed(_Strict):
    """Consumed by identity (P1-03). ``phone_number`` is validated but never printed here."""

    id: UUID
    full_name: str = Field(max_length=120)
    phone_number: str = Field(pattern=r"^\+2010000000\d{2}$")  # placeholders only
    role: Literal["CITIZEN", "DISPATCHER", "WORKER", "MANAGER"]
    kyc_status: Literal["UNVERIFIED", "PENDING", "VERIFIED", "REJECTED"]


class CrewSeed(_Strict):
    id: int = Field(gt=0)
    name: str = Field(max_length=80)
    zone_id: int
    department_id: int


class CrewMemberSeed(_Strict):
    crew_id: int
    user_id: UUID
    is_lead: bool


class Manifest(_Strict):
    version: Literal[1]
    description: str = ""
    departments: list[DepartmentSeed]
    categories: list[CategorySeed]
    zones: list[ZoneSeed]
    users: list[UserSeed]
    crews: list[CrewSeed]
    crew_members: list[CrewMemberSeed]

    @model_validator(mode="after")
    def _references(self) -> Self:
        def unique(name: str, keys: Sequence[object]) -> None:
            if len(set(keys)) != len(keys):
                raise ValueError(f"duplicate key in {name}")

        unique("departments", [d.id for d in self.departments])
        unique("departments.code", [d.code for d in self.departments])
        unique("categories", [c.id for c in self.categories])
        unique("categories.code", [c.code for c in self.categories])
        unique("zones", [z.id for z in self.zones])
        unique("users", [u.id for u in self.users])
        unique("users.phone_number", [u.phone_number for u in self.users])
        unique("crews", [c.id for c in self.crews])
        unique("crew_members", [(m.crew_id, m.user_id) for m in self.crew_members])

        departments = {d.id for d in self.departments}
        zones = {z.id for z in self.zones}
        crews = {c.id for c in self.crews}
        workers = {u.id for u in self.users if u.role == "WORKER"}
        for category in self.categories:
            if category.department_id not in departments:
                raise ValueError(f"category {category.id}: unknown department")
        for crew in self.crews:
            if crew.department_id not in departments or crew.zone_id not in zones:
                raise ValueError(f"crew {crew.id}: unknown department or zone")
        for member in self.crew_members:
            if member.crew_id not in crews:
                raise ValueError(f"crew member of crew {member.crew_id}: unknown crew")
            if member.user_id not in workers:
                raise ValueError(f"crew member of crew {member.crew_id}: user is not a WORKER")
        return self

    def display_name(self, user_id: UUID) -> str:
        return next(u.full_name for u in self.users if u.id == user_id)


def load_manifest(path: Path) -> Manifest:
    return Manifest.model_validate_json(path.read_text(encoding="utf-8"))


# Each statement returns one row per inserted or changed row; ``inserted`` is true for a new row.
# A conflicting row whose manifest fields are unchanged returns nothing (no new tuple version).
UPSERT_DEPARTMENT = """
INSERT INTO civic.departments (id, code, name) OVERRIDING SYSTEM VALUE
VALUES (:id, :code, :name)
ON CONFLICT (id) DO UPDATE SET code = EXCLUDED.code, name = EXCLUDED.name
WHERE (departments.code, departments.name) IS DISTINCT FROM (EXCLUDED.code, EXCLUDED.name)
RETURNING (xmax = 0) AS inserted
"""

UPSERT_CATEGORY = """
INSERT INTO civic.categories (id, department_id, code, name, sla_hours, sort_order)
OVERRIDING SYSTEM VALUE
VALUES (:id, :department_id, :code, :name, :sla_hours, :sort_order)
ON CONFLICT (id) DO UPDATE SET department_id = EXCLUDED.department_id, code = EXCLUDED.code,
    name = EXCLUDED.name, sla_hours = EXCLUDED.sla_hours, sort_order = EXCLUDED.sort_order
WHERE (categories.department_id, categories.code, categories.name, categories.sla_hours,
       categories.sort_order)
      IS DISTINCT FROM (EXCLUDED.department_id, EXCLUDED.code, EXCLUDED.name,
                        EXCLUDED.sla_hours, EXCLUDED.sort_order)
RETURNING (xmax = 0) AS inserted
"""

# Geography has no exact equality operator; compare the binary form instead.
UPSERT_ZONE = """
INSERT INTO civic.zones (id, name, boundary) OVERRIDING SYSTEM VALUE
VALUES (:id, :name, CAST(:boundary AS geography(Polygon, 4326)))
ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name, boundary = EXCLUDED.boundary
WHERE (zones.name, ST_AsEWKB(zones.boundary::geometry))
      IS DISTINCT FROM (EXCLUDED.name, ST_AsEWKB(EXCLUDED.boundary::geometry))
RETURNING (xmax = 0) AS inserted
"""

UPSERT_CREW = """
INSERT INTO civic.crews (id, zone_id, department_id, name) OVERRIDING SYSTEM VALUE
VALUES (:id, :zone_id, :department_id, :name)
ON CONFLICT (id) DO UPDATE SET zone_id = EXCLUDED.zone_id,
    department_id = EXCLUDED.department_id, name = EXCLUDED.name
WHERE (crews.zone_id, crews.department_id, crews.name)
      IS DISTINCT FROM (EXCLUDED.zone_id, EXCLUDED.department_id, EXCLUDED.name)
RETURNING (xmax = 0) AS inserted
"""

UPSERT_CREW_MEMBER = """
INSERT INTO civic.crew_members (crew_id, user_id, display_name, is_lead)
VALUES (:crew_id, :user_id, :display_name, :is_lead)
ON CONFLICT (crew_id, user_id) DO UPDATE SET display_name = EXCLUDED.display_name,
    is_lead = EXCLUDED.is_lead
WHERE (crew_members.display_name, crew_members.is_lead)
      IS DISTINCT FROM (EXCLUDED.display_name, EXCLUDED.is_lead)
RETURNING (xmax = 0) AS inserted
"""

# Tables with an identity id; after explicit ids the sequence must move past them.
IDENTITY_TABLES = ("departments", "categories", "zones", "crews")
RESET_SEQUENCE = """
SELECT setval(pg_get_serial_sequence(:table, 'id'),
              coalesce((SELECT max(id) FROM {table}), 1),
              (SELECT max(id) FROM {table}) IS NOT NULL)
"""

COUNT_TABLES = ("departments", "categories", "zones", "crews", "crew_members")


async def _upsert(conn: AsyncConnection, sql: str, rows: list[dict[str, Any]]) -> tuple[int, int]:
    inserted = updated = 0
    for row in rows:
        result = (await conn.execute(text(sql), row)).first()
        if result is None:
            continue
        if result.inserted:
            inserted += 1
        else:
            updated += 1
    return inserted, updated


async def apply(conn: AsyncConnection, manifest: Manifest) -> dict[str, tuple[int, int]]:
    """Upsert every config row in FK order; return ``{table: (inserted, updated)}``."""
    changes = {
        "departments": await _upsert(
            conn, UPSERT_DEPARTMENT, [d.model_dump() for d in manifest.departments]
        ),
        "categories": await _upsert(
            conn, UPSERT_CATEGORY, [c.model_dump() for c in manifest.categories]
        ),
        "zones": await _upsert(
            conn,
            UPSERT_ZONE,
            [{"id": z.id, "name": z.name, "boundary": z.bbox.ewkt()} for z in manifest.zones],
        ),
        "crews": await _upsert(conn, UPSERT_CREW, [c.model_dump() for c in manifest.crews]),
        "crew_members": await _upsert(
            conn,
            UPSERT_CREW_MEMBER,
            [
                {
                    "crew_id": m.crew_id,
                    "user_id": m.user_id,
                    "display_name": manifest.display_name(m.user_id),
                    "is_lead": m.is_lead,
                }
                for m in manifest.crew_members
            ],
        ),
    }
    for table in IDENTITY_TABLES:
        qualified = f"civic.{table}"  # fixed names from IDENTITY_TABLES, never user input
        await conn.execute(text(RESET_SEQUENCE.format(table=qualified)), {"table": qualified})
    return changes


async def count_rows(conn: AsyncConnection) -> dict[str, int]:
    counts: dict[str, int] = {}
    for table in COUNT_TABLES:
        sql = f"SELECT count(*) FROM civic.{table}"  # noqa: S608 - fixed names, no input
        counts[table] = (await conn.execute(text(sql))).scalar_one()
    return counts


async def run(manifest: Manifest, database_url: str) -> dict[str, tuple[int, int]]:
    engine = create_async_engine(database_url, poolclass=NullPool)
    try:
        async with engine.begin() as conn:
            changes = await apply(conn, manifest)
            counts = await count_rows(conn)
    finally:
        await engine.dispose()
    for table in COUNT_TABLES:
        inserted, updated = changes[table]
        print(f"seed: civic.{table}: {counts[table]} rows ({inserted} inserted, {updated} updated)")
    return changes


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m civic.seed", description="Upsert the civic seed manifest."
    )
    parser.add_argument("--manifest", type=Path, required=True, help="path to seed_manifest.json")
    args = parser.parse_args(argv)
    manifest = load_manifest(args.manifest)
    # BaseServiceSettings has no default login: DB_USER etc. must come from the job's env.
    asyncio.run(run(manifest, BaseServiceSettings().database_url()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
