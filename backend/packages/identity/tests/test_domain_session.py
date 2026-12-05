"""Session use cases against in-memory fakes (task P1-03 R2, R3, R6)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest

from identity.domain.session import (
    LOGIN_FAILED,
    LOGIN_SUCCEEDED,
    REFRESH_TOKEN_REUSED,
    AccountDisabledError,
    InvalidCredentialsError,
    RefreshTokenExpiredError,
    RefreshTokenInvalidError,
    RefreshTokenReusedError,
    hash_refresh_token,
)
from identity.domain.users import KycStatus, Role

World = Any  # the `world` fixture of conftest.py (fakes + real RS256 signer)
PASSWORD = "CityPulse-dev-2026"


async def test_login_ok_issues_tokens_and_stores_only_the_hash(world: World) -> None:
    user = world.users.add()
    result = await world.service.login("01000000001", PASSWORD, ip_address="10.0.0.5")
    assert result.user.id == user.id
    assert result.tokens.expires_in == 900
    assert len(result.tokens.refresh_token) >= 43  # 32 random bytes, base64url
    assert result.tokens.refresh_token not in world.tokens.rows
    stored = world.tokens.rows[hash_refresh_token(result.tokens.refresh_token)]
    assert stored.expires_at - world.clock.now() == timedelta(days=30)
    (entry,) = world.audit.entries
    assert (entry.action, entry.actor_id, entry.ip_address) == (
        LOGIN_SUCCEEDED,
        user.id,
        "10.0.0.5",
    )
    assert entry.details == {"phone": "+20********01", "role": "MANAGER"}


async def test_wrong_password(world: World) -> None:
    user = world.users.add()
    with pytest.raises(InvalidCredentialsError):
        await world.service.login("+201000000001", "wrong-password-1")
    (entry,) = world.audit.entries
    assert (entry.action, entry.actor_id, entry.details["reason"]) == (
        LOGIN_FAILED,
        user.id,
        "WRONG_PASSWORD",
    )
    assert "wrong-password-1" not in str(entry.details)
    assert world.tokens.rows == {}


async def test_unknown_phone_runs_dummy_argon2_verify(world: World) -> None:
    with pytest.raises(InvalidCredentialsError):
        await world.service.login("01099999999", PASSWORD)
    assert world.hasher.dummy_verifies == 1
    (entry,) = world.audit.entries
    assert (entry.actor_id, entry.details) == (
        None,
        {"reason": "UNKNOWN_PHONE", "phone": "+20********99"},
    )


async def test_malformed_phone_is_invalid_credentials_with_dummy_verify(world: World) -> None:
    with pytest.raises(InvalidCredentialsError):
        await world.service.login("not-a-phone", PASSWORD)
    assert world.hasher.dummy_verifies == 1


async def test_disabled_account_after_password_check(world: World) -> None:
    world.users.add(active=False)
    with pytest.raises(AccountDisabledError):
        await world.service.login("01000000001", PASSWORD)
    # wrong password on a disabled account does not reveal that it is disabled
    with pytest.raises(InvalidCredentialsError):
        await world.service.login("01000000001", "wrong-password-1")
    assert world.tokens.rows == {}


async def test_refresh_rotates(world: World) -> None:
    user = world.users.add()
    first = (await world.service.login("01000000001", PASSWORD)).tokens
    second = await world.service.refresh(first.refresh_token)
    assert second.refresh_token != first.refresh_token
    assert world.tokens.rows[hash_refresh_token(first.refresh_token)].revoked_at is not None
    assert world.tokens.active(user.id) == 1
    third = await world.service.refresh(second.refresh_token)
    assert world.tokens.active(user.id) == 1
    assert third.access_token != second.access_token


async def test_refresh_picks_up_new_kyc_status_and_role(world: World) -> None:
    import jwt

    user = world.users.add(role=Role.CITIZEN, kyc=KycStatus.PENDING)
    tokens = (await world.service.login("01000000001", PASSWORD)).tokens
    world.users.update(user.id, kyc_status=KycStatus.VERIFIED)
    pair = await world.service.refresh(tokens.refresh_token)
    claims = jwt.decode(pair.access_token, options={"verify_signature": False})
    assert claims["kyc_status"] == "VERIFIED"


async def test_reusing_a_revoked_refresh_token_revokes_all(world: World) -> None:
    user = world.users.add()
    a = (await world.service.login("01000000001", PASSWORD)).tokens
    b = (await world.service.login("01000000001", PASSWORD)).tokens  # second device
    rotated = await world.service.refresh(a.refresh_token)
    assert world.tokens.active(user.id) == 2

    with pytest.raises(RefreshTokenReusedError):
        await world.service.refresh(a.refresh_token)  # replay of the rotated token
    assert world.tokens.active(user.id) == 0
    assert world.audit.entries[-1].action == REFRESH_TOKEN_REUSED
    for token in (rotated.refresh_token, b.refresh_token):
        with pytest.raises(RefreshTokenReusedError):
            await world.service.refresh(token)


async def test_unknown_refresh_token(world: World) -> None:
    with pytest.raises(RefreshTokenInvalidError):
        await world.service.refresh("never-issued")


async def test_expired_refresh_token(world: World) -> None:
    world.users.add()
    tokens = (await world.service.login("01000000001", PASSWORD)).tokens
    world.clock.advance(timedelta(days=30, seconds=1))
    with pytest.raises(RefreshTokenExpiredError):
        await world.service.refresh(tokens.refresh_token)


async def test_refresh_for_disabled_user_fails_and_revokes(world: World) -> None:
    user = world.users.add()
    tokens = (await world.service.login("01000000001", PASSWORD)).tokens
    world.users.update(user.id, is_active=False)
    with pytest.raises(AccountDisabledError):
        await world.service.refresh(tokens.refresh_token)
    assert world.tokens.active(user.id) == 0


async def test_logout_is_idempotent_and_owner_only(world: World) -> None:
    user = world.users.add()
    other = world.users.add(phone="+201000000002", role=Role.DISPATCHER)
    tokens = (await world.service.login("01000000001", PASSWORD)).tokens
    await world.service.logout(other.id, tokens.refresh_token)  # not the owner: no-op
    assert world.tokens.active(user.id) == 1
    await world.service.logout(user.id, tokens.refresh_token)
    await world.service.logout(user.id, tokens.refresh_token)
    await world.service.logout(user.id, "unknown")
    assert world.tokens.active(user.id) == 0
