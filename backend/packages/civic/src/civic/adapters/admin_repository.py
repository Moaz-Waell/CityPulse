"""SQL of the admin config writes (P6-01, architecture.md §21.1).

:class:`SqlAdminConfig` hands out one READ COMMITTED transaction per use case
(:class:`SqlAdminConfigTx`); the zone geometry check (``ST_IsValid`` + area), the write and its
``civic.audit_log`` row all run in it. A unique violation on ``uq_departments_code`` /
``uq_categories_code`` (a race after the pre-check) becomes :class:`CodeAlreadyExistsError`; every
other constraint error is re-raised. Bound values never reach a log line (the engine is built with
``hide_parameters``) and nothing here logs names or geometries.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Row
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from civic.domain.admin_config import (
    CodeAlreadyExistsError,
    CrewMember,
    Department,
    MemberWrite,
    NewCategory,
    NewCrew,
)
from civic.domain.categories import Zone
from civic.domain.ports import Category, CategoryCatalogUnavailableError
from civic.domain.work_orders import Crew

UNIQUE_CODE_CONSTRAINTS = {
    "uq_departments_code": "department",
    "uq_categories_code": "category",
}

_DEPT = "id, code, name, is_active, created_at"
_CAT = "id, code, name, department_id, sla_hours, sort_order, is_active"
_ZONE = "id, name, is_active, ST_AsGeoJSON(boundary) AS boundary"
_CREW = "id, name, zone_id, department_id, is_active"
_MEMBER = "crew_id, user_id, display_name, is_lead, joined_at"
#: GeoJSON → geography(Polygon, 4326). Only called after the pure shape check (§21.1).
_GEOG = "ST_SetSRID(ST_GeomFromGeoJSON(:boundary), 4326)::geography"

#: Columns a PATCH may set, per table (whitelist: column names never come from a request).
_PATCHABLE = {
    "departments": {"name", "is_active"},
    "categories": {"name", "department_id", "sla_hours", "sort_order", "is_active"},
    "zones": {"name", "is_active", "boundary"},
    "crews": {"name", "zone_id", "department_id", "is_active"},
}

LIST_DEPARTMENTS_SQL = text(f"SELECT {_DEPT} FROM civic.departments ORDER BY id")  # noqa: S608
DEPARTMENT_SQL = text(f"SELECT {_DEPT} FROM civic.departments WHERE id = :id")  # noqa: S608
DEPARTMENT_LOCK_SQL = text(
    f"SELECT {_DEPT} FROM civic.departments WHERE id = :id FOR UPDATE"  # noqa: S608
)
DEPARTMENT_CODE_SQL = text("SELECT EXISTS (SELECT 1 FROM civic.departments WHERE code = :code)")
INSERT_DEPARTMENT_SQL = text(
    f"INSERT INTO civic.departments (code, name) VALUES (:code, :name) RETURNING {_DEPT}"  # noqa: S608
)

LIST_CATEGORIES_SQL = text(
    f"SELECT {_CAT} FROM civic.categories ORDER BY sort_order, id"  # noqa: S608
)
CATEGORY_SQL = text(f"SELECT {_CAT} FROM civic.categories WHERE id = :id")  # noqa: S608
CATEGORY_LOCK_SQL = text(
    f"SELECT {_CAT} FROM civic.categories WHERE id = :id FOR UPDATE"  # noqa: S608
)
CATEGORY_CODE_SQL = text("SELECT EXISTS (SELECT 1 FROM civic.categories WHERE code = :code)")
# Default sort_order = COALESCE(max, 0) + 1 in the same statement (capped at the SMALLINT max).
INSERT_CATEGORY_SQL = text(
    f"""
    INSERT INTO civic.categories (code, name, department_id, sla_hours, sort_order)
    VALUES (:code, :name, :department_id, :sla_hours,
            COALESCE(CAST(:sort_order AS smallint),
                     LEAST((SELECT COALESCE(max(sort_order), 0) FROM civic.categories) + 1,
                           32767)))
    RETURNING {_CAT}
    """  # noqa: S608
)

ZONE_EXISTS_SQL = text("SELECT EXISTS (SELECT 1 FROM civic.zones WHERE id = :id)")
ZONE_SQL = text(f"SELECT {_ZONE} FROM civic.zones WHERE id = :id")  # noqa: S608
ZONE_LOCK_SQL = text(f"SELECT {_ZONE} FROM civic.zones WHERE id = :id FOR UPDATE")  # noqa: S608
GEOMETRY_OK_SQL = text(
    """
    SELECT ST_IsValid(g) AND ST_Area(g::geography) > 0 AS ok
    FROM (SELECT ST_SetSRID(ST_GeomFromGeoJSON(:boundary), 4326) AS g) AS s
    """
)
INSERT_ZONE_SQL = text(
    f"INSERT INTO civic.zones (name, boundary) VALUES (:name, {_GEOG}) RETURNING {_ZONE}"  # noqa: S608
)

CREW_SQL = text(f"SELECT {_CREW} FROM civic.crews WHERE id = :id")  # noqa: S608
CREW_LOCK_SQL = text(f"SELECT {_CREW} FROM civic.crews WHERE id = :id FOR UPDATE")  # noqa: S608
INSERT_CREW_SQL = text(
    f"""
    INSERT INTO civic.crews (name, zone_id, department_id)
    VALUES (:name, :zone_id, :department_id)
    RETURNING {_CREW}
    """  # noqa: S608
)

LIST_MEMBERS_SQL = text(
    f"""
    SELECT {_MEMBER} FROM civic.crew_members WHERE crew_id = :crew_id
    ORDER BY is_lead DESC, joined_at, user_id
    """  # noqa: S608
)
MEMBER_SQL = text(
    f"SELECT {_MEMBER} FROM civic.crew_members"  # noqa: S608
    " WHERE crew_id = :crew_id AND user_id = :user_id"
)
MEMBER_LOCK_SQL = text(
    f"SELECT {_MEMBER} FROM civic.crew_members"  # noqa: S608
    " WHERE crew_id = :crew_id AND user_id = :user_id FOR UPDATE"
)
UPSERT_MEMBER_SQL = text(
    f"""
    INSERT INTO civic.crew_members (crew_id, user_id, display_name, is_lead)
    VALUES (:crew_id, :user_id, :display_name, COALESCE(CAST(:is_lead AS boolean), false))
    ON CONFLICT (crew_id, user_id) DO UPDATE
       SET display_name = EXCLUDED.display_name,
           is_lead = COALESCE(CAST(:is_lead AS boolean), civic.crew_members.is_lead)
    RETURNING {_MEMBER}, (xmax = 0) AS inserted
    """  # noqa: S608
)
DELETE_MEMBER_SQL = text(
    "DELETE FROM civic.crew_members WHERE crew_id = :crew_id AND user_id = :user_id"
    " RETURNING user_id"
)

AUDIT_SQL = text(
    """
    INSERT INTO civic.audit_log (actor_id, action, target_type, target_id, details)
    VALUES (:actor_id, :action, :target_type, :target_id, CAST(:details AS jsonb))
    """
)


def _department(r: Row[Any]) -> Department:
    return Department(
        id=r.id, code=r.code, name=r.name, is_active=r.is_active, created_at=r.created_at
    )


def _category(r: Row[Any]) -> Category:
    return Category(
        id=r.id,
        code=r.code,
        name=r.name,
        department_id=r.department_id,
        sla_hours=r.sla_hours,
        sort_order=r.sort_order,
        is_active=r.is_active,
    )


def _zone(r: Row[Any]) -> Zone:
    return Zone(id=r.id, name=r.name, is_active=r.is_active, boundary=json.loads(r.boundary))


def _crew(r: Row[Any]) -> Crew:
    return Crew(
        id=r.id,
        name=r.name,
        zone_id=r.zone_id,
        department_id=r.department_id,
        is_active=r.is_active,
    )


def _member(r: Row[Any]) -> CrewMember:
    return CrewMember(
        crew_id=r.crew_id,
        user_id=r.user_id,
        display_name=r.display_name,
        is_lead=r.is_lead,
        joined_at=r.joined_at,
    )


def _update_sql(table: str, columns: list[str], returning: str) -> Any:
    """``UPDATE civic.<table> SET … WHERE id = :id RETURNING …`` over whitelisted columns."""
    allowed = _PATCHABLE[table]
    if not columns or not set(columns) <= allowed:  # pragma: no cover - the service guarantees it
        raise ValueError("unexpected columns")
    sets = ", ".join(
        f"boundary = {_GEOG}" if c == "boundary" else f"{c} = :{c}" for c in sorted(columns)
    )
    return text(
        f"UPDATE civic.{table} SET {sets} WHERE id = :id RETURNING {returning}"  # noqa: S608
    )


def _code_violation(exc: IntegrityError) -> bool:
    """A unique violation (SQLSTATE 23505) on one of the two ``code`` constraints."""
    message = str(exc.orig)
    return any(name in message for name in UNIQUE_CODE_CONSTRAINTS)


class SqlAdminConfigTx:
    """:class:`civic.domain.admin_config.AdminConfigTx` on one open connection."""

    def __init__(self, conn: AsyncConnection) -> None:
        self.conn = conn

    async def _one(self, sql: Any, params: dict[str, Any]) -> Row[Any] | None:
        return (await self.conn.execute(sql, params)).one_or_none()

    async def _exists(self, sql: Any, params: dict[str, Any]) -> bool:
        return bool((await self.conn.execute(sql, params)).scalar_one())

    # departments
    async def list_departments(self) -> list[Department]:
        return [_department(r) for r in (await self.conn.execute(LIST_DEPARTMENTS_SQL)).all()]

    async def department(self, department_id: int, *, lock: bool = False) -> Department | None:
        row = await self._one(
            DEPARTMENT_LOCK_SQL if lock else DEPARTMENT_SQL, {"id": department_id}
        )
        return None if row is None else _department(row)

    async def department_code_taken(self, code: str) -> bool:
        return await self._exists(DEPARTMENT_CODE_SQL, {"code": code})

    async def insert_department(self, code: str, name: str) -> Department:
        try:
            async with self.conn.begin_nested():
                row = (
                    await self.conn.execute(INSERT_DEPARTMENT_SQL, {"code": code, "name": name})
                ).one()
        except IntegrityError as exc:
            if _code_violation(exc):
                raise CodeAlreadyExistsError(code) from None
            raise
        return _department(row)

    async def update_department(self, department_id: int, changes: dict[str, Any]) -> Department:
        sql = _update_sql("departments", list(changes), _DEPT)
        row = (await self.conn.execute(sql, {"id": department_id, **changes})).one()
        return _department(row)

    # categories
    async def list_categories(self) -> list[Category]:
        return [_category(r) for r in (await self.conn.execute(LIST_CATEGORIES_SQL)).all()]

    async def category(self, category_id: int, *, lock: bool = False) -> Category | None:
        row = await self._one(CATEGORY_LOCK_SQL if lock else CATEGORY_SQL, {"id": category_id})
        return None if row is None else _category(row)

    async def category_code_taken(self, code: str) -> bool:
        return await self._exists(CATEGORY_CODE_SQL, {"code": code})

    async def insert_category(self, new: NewCategory) -> Category:
        params = {
            "code": new.code,
            "name": new.name,
            "department_id": new.department_id,
            "sla_hours": new.sla_hours,
            "sort_order": new.sort_order,
        }
        try:
            async with self.conn.begin_nested():
                row = (await self.conn.execute(INSERT_CATEGORY_SQL, params)).one()
        except IntegrityError as exc:
            if _code_violation(exc):
                raise CodeAlreadyExistsError(new.code) from None
            raise
        return _category(row)

    async def update_category(self, category_id: int, changes: dict[str, Any]) -> Category:
        sql = _update_sql("categories", list(changes), _CAT)
        row = (await self.conn.execute(sql, {"id": category_id, **changes})).one()
        return _category(row)

    # zones
    async def zone_exists(self, zone_id: int) -> bool:
        return await self._exists(ZONE_EXISTS_SQL, {"id": zone_id})

    async def zone(self, zone_id: int, *, lock: bool = False) -> Zone | None:
        row = await self._one(ZONE_LOCK_SQL if lock else ZONE_SQL, {"id": zone_id})
        return None if row is None else _zone(row)

    async def geometry_ok(self, boundary: dict[str, Any]) -> bool:
        try:
            async with self.conn.begin_nested():
                ok = (
                    await self.conn.execute(GEOMETRY_OK_SQL, {"boundary": json.dumps(boundary)})
                ).scalar_one()
        except SQLAlchemyError:
            return False  # PostGIS refused the GeoJSON: not a valid polygon
        return bool(ok)

    async def insert_zone(self, name: str, boundary: dict[str, Any]) -> Zone:
        params = {"name": name, "boundary": json.dumps(boundary)}
        return _zone((await self.conn.execute(INSERT_ZONE_SQL, params)).one())

    async def update_zone(self, zone_id: int, changes: dict[str, Any]) -> Zone:
        params = dict(changes)
        if "boundary" in params:
            params["boundary"] = json.dumps(params["boundary"])
        sql = _update_sql("zones", list(changes), _ZONE)
        return _zone((await self.conn.execute(sql, {"id": zone_id, **params})).one())

    # crews
    async def crew(self, crew_id: int, *, lock: bool = False) -> Crew | None:
        row = await self._one(CREW_LOCK_SQL if lock else CREW_SQL, {"id": crew_id})
        return None if row is None else _crew(row)

    async def insert_crew(self, new: NewCrew) -> Crew:
        params = {"name": new.name, "zone_id": new.zone_id, "department_id": new.department_id}
        return _crew((await self.conn.execute(INSERT_CREW_SQL, params)).one())

    async def update_crew(self, crew_id: int, changes: dict[str, Any]) -> Crew:
        sql = _update_sql("crews", list(changes), _CREW)
        return _crew((await self.conn.execute(sql, {"id": crew_id, **changes})).one())

    # members
    async def list_members(self, crew_id: int) -> list[CrewMember]:
        rows = (await self.conn.execute(LIST_MEMBERS_SQL, {"crew_id": crew_id})).all()
        return [_member(r) for r in rows]

    async def member(self, crew_id: int, user_id: UUID, *, lock: bool = False) -> CrewMember | None:
        row = await self._one(
            MEMBER_LOCK_SQL if lock else MEMBER_SQL, {"crew_id": crew_id, "user_id": user_id}
        )
        return None if row is None else _member(row)

    async def upsert_member(self, crew_id: int, write: MemberWrite) -> tuple[CrewMember, bool]:
        params = {
            "crew_id": crew_id,
            "user_id": write.user_id,
            "display_name": write.display_name,
            "is_lead": write.is_lead,
        }
        row = (await self.conn.execute(UPSERT_MEMBER_SQL, params)).one()
        return _member(row), bool(row.inserted)

    async def delete_member(self, crew_id: int, user_id: UUID) -> bool:
        row = await self._one(DELETE_MEMBER_SQL, {"crew_id": crew_id, "user_id": user_id})
        return row is not None

    # audit
    async def audit(
        self,
        actor_id: UUID,
        action: str,
        target_type: str,
        target_id: str,
        details: dict[str, Any],
    ) -> None:
        await self.conn.execute(
            AUDIT_SQL,
            {
                "actor_id": actor_id,
                "action": action,
                "target_type": target_type,
                "target_id": target_id,
                "details": json.dumps(details),
            },
        )


class SqlAdminConfig:
    """:class:`AdminConfigRepository` (one connection per transaction, READ COMMITTED) and the
    manager's category reader (:class:`civic.domain.categories.AllCategoriesReader`)."""

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    @asynccontextmanager
    async def begin(self) -> AsyncIterator[SqlAdminConfigTx]:
        async with self._engine.begin() as conn:
            yield SqlAdminConfigTx(conn)

    async def list_all(self) -> list[Category]:
        try:
            async with self._engine.connect() as conn:
                rows = (await conn.execute(LIST_CATEGORIES_SQL)).all()
        except (SQLAlchemyError, OSError) as exc:
            raise CategoryCatalogUnavailableError(type(exc).__name__) from None
        return [_category(r) for r in rows]


__all__ = ["UNIQUE_CODE_CONSTRAINTS", "SqlAdminConfig", "SqlAdminConfigTx"]
