"""Token Issuer (SAD Table 3.6, ADR-008): RS256 access tokens signed with Identity's private key.

The private key never leaves this adapter. ``kid`` = RFC 7638 thumbprint of the public key; the
JWKS publishes the current key plus an optional previous public key (rotation, R-06).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
from typing import Final
from uuid import uuid4

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey, RSAPublicKey

from citypulse_common.auth import ALGORITHM, AUDIENCE, ISSUER, rsa_public_jwk
from citypulse_common.settings import MissingSecretError
from identity.config import Settings
from identity.domain.users import User

ACCESS_TOKEN_TTL_SECONDS: Final = 900


class KeyConfigError(RuntimeError):
    """The mounted key files are unusable. The message names files, never key material."""


def load_private_key(pem: str) -> RSAPrivateKey:
    key = serialization.load_pem_private_key(pem.encode("ascii"), password=None)
    if not isinstance(key, RSAPrivateKey):
        raise KeyConfigError("jwt private key is not an RSA key")
    return key


def load_public_key(pem: str) -> RSAPublicKey:
    key = serialization.load_pem_public_key(pem.encode("ascii"))
    if not isinstance(key, RSAPublicKey):
        raise KeyConfigError("jwt public key is not an RSA key")
    return key


def _same_key(a: RSAPublicKey, b: RSAPublicKey) -> bool:
    return a.public_numbers() == b.public_numbers()


class RsaTokenSigner:
    """Implements ``identity.domain.ports.TokenIssuer``."""

    def __init__(
        self,
        private_key: RSAPrivateKey,
        *,
        previous_public_keys: Sequence[RSAPublicKey] = (),
        ttl_seconds: int = ACCESS_TOKEN_TTL_SECONDS,
    ) -> None:
        self._private_key = private_key
        self._public_key = private_key.public_key()
        self._previous = [k for k in previous_public_keys if not _same_key(k, self._public_key)]
        self._ttl = ttl_seconds
        self._jwks = [rsa_public_jwk(k) for k in (self._public_key, *self._previous)]
        self.kid = self._jwks[0]["kid"]

    @classmethod
    def from_settings(cls, settings: Settings) -> RsaTokenSigner:
        """Read ``/run/secrets/jwt_private`` + ``jwt_public`` (+ optional previous public key)."""
        private = load_private_key(settings.require_secret(settings.jwt_private_secret))
        public = load_public_key(settings.require_secret(settings.jwt_public_secret))
        if not _same_key(public, private.public_key()):
            raise KeyConfigError(
                f"secret '{settings.jwt_public_secret}' does not match "
                f"'{settings.jwt_private_secret}' (run `make keys FORCE=1`)"
            )
        previous: list[RSAPublicKey] = []
        if settings.jwt_public_previous_secret:
            pem = settings.secret(settings.jwt_public_previous_secret)
            if pem is None:
                raise MissingSecretError(
                    f"secret file '{settings.jwt_public_previous_secret}' is missing or empty"
                )
            previous.append(load_public_key(pem))
        return cls(private, previous_public_keys=previous)

    @property
    def access_token_ttl_seconds(self) -> int:
        return self._ttl

    @property
    def public_keys(self) -> list[RSAPublicKey]:
        """Current + previous public keys (Identity verifies its own tokens with these)."""
        return [self._public_key, *self._previous]

    def issue_access_token(self, user: User, now: datetime) -> str:
        claims = {
            "sub": str(user.id),
            "role": user.role.value,
            "kyc_status": user.kyc_status.value,
            "phone": user.phone_number,
            "iss": ISSUER,
            "aud": AUDIENCE,
            "iat": now,
            "exp": now + timedelta(seconds=self._ttl),
            "jti": uuid4().hex,
        }
        return jwt.encode(
            claims, self._private_key, algorithm=ALGORITHM, headers={"kid": self.kid, "typ": "JWT"}
        )

    def public_jwks(self) -> Sequence[Mapping[str, str]]:
        return [dict(k) for k in self._jwks]
