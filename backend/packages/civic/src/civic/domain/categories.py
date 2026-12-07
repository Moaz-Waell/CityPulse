"""Configuration reads (FR-03): active categories (only those can be reported) and zones."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from civic.domain.access import InvalidInputError
from civic.domain.ports import Category, CategoryCatalog


def ordered(categories: list[Category]) -> list[Category]:
    """Active categories in display order (``sort_order``, then ``id``)."""
    return sorted(categories, key=lambda c: (c.sort_order, c.id))


class CategoryService:
    def __init__(self, catalog: CategoryCatalog) -> None:
        self._catalog = catalog

    async def active(self) -> list[Category]:
        return ordered(await self._catalog.active())

    async def require_active(self, category_id: int) -> Category:
        """The active category ``category_id``, else ``422 VALIDATION_FAILED`` (``category_id``)."""
        for category in await self._catalog.active():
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
