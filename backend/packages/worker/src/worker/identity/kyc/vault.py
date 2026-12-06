"""PII vault of the ``kyc.verify`` consumer (ADR-004, QA 5.3): AES-256-GCM + National ID HMAC.

* Ciphertext layout: ``nonce (12 B) ‖ ciphertext ‖ tag (16 B)``, random nonce per value, AAD = the
  ``kyc_record_id`` bytes, so a blob copied onto another record does not decrypt.
* ``national_id_hmac`` = HMAC-SHA256(``hmac_key``, ASCII number), raw 32 bytes: equal numbers give
  equal HMACs without decrypting anything (one ID → one VERIFIED account, D4-5).
* Keys come from the Docker secrets ``aes_key`` / ``hmac_key`` (base64 of 32 random bytes,
  ``make keys``). They exist only in the worker; no other container mounts them.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import os
from typing import Final
from uuid import UUID

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from citypulse_common.settings import BaseServiceSettings

NONCE_BYTES: Final = 12
KEY_BYTES: Final = 32
AES_KEY_SECRET: Final = "aes_key"  # noqa: S105 - file name
HMAC_KEY_SECRET: Final = "hmac_key"  # noqa: S105 - file name


class VaultKeyError(RuntimeError):
    """A key file is missing or malformed. The message names the file, never a value."""


def _decode_key(name: str, value: str | None) -> bytes:
    if value is None:
        raise VaultKeyError(f"secret file '{name}' is missing or empty")
    try:
        key = base64.b64decode(value, validate=True)
    except binascii.Error, ValueError:
        raise VaultKeyError(f"secret file '{name}' is not base64") from None
    if len(key) != KEY_BYTES:
        raise VaultKeyError(f"secret file '{name}' must hold {KEY_BYTES} bytes (base64)")
    return key


class Vault:
    def __init__(self, aes_key: bytes, hmac_key: bytes) -> None:
        if len(aes_key) != KEY_BYTES or len(hmac_key) != KEY_BYTES:
            raise VaultKeyError(f"keys must be {KEY_BYTES} bytes")
        self._aead = AESGCM(aes_key)
        self._hmac_key = hmac_key

    def __repr__(self) -> str:
        return "Vault(<keys hidden>)"

    @classmethod
    def from_settings(cls, settings: BaseServiceSettings) -> Vault:
        return cls(
            _decode_key(AES_KEY_SECRET, settings.secret(AES_KEY_SECRET)),
            _decode_key(HMAC_KEY_SECRET, settings.secret(HMAC_KEY_SECRET)),
        )

    def encrypt(self, plaintext: bytes, *, kyc_record_id: UUID) -> bytes:
        nonce = os.urandom(NONCE_BYTES)
        return nonce + self._aead.encrypt(nonce, plaintext, kyc_record_id.bytes)

    def decrypt(self, blob: bytes, *, kyc_record_id: UUID) -> bytes:
        """Raises ``cryptography.exceptions.InvalidTag`` if the blob or the record id differ."""
        return self._aead.decrypt(blob[:NONCE_BYTES], blob[NONCE_BYTES:], kyc_record_id.bytes)

    def national_id_hmac(self, ascii_number: str) -> bytes:
        if not (ascii_number.isascii() and ascii_number.isdigit()):
            raise ValueError("normalise the number to ASCII digits first")
        return hmac.new(self._hmac_key, ascii_number.encode("ascii"), hashlib.sha256).digest()
