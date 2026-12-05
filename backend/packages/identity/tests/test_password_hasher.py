"""Argon2id adapter: hash/verify, and the dummy verify used for unknown phones (P1-03 R3)."""

from __future__ import annotations

import pytest

from identity.adapters.password_hasher import Argon2PasswordHasher


@pytest.fixture(scope="module")
def hasher() -> Argon2PasswordHasher:
    return Argon2PasswordHasher(time_cost=1, memory_cost_kib=1024, parallelism=1)


async def test_hash_is_argon2id_and_verifies(hasher: Argon2PasswordHasher) -> None:
    encoded = await hasher.hash("CityPulse-dev-2026")
    assert encoded.startswith("$argon2id$")
    assert "CityPulse-dev-2026" not in encoded
    assert await hasher.verify(encoded, "CityPulse-dev-2026")
    assert not await hasher.verify(encoded, "wrong-password-1")


async def test_salted(hasher: Argon2PasswordHasher) -> None:
    assert await hasher.hash("same-pass-1") != await hasher.hash("same-pass-1")


async def test_invalid_hash_is_false_not_error(hasher: Argon2PasswordHasher) -> None:
    assert not await hasher.verify("not-an-argon2-hash", "x")


async def test_verify_dummy_runs_a_real_argon2_verify(
    hasher: Argon2PasswordHasher, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[str] = []
    real = hasher.verify_sync

    def spy(password_hash: str, password: str) -> bool:
        seen.append(password_hash)
        return real(password_hash, password)

    monkeypatch.setattr(hasher, "verify_sync", spy)
    await hasher.verify_dummy("any-password-1")
    assert len(seen) == 1
    # Same algorithm and cost parameters as a real stored hash: no timing oracle.
    stored = await hasher.hash("x1x1x1x1")
    assert seen[0].startswith("$argon2id$")
    assert seen[0].split("$")[3] == stored.split("$")[3]  # m=…,t=…,p=…
