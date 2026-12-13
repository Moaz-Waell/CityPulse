"""Ports of the civic intake kernel (P3-01 R0). Implemented in ``civic.adapters``.

Imported by the Civic API (P3-01), the ``civic.intake`` worker (P3-02) and the edge-case suites
(P3-05): change a signature only together with them.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from civic.domain.geo import NearbyRow
from civic.domain.receipts import Receipt


@dataclass(frozen=True, slots=True)
class Category:
    """A report category (``civic.categories``).

    ``sort_order`` and ``is_active`` have defaults: cached JSON written before P6-01
    (``civic:categories``, ``civic:categories:last_good``) has no ``is_active`` key and must still
    decode. The catalog of active categories always carries ``is_active = True``.
    """

    id: int
    code: str
    name: str
    department_id: int
    sla_hours: int
    sort_order: int = 0
    is_active: bool = True


class NearbyFinder(Protocol):
    async def find_open_nearby(
        self, *, lat: float, lng: float, category_id: int
    ) -> NearbyRow | None: ...


class ReceiptStore(Protocol):
    async def get(self, receipt_id: UUID) -> Receipt | None: ...
    async def mark_accepted(self, receipt_id: UUID, ticket_id: UUID) -> None: ...
    async def mark_merged(self, receipt_id: UUID, ticket_id: UUID) -> None: ...
    async def mark_failed(self, receipt_id: UUID, failure_code: str) -> None: ...


class CategoryCatalogUnavailableError(Exception):
    """No category list can be served: the store failed and no last-good copy exists (P3-06).

    Never carries PII. The API answers ``503`` (``INTAKE_UNAVAILABLE`` on intake,
    ``SERVICE_UNAVAILABLE`` on ``GET /categories``).
    """


class CategoryCatalog(Protocol):
    async def active(self) -> list[Category]:
        """Active categories; :class:`CategoryCatalogUnavailableError` when none can be served."""
        ...


__all__ = [
    "Category",
    "CategoryCatalog",
    "CategoryCatalogUnavailableError",
    "NearbyFinder",
    "NearbyRow",
    "ReceiptStore",
]
