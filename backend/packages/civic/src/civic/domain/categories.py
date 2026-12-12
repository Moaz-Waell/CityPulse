"""Configuration reads (FR-03): active categories (only those can be reported) and zones."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from civic.domain.access import (
    INTAKE_UNAVAILABLE,
    SERVICE_UNAVAILABLE,
    InvalidInputError,
    UnavailableError,
)
from civic.domain.ports import Category, CategoryCatalog, CategoryCatalogUnavailableError

#: ``Retry-After`` of the 503s below (same as ``POST /tickets`` when Redis is down).
RETRY_AFTER_S = 5


def ordered(categories: list[Category]) -> list[Category]:
    """Categories in display order (``sort_order``, then ``id``)."""
    return sorted(categories, key=lambda c: (c.sort_order, c.id))


class AllCategoriesReader(Protocol):
    async def list_all(self) -> list[Category]:
        """Every category (active or not) from PostgreSQL, never the cache (P6-01).

        :class:`CategoryCatalogUnavailableError` when the database cannot answer."""
        ...


class CategoryService:
    def __init__(
        self, catalog: CategoryCatalog, all_reader: AllCategoriesReader | None = None
    ) -> None:
        self._catalog = catalog
        self._all_reader = all_reader

    async def all_for_manager(self) -> list[Category]:
        """For ``GET /categories?include_inactive=true`` (MANAGER, §21.1): every category ordered
        by ``sort_order``, ``id``, read from PostgreSQL; database down → ``503``."""
        if self._all_reader is None:
            raise UnavailableError(
                SERVICE_UNAVAILABLE,
                "Categories cannot be read right now.",
                retry_after_s=RETRY_AFTER_S,
            )
        try:
            return ordered(await self._all_reader.list_all())
        except CategoryCatalogUnavailableError:
            raise UnavailableError(
                SERVICE_UNAVAILABLE,
                "Categories cannot be read right now. Try again shortly.",
                retry_after_s=RETRY_AFTER_S,
            ) from None

    async def active(self) -> list[Category]:
        """For ``GET /categories``: no list anywhere → ``503 SERVICE_UNAVAILABLE`` (P3-06)."""
        try:
            return ordered(await self._catalog.active())
        except CategoryCatalogUnavailableError:
            raise UnavailableError(
                SERVICE_UNAVAILABLE,
                "Categories cannot be read right now. Try again shortly.",
                retry_after_s=RETRY_AFTER_S,
            ) from None

    async def require_active(self, category_id: int) -> Category:
        """The active category ``category_id``, else ``422 VALIDATION_FAILED`` (``category_id``).

        No list anywhere → ``503 INTAKE_UNAVAILABLE`` (P3-06); the worker re-checks
        ``CATEGORY_INACTIVE``, so a slightly stale list is acceptable here.
        """
        try:
            categories = await self._catalog.active()
        except CategoryCatalogUnavailableError:
            raise UnavailableError(
                INTAKE_UNAVAILABLE,
                "Reports cannot be accepted right now. Try again in a few seconds.",
                retry_after_s=RETRY_AFTER_S,
            ) from None
        for category in categories:
            if category.id == category_id:
                return category
        raise InvalidInputError("category_id", "Choose one of the active categories.")


# ---------------------------------------------------------------- zones (read-only in P3-01)
@dataclass(frozen=True, slots=True)
class Zone:
    """A city zone; ``boundary`` is a GeoJSON Polygon (dict)."""

    id: int
    name: str
    is_active: bool
    boundary: dict[str, Any]


class ZoneReader(Protocol):
    async def list_zones(self) -> list[Zone]:
        """Every zone, ordered by ``id`` (the console zone filter; P6-01 adds the writes)."""
        ...
