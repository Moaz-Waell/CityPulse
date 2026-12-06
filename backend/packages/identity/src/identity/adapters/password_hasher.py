"""Argon2id password hashing (argon2-cffi). Hashing runs in a worker thread: it is CPU-bound."""

from __future__ import annotations

import asyncio
import secrets

import argon2
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError


class Argon2PasswordHasher:
    """Implements ``identity.domain.ports.PasswordHasher`` (Argon2**id**, random salt)."""

    def __init__(
        self, *, time_cost: int = 3, memory_cost_kib: int = 65536, parallelism: int = 4
    ) -> None:
        self._ph = argon2.PasswordHasher(
            time_cost=time_cost,
            memory_cost=memory_cost_kib,
            parallelism=parallelism,
            type=argon2.Type.ID,
        )
        # Fixed per process, same parameters as real hashes: an unknown phone costs one verify.
        self._dummy_hash = self._ph.hash(secrets.token_urlsafe(24))

    def hash_sync(self, password: str) -> str:
        return self._ph.hash(password)

    def verify_sync(self, password_hash: str, password: str) -> bool:
        try:
            return self._ph.verify(password_hash, password)
        except VerifyMismatchError, VerificationError, InvalidHashError:
            return False

    async def hash(self, password: str) -> str:
        return await asyncio.to_thread(self.hash_sync, password)

    async def verify(self, password_hash: str, password: str) -> bool:
        return await asyncio.to_thread(self.verify_sync, password_hash, password)

    async def verify_dummy(self, password: str) -> None:
        await self.verify(self._dummy_hash, password)
