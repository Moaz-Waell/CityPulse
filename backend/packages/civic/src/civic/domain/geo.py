"""Geography rules of civic intake: the 30 m radius, Egypt bounds, geohash-7 lock cells.

Pure Python, no dependency. The worker serialises intake per area with
``pg_advisory_xact_lock(advisory_lock_key(category_id, cell))`` for every cell of
:func:`lock_cells`, in that sorted order (architecture.md §17): a geohash-7 cell is about
153 m x 132 m in Cairo, wider than 30 m, so two points ≤ 30 m apart always share a locked cell.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from uuid import UUID

#: Radius of the spatial deduplication rule, metres (FR-05, ADR-003).
DEDUP_RADIUS_M = 30
#: Geohash precision of the intake lock cells.
LOCK_PRECISION = 7

_BASE32 = "0123456789bcdefghjkmnpqrstuvwxyz"
_DECODE = {c: i for i, c in enumerate(_BASE32)}


@dataclass(frozen=True, slots=True)
class LatLng:
    lat: float
    lng: float


@dataclass(frozen=True, slots=True)
class Bounds:
    lat_min: float
    lat_max: float
    lng_min: float
    lng_max: float

    def contains(self, lat: float, lng: float) -> bool:
        return self.lat_min <= lat <= self.lat_max and self.lng_min <= lng <= self.lng_max


#: Same box as identity's home address (P2-01 R4, architecture.md §17).
EGYPT_BOUNDS = Bounds(lat_min=22.0, lat_max=31.8, lng_min=24.6, lng_max=37.0)


def in_egypt(lat: float, lng: float) -> bool:
    return EGYPT_BOUNDS.contains(lat, lng)


@dataclass(frozen=True, slots=True)
class NearbyRow:
    """The closest open ticket of a category within the dedup radius (§3.A query)."""

    ticket_id: UUID
    status: str
    distance_m: float
    upvote_count: int


# ---------------------------------------------------------------- geohash
def geohash(lat: float, lng: float, precision: int = LOCK_PRECISION) -> str:
    """Standard base-32 geohash of a point (longitude bit first)."""
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0):
        raise ValueError("coordinates out of range")
    if precision < 1:
        raise ValueError("precision must be positive")
    lat_lo, lat_hi = -90.0, 90.0
    lng_lo, lng_hi = -180.0, 180.0
    chars: list[str] = []
    bits = 0
    value = 0
    even = True  # even bit positions encode longitude
    while len(chars) < precision:
        if even:
            mid = (lng_lo + lng_hi) / 2
            if lng >= mid:
                value = (value << 1) | 1
                lng_lo = mid
            else:
                value <<= 1
                lng_hi = mid
        else:
            mid = (lat_lo + lat_hi) / 2
            if lat >= mid:
                value = (value << 1) | 1
                lat_lo = mid
            else:
                value <<= 1
                lat_hi = mid
        even = not even
        bits += 1
        if bits == 5:
            chars.append(_BASE32[value])
            bits = 0
            value = 0
    return "".join(chars)


def cell_bounds(cell: str) -> Bounds:
    """The box a geohash cell covers."""
    if not cell:
        raise ValueError("empty geohash")
    lat_lo, lat_hi = -90.0, 90.0
    lng_lo, lng_hi = -180.0, 180.0
    even = True
    for char in cell:
        try:
            value = _DECODE[char]
        except KeyError:
            raise ValueError("invalid geohash character") from None
        for shift in range(4, -1, -1):
            bit = (value >> shift) & 1
            if even:
                mid = (lng_lo + lng_hi) / 2
                lng_lo, lng_hi = (mid, lng_hi) if bit else (lng_lo, mid)
            else:
                mid = (lat_lo + lat_hi) / 2
                lat_lo, lat_hi = (mid, lat_hi) if bit else (lat_lo, mid)
            even = not even
    return Bounds(lat_min=lat_lo, lat_max=lat_hi, lng_min=lng_lo, lng_max=lng_hi)


def _wrap_lng(lng: float) -> float:
    return ((lng + 180.0) % 360.0) - 180.0


def neighbours(cell: str) -> list[str]:
    """The (up to) 8 cells around ``cell``, same precision; none beyond a pole."""
    box = cell_bounds(cell)
    d_lat = box.lat_max - box.lat_min
    d_lng = box.lng_max - box.lng_min
    c_lat = (box.lat_min + box.lat_max) / 2
    c_lng = (box.lng_min + box.lng_max) / 2
    found: list[str] = []
    for i in (1, 0, -1):
        for j in (-1, 0, 1):
            if i == 0 and j == 0:
                continue
            lat = c_lat + i * d_lat
            if not -90.0 < lat < 90.0:
                continue
            other = geohash(lat, _wrap_lng(c_lng + j * d_lng), len(cell))
            if other != cell and other not in found:
                found.append(other)
    return found


def lock_cells(lat: float, lng: float) -> list[str]:
    """The cell of the point + its 8 neighbours (precision 7), sorted, unique; 9 except at poles."""
    cell = geohash(lat, lng, LOCK_PRECISION)
    return sorted({cell, *neighbours(cell)})


def advisory_lock_key(category_id: int, cell: str) -> int:
    """Signed 64-bit key for ``pg_advisory_xact_lock`` from ``(category_id, cell)``. Stable."""
    digest = hashlib.blake2b(f"{category_id}:{cell}".encode(), digest_size=8).digest()
    return int.from_bytes(digest, "big", signed=True)
