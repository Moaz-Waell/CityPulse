"""Reverse-geocode cache in Redis (architecture.md §15): ``identity:geo:rev:{lat4}:{lng4}``,
7 days, successful answers only. Coordinates rounded to 4 decimals (~11 m).

Logs provider, latency and cache hit only: never coordinates' address text.
A Redis error on the cache is a miss (the provider still answers).
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Awaitable
from typing import Any, Final, Protocol

from identity.domain.address import AddressLookup, ReverseGeocoder

CACHE_TTL_S: Final = 7 * 24 * 3600

logger = logging.getLogger("identity.geocoding")


def cache_key(lat: float, lng: float) -> str:
    return f"identity:geo:rev:{lat:.4f}:{lng:.4f}"


class CacheStore(Protocol):
    def get(self, name: str) -> Awaitable[Any]: ...

    def set(self, name: str, value: str, *, ex: int | None = ...) -> Awaitable[Any]: ...


class CachedGeocoder:
    """Implements ``ReverseGeocoder`` around another provider."""

    def __init__(self, inner: ReverseGeocoder, store: CacheStore, provider: str) -> None:
        self._inner = inner
        self._store = store
        self._provider = provider

    async def reverse(self, lat: float, lng: float) -> AddressLookup:
        started = time.perf_counter()
        key = cache_key(lat, lng)
        cached = await self._read(key)
        if cached is not None:
            self._log(started, cache_hit=True, outcome="ok")
            return cached
        try:
            result = await self._inner.reverse(lat, lng)
        except Exception:
            self._log(started, cache_hit=False, outcome="unavailable")
            raise
        await self._write(key, result)
        self._log(started, cache_hit=False, outcome="ok")
        return result

    async def _read(self, key: str) -> AddressLookup | None:
        try:
            raw = await self._store.get(key)
            if raw is None:
                return None
            data = json.loads(raw)
            return AddressLookup(
                governorate=data.get("governorate"),
                district=data.get("district"),
                street=data.get("street"),
            )
        except Exception:
            logger.warning("geocode cache read failed", extra={"provider": self._provider})
            return None

    async def _write(self, key: str, value: AddressLookup) -> None:
        payload = json.dumps(
            {"governorate": value.governorate, "district": value.district, "street": value.street},
            ensure_ascii=False,
        )
        try:
            await self._store.set(key, payload, ex=CACHE_TTL_S)
        except Exception:
            logger.warning("geocode cache write failed", extra={"provider": self._provider})

    def _log(self, started: float, *, cache_hit: bool, outcome: str) -> None:
        logger.info(
            "reverse geocode",
            extra={
                "provider": self._provider,
                "cache_hit": cache_hit,
                "latency_ms": round((time.perf_counter() - started) * 1000, 1),
                "outcome": outcome,
            },
        )
