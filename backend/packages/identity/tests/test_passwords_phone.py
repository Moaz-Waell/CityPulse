"""Phone normalisation / masking and the password policy (pure domain rules)."""

from __future__ import annotations

import pytest

from identity.domain.passwords import WeakPasswordError, check_password_policy
from identity.domain.users import InvalidPhoneNumberError, User, mask_phone, normalize_phone


@pytest.mark.parametrize(
    "raw",
    [
        "01000000001",
        "+201000000001",
        "00201000000001",
        "201000000001",
        " 010 0000 0001 ",
        "010-0000-0001",
        "+20 100 000 0001",
    ],
)
def test_normalize_to_e164(raw: str) -> None:
    assert normalize_phone(raw) == "+201000000001"


@pytest.mark.parametrize("raw", ["01212345678", "01112345678", "01512345678"])
def test_all_operator_prefixes(raw: str) -> None:
    assert normalize_phone(raw) == "+2" + raw


@pytest.mark.parametrize(
    "raw",
    ["", "0100000000", "010000000011", "01300000000", "+441000000001", "abc", "+20 1x0000000"],
)
def test_invalid_phone(raw: str) -> None:
    with pytest.raises(InvalidPhoneNumberError) as info:
        normalize_phone(raw)
    if raw:
        assert raw not in str(info.value)


def test_mask_phone_keeps_country_code_and_last_two_digits() -> None:
    assert mask_phone("+201000000001") == "+20********01"
    assert mask_phone("+20") == "***"


def test_user_repr_hides_phone_and_hash() -> None:
    from uuid import uuid4

    from identity.domain.users import KycStatus, Role

    user = User(
        uuid4(), "+201000000001", "Mona", "argon2$x", Role.MANAGER, KycStatus.VERIFIED, True
    )
    assert "+20" not in repr(user)
    assert "argon2" not in repr(user)


@pytest.mark.parametrize("password", ["CityPulse-dev-2026", "abcdefg1", "x" * 127 + "1"])
def test_password_policy_accepts(password: str) -> None:
    check_password_policy(password)


@pytest.mark.parametrize(
    "password", ["short1", "allletters", "12345678", "        ", "a1" * 65, "        1"]
)
def test_password_policy_rejects(password: str) -> None:
    with pytest.raises(WeakPasswordError) as info:
        check_password_policy(password)
    assert password not in info.value.reason
