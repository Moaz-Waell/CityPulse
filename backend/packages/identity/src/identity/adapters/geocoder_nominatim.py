"""``GEOCODER_PROVIDER=nominatim``: public OSM Nominatim reverse geocoding (ADR-012, SAD 4.12).

* ``GET {base}/reverse?format=jsonv2&lat&lon&zoom=18&addressdetails=1&accept-language=ar,en``
  with ``User-Agent: CityPulse-7SE2/<version> (<contact email>)``. No contact email configured →
  always unavailable, and Nominatim is never called.
* Global 1 request/second for the whole app: ``SET identity:geo:throttle 1 NX PX 1000`` before
  **every** HTTP attempt; if taken, wait (≤ 1 s) once, else unavailable.
* 2 s timeout, 1 retry (timeouts, transport errors, 429 and 5xx).
* In-process circuit breaker: counts one failure per **lookup** (after the retry); 5 in a row →
  open for 30 s, then one trial lookup (half-open).
* Only coordinates go to Nominatim: no user id, phone or email of a user. Nothing here logs the
  response (it is address text).
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable, Mapping
from typing import Any, Final, Protocol

import httpx

from identity.domain.address import AddressLookup, GeocodingUnavailableError

THROTTLE_KEY: Final = "identity:geo:throttle"
THROTTLE_PX: Final = 1000
DISTRICT_KEYS: Final = ("city_district", "suburb", "city", "town")


class ThrottleStore(Protocol):
    """The two Redis commands the throttle needs (``redis.asyncio.Redis`` satisfies it)."""

    def set(
        self, name: str, value: str, *, nx: bool = ..., px: int | None = ...
    ) -> Awaitable[Any]: ...

    def pttl(self, name: str) -> Awaitable[Any]: ...


class CircuitBreaker:
    def __init__(
        self,
        *,
        threshold: int = 5,
        open_seconds: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._threshold = threshold
        self._open_seconds = open_seconds
        self._clock = clock
        self._failures = 0
        self._opened_at: float | None = None

    @property
    def is_open(self) -> bool:
        if self._opened_at is None:
            return False
        # After open_seconds the breaker is half-open: one lookup goes through.
        return self._clock() - self._opened_at < self._open_seconds

    def record_success(self) -> None:
        self._failures = 0
        self._opened_at = None

    def record_failure(self) -> None:
        self._failures += 1
        if self._failures >= self._threshold:
            self._opened_at = self._clock()


class _ProviderFailedError(Exception):
    pass


def map_nominatim(payload: Mapping[str, Any]) -> AddressLookup:
    """``state`` → governorate; first of city_district|suburb|city|town → district; road →
    street. A ``{"error": …}`` answer (sea, desert) maps to all ``None``."""
    address = payload.get("address")
    if not isinstance(address, Mapping):
        return AddressLookup(governorate=None, district=None, street=None)

    def text(key: str) -> str | None:
        value = address.get(key)
        return value.strip() or None if isinstance(value, str) else None

    district = next((v for k in DISTRICT_KEYS if (v := text(k))), None)
    return AddressLookup(governorate=text("state"), district=district, street=text("road"))


class NominatimGeocoder:
    """Implements ``identity.domain.address.ReverseGeocoder``."""

    name = "nominatim"

    def __init__(
        self,
        *,
        client: httpx.AsyncClient,
        throttle: ThrottleStore,
        base_url: str,
        contact_email: str | None,
        version: str,
        timeout_s: float = 2.0,
        retries: int = 1,
        breaker: CircuitBreaker | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._client = client
        self._throttle = throttle
        self._url = base_url.rstrip("/") + "/reverse"
        self._email = contact_email
        self._user_agent = f"CityPulse-7SE2/{version} ({contact_email})"
        self._timeout = timeout_s
        self._retries = retries
        self._breaker = breaker or CircuitBreaker()
        self._sleep = sleep

    async def reverse(self, lat: float, lng: float) -> AddressLookup:
        if not self._email:
            raise GeocodingUnavailableError("NOMINATIM_CONTACT_EMAIL is not set")
        if self._breaker.is_open:
            raise GeocodingUnavailableError("circuit open")
        try:
            payload = await self._fetch(lat, lng)
        except _ProviderFailedError as exc:
            self._breaker.record_failure()
            raise GeocodingUnavailableError(str(exc)) from None
        self._breaker.record_success()
        return map_nominatim(payload)

    async def _fetch(self, lat: float, lng: float) -> Mapping[str, Any]:
        params = {
            "format": "jsonv2",
            "lat": f"{lat:.6f}",
            "lon": f"{lng:.6f}",
            "zoom": "18",
            "addressdetails": "1",
            "accept-language": "ar,en",
        }
        last = "no attempt"
        for _ in range(1 + self._retries):
            await self._acquire_slot()
            try:
                response = await self._client.get(
                    self._url,
                    params=params,
                    headers={"User-Agent": self._user_agent, "Accept": "application/json"},
                    timeout=self._timeout,
                )
            except httpx.TimeoutException:
                last = "timeout"
                continue
            except httpx.HTTPError as exc:
                last = type(exc).__name__
                continue
            if response.status_code == 429 or response.status_code >= 500:
                last = f"HTTP {response.status_code}"
                continue
            if response.status_code != 200:
                raise _ProviderFailedError(f"HTTP {response.status_code}")
            try:
                payload = response.json()
            except ValueError:
                raise _ProviderFailedError("invalid JSON") from None
            if not isinstance(payload, Mapping):
                raise _ProviderFailedError("unexpected JSON")
            return payload
        raise _ProviderFailedError(last)

    async def _acquire_slot(self) -> None:
        """Global 1 req/s bucket. Not a provider failure when busy (no breaker count)."""
        try:
            if await self._throttle.set(THROTTLE_KEY, "1", nx=True, px=THROTTLE_PX):
                return
            remaining_ms = await self._throttle.pttl(THROTTLE_KEY)
            wait = min(THROTTLE_PX, max(int(remaining_ms or 0), 1)) / 1000
            await self._sleep(wait)
            if await self._throttle.set(THROTTLE_KEY, "1", nx=True, px=THROTTLE_PX):
                return
        except Exception as exc:  # Redis down: cannot keep 1 req/s, so do not call
            raise GeocodingUnavailableError("throttle store unavailable") from exc
        raise GeocodingUnavailableError("throttled")
