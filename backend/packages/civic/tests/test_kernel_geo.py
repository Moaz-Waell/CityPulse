"""P3-01 R0b: geohash, neighbours, lock cells, advisory lock keys (pure, no Docker)."""

from __future__ import annotations

import math
import random

import pytest

from civic.domain.geo import (
    DEDUP_RADIUS_M,
    advisory_lock_key,
    cell_bounds,
    geohash,
    in_egypt,
    lock_cells,
    neighbours,
)

CAIRO = (30.0444, 31.2357)
EARTH_RADIUS_M = 6_371_008.8


def destination(
    lat: float, lng: float, distance_m: float, bearing_deg: float
) -> tuple[float, float]:
    """Haversine (great-circle) destination point."""
    phi1, lam1 = math.radians(lat), math.radians(lng)
    theta = math.radians(bearing_deg)
    delta = distance_m / EARTH_RADIUS_M
    phi2 = math.asin(
        math.sin(phi1) * math.cos(delta) + math.cos(phi1) * math.sin(delta) * math.cos(theta)
    )
    lam2 = lam1 + math.atan2(
        math.sin(theta) * math.sin(delta) * math.cos(phi1),
        math.cos(delta) - math.sin(phi1) * math.sin(phi2),
    )
    return math.degrees(phi2), math.degrees(lam2)


def haversine_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp, dl = p2 - p1, math.radians(b[1] - a[1])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(h))


@pytest.mark.parametrize(
    ("lat", "lng", "precision", "expected"),
    [
        (42.6, -5.6, 5, "ezs42"),  # the classic Wikipedia vector
        (57.64911, 10.40744, 11, "u4pruydqqvj"),
        (CAIRO[0], CAIRO[1], 7, "stq4yv3"),  # same as PostGIS ST_GeoHash (test_kernel_geo_queries)
        (-33.8688, 151.2093, 6, "r3gx2f"),
        (0.0, 0.0, 1, "s"),
    ],
)
def test_geohash_vectors(lat: float, lng: float, precision: int, expected: str) -> None:
    assert geohash(lat, lng, precision) == expected
    assert cell_bounds(expected).contains(lat, lng)


def test_geohash_rejects_bad_input() -> None:
    with pytest.raises(ValueError, match="out of range"):
        geohash(91, 0)
    with pytest.raises(ValueError, match="precision"):
        geohash(0, 0, 0)
    with pytest.raises(ValueError, match="character"):
        cell_bounds("ai")  # 'a' and 'i' are not in the geohash alphabet


def test_cairo_cell_is_wider_than_the_dedup_radius() -> None:
    box = cell_bounds(geohash(*CAIRO))
    height = haversine_m((box.lat_min, box.lng_min), (box.lat_max, box.lng_min))
    width = haversine_m((box.lat_min, box.lng_min), (box.lat_min, box.lng_max))
    assert height > DEDUP_RADIUS_M
    assert width > DEDUP_RADIUS_M
    assert 140 < height < 160  # ~153 m
    assert 120 < width < 140  # ~132 m


def test_neighbours_of_a_known_cell() -> None:
    # Reference values of the classic geohash library for "ezs42".
    assert sorted(neighbours("ezs42")) == sorted(
        ["ezs48", "ezs49", "ezs43", "ezs41", "ezs40", "ezefp", "ezefr", "ezefx"]
    )


def test_neighbours_touch_the_cell() -> None:
    cell = geohash(*CAIRO)
    box = cell_bounds(cell)
    found = neighbours(cell)
    assert len(found) == 8
    assert cell not in found
    for other in found:
        nb = cell_bounds(other)
        assert len(other) == len(cell)
        assert nb.lat_min <= box.lat_max + 1e-12
        assert nb.lat_max >= box.lat_min - 1e-12
        assert nb.lng_min <= box.lng_max + 1e-12
        assert nb.lng_max >= box.lng_min - 1e-12


def test_neighbours_wrap_the_antimeridian_and_stop_at_the_poles() -> None:
    east = geohash(0.0, 179.9999, 7)
    assert any(cell_bounds(c).lng_min < -179 for c in neighbours(east))
    north = geohash(89.99999, 10.0, 7)
    assert len(neighbours(north)) == 5
    assert len(lock_cells(89.99999, 10.0)) == 6


def test_lock_cells_are_nine_sorted_unique_precision_7_cells() -> None:
    cells = lock_cells(*CAIRO)
    assert len(cells) == 9
    assert cells == sorted(set(cells))
    assert all(len(c) == 7 for c in cells)
    assert geohash(*CAIRO) in cells


def test_points_within_30_m_always_share_a_locked_cell() -> None:
    rng = random.Random(20261207)  # noqa: S311 - deterministic test data
    for _ in range(1000):
        a = (rng.uniform(29.95, 30.15), rng.uniform(31.15, 31.35))  # Greater Cairo
        b = destination(*a, rng.uniform(0, DEDUP_RADIUS_M), rng.uniform(0, 360))
        assert haversine_m(a, b) <= DEDUP_RADIUS_M + 1e-6
        mine, theirs = set(lock_cells(*a)), set(lock_cells(*b))
        assert geohash(*b) in mine  # the other point's own cell is locked by both
        assert mine & theirs


def test_points_on_a_cell_edge_share_a_locked_cell() -> None:
    box = cell_bounds(geohash(*CAIRO))
    a = (box.lat_max - 1e-9, box.lng_max - 1e-9)  # the corner of the cell
    b = destination(*a, DEDUP_RADIUS_M, 45)  # 30 m diagonally into the next cell
    assert geohash(*a) != geohash(*b)
    assert set(lock_cells(*a)) & set(lock_cells(*b))


def test_advisory_lock_key_is_stable_and_signed_64_bit() -> None:
    key = advisory_lock_key(1, "stq4yv3")
    assert key == advisory_lock_key(1, "stq4yv3")
    assert key != advisory_lock_key(2, "stq4yv3")
    assert key != advisory_lock_key(1, "stq4yv2")
    keys = [advisory_lock_key(c, cell) for c in range(1, 6) for cell in lock_cells(*CAIRO)]
    assert len(set(keys)) == len(keys)
    assert all(-(2**63) <= k < 2**63 for k in keys)
    assert any(k < 0 for k in keys)  # signed: the full bigint range is used


def test_egypt_bounds() -> None:
    assert in_egypt(*CAIRO)
    assert in_egypt(22.0, 24.6)
    assert in_egypt(31.8, 37.0)
    assert not in_egypt(21.99, 31.0)
    assert not in_egypt(30.0, 37.01)
    assert not in_egypt(51.5, -0.12)  # London
