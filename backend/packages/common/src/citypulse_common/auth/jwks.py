"""Verification keys: RSA JWK helpers, static keys and the cached JWKS client (ADR-008).

* :func:`rsa_public_jwk` / :func:`jwk_thumbprint`: JWK of an RSA public key and its RFC 7638
  thumbprint (CityPulse uses the thumbprint as ``kid``).
* :class:`StaticKeySource`: fixed public keys. Identity verifies its own tokens with this, so it
  never calls itself over HTTP.
* :class:`JwksCache`: what civic and emergency use. Fetches ``JWKS_URL`` in a background task at
  startup (retry with back-off until it succeeds), caches keys by ``kid``, refetches at most once
  per 60 s when a token names an unknown ``kid``, and keeps serving the last good keys when
  Identity is down: no user request depends on Identity being up (SAD §4.2, ASR-01).

Logs name key ids only; the URL carries no secret.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import hashlib
import json
import logging
import math
import time
from collections.abc import Awaitable, Callable, Iterable, Mapping
from typing import Any, Final

import httpx
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
from jwt.algorithms import RSAAlgorithm
from pydantic_settings import BaseSettings, SettingsConfigDict

from citypulse_common.auth.verify import ALGORITHM

logger = logging.getLogger("citypulse.auth")

DEFAULT_JWKS_URL: Final = "http://identity:8000/api/identity/.well-known/jwks.json"
REFETCH_INTERVAL_SECONDS: Final = 60.0


class JwksSettings(BaseSettings):
    """``JWKS_URL`` (env). Default = Identity on the compose ``backend`` network."""

    model_config = SettingsConfigDict(env_prefix="", case_sensitive=False, extra="ignore")

    jwks_url: str = DEFAULT_JWKS_URL


def _b64url_uint(value: int) -> str:
    raw = value.to_bytes((value.bit_length() + 7) // 8 or 1, "big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def jwk_thumbprint(jwk: Mapping[str, Any]) -> str:
    """RFC 7638 SHA-256 thumbprint of an RSA JWK (required members ``e``, ``kty``, ``n``)."""
    members = {"e": jwk["e"], "kty": jwk["kty"], "n": jwk["n"]}
    canonical = json.dumps(members, separators=(",", ":"), sort_keys=True).encode("utf-8")
    digest = hashlib.sha256(canonical).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def rsa_public_jwk(public_key: RSAPublicKey) -> dict[str, str]:
    """Public JWK as served by ``/.well-known/jwks.json``: kty, n, e, kid, alg, use."""
    numbers = public_key.public_numbers()
    jwk = {"kty": "RSA", "n": _b64url_uint(numbers.n), "e": _b64url_uint(numbers.e)}
    return {**jwk, "kid": jwk_thumbprint(jwk), "alg": ALGORITHM, "use": "sig"}


def _public_key_from_jwk(jwk: Mapping[str, Any]) -> RSAPublicKey | None:
    """Accept only RSA signing keys meant for RS256; anything else is skipped."""
    if jwk.get("kty") != "RSA" or jwk.get("alg", ALGORITHM) != ALGORITHM:
        return None
    if jwk.get("use", "sig") != "sig" or not isinstance(jwk.get("kid"), str):
        return None
    try:
        key = RSAAlgorithm.from_jwk(dict(jwk))
    except Exception:  # malformed key material: skip it, keep the others
        return None
    return key if isinstance(key, RSAPublicKey) else None


class StaticKeySource:
    """Fixed public keys, ``kid`` = RFC 7638 thumbprint (current + optional previous key)."""

    def __init__(self, public_keys: Iterable[RSAPublicKey]) -> None:
        self._keys = {rsa_public_jwk(k)["kid"]: k for k in public_keys}

    @property
    def kids(self) -> list[str]:
        return list(self._keys)

    async def get_key(self, kid: str) -> RSAPublicKey | None:
        return self._keys.get(kid)

    def has_keys(self) -> bool:
        return bool(self._keys)


Sleep = Callable[[float], Awaitable[None]]


class JwksCache:
    """Cached JWKS from Identity (see module docstring)."""

    def __init__(
        self,
        url: str,
        *,
        client: httpx.AsyncClient | None = None,
        timeout: float = 2.0,
        refetch_interval: float = REFETCH_INTERVAL_SECONDS,
        initial_backoff: float = 0.5,
        max_backoff: float = 30.0,
        sleep: Sleep = asyncio.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.url = url
        self._client = client
        self._owns_client = client is None
        self._timeout = timeout
        self._refetch_interval = refetch_interval
        self._initial_backoff = initial_backoff
        self._max_backoff = max_backoff
        self._sleep = sleep
        self._clock = clock
        self._keys: dict[str, RSAPublicKey] = {}
        self._last_on_demand = -math.inf
        self._lock = asyncio.Lock()
        self._task: asyncio.Task[None] | None = None

    # ------------------------------------------------------------------ KeySource
    @property
    def kids(self) -> list[str]:
        return list(self._keys)

    def has_keys(self) -> bool:
        return bool(self._keys)

    async def get_key(self, kid: str) -> RSAPublicKey | None:
        key = self._keys.get(kid)
        if key is not None:
            return key
        # Unknown kid (rotation, or nothing loaded yet): refetch at most once per interval.
        now = self._clock()
        if now - self._last_on_demand < self._refetch_interval:
            return None
        self._last_on_demand = now
        await self.refresh()
        return self._keys.get(kid)

    # ------------------------------------------------------------------ loading
    async def refresh(self) -> bool:
        """Fetch the JWKS once. On any failure keep the current keys and return ``False``."""
        async with self._lock:
            try:
                client = self._http()
                response = await client.get(self.url, timeout=self._timeout)
                response.raise_for_status()
                document = response.json()
            except (httpx.HTTPError, ValueError) as exc:
                logger.warning("JWKS fetch failed", extra={"error": type(exc).__name__})
                return False
            entries = document.get("keys") if isinstance(document, dict) else None
            keys: dict[str, RSAPublicKey] = {}
            for entry in entries if isinstance(entries, list) else []:
                key = _public_key_from_jwk(entry) if isinstance(entry, dict) else None
                if key is not None:
                    keys[str(entry["kid"])] = key
            if not keys:
                logger.warning("JWKS fetch returned no usable RS256 key")
                return False
            self._keys = keys
            logger.info("JWKS loaded", extra={"kids": sorted(keys)})
            return True

    async def run_until_loaded(self) -> None:
        """Retry with exponential back-off until the first successful fetch."""
        delay = self._initial_backoff
        while not await self.refresh():
            await self._sleep(delay)
            delay = min(delay * 2, self._max_backoff)

    def start(self) -> asyncio.Task[None]:
        """Start the background startup fetch (call from the app lifespan)."""
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self.run_until_loaded(), name="jwks-startup-fetch")
        return self._task

    async def stop(self) -> None:
        if self._task is not None and not self._task.done():
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
        self._task = None
        if self._owns_client and self._client is not None:
            await self._client.aclose()
            self._client = None

    def _http(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient()
        return self._client


__all__ = [
    "DEFAULT_JWKS_URL",
    "REFETCH_INTERVAL_SECONDS",
    "JwksCache",
    "JwksSettings",
    "StaticKeySource",
    "jwk_thumbprint",
    "rsa_public_jwk",
]
