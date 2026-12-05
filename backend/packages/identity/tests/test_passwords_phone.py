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


# Arabic-Indic (U+0660..U+0669) and Extended Arabic-Indic / Persian (U+06F0..U+06F9) digits, built
# with chr() so the source stays ASCII (ruff RUF001).
_ARABIC_INDIC = str.maketrans("0123456789", "".join(chr(0x0660 + i) for i in range(10)))
_PERSIAN = str.maketrans("0123456789", "".join(chr(0x06F0 + i) for i in range(10)))


@pytest.mark.parametrize(
    "raw",
    [
        "010" + "12345678".translate(_ARABIC_INDIC),  # the task example (P1-06 R7)
        "01000000001".translate(_ARABIC_INDIC),  # all Arabic-Indic
        "+20" + "1000000001".translate(_ARABIC_INDIC),
        "010" + "12345678".translate(_PERSIAN),
    ],
)
def test_non_ascii_digits_are_invalid(raw: str) -> None:
    with pytest.raises(InvalidPhoneNumberError):
        normalize_phone(raw)


@pytest.mark.parametrize("raw", ["01000000001", "+201000000001"])
def test_ascii_forms_still_valid(raw: str) -> None:
    assert normalize_phone(raw) == "+201000000001"


def test_ascii_only_change_keeps_the_accepted_prefixes() -> None:
    # The old pattern restricted to ASCII must accept exactly the same national numbers.
    import re

    from identity.domain.users import _NATIONAL

    old = re.compile(r"1[0125]\d{8}", re.ASCII)
    for first in "0123456789":
        for second in "0123456789":
            for tail in ("00000000", "12345678", "99999999"):
                national = first + second + tail
                assert bool(old.fullmatch(national)) == bool(_NATIONAL.fullmatch(national))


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
