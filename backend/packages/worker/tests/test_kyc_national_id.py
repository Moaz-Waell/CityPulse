"""National ID structure check (ADR-014 §3, §4). Numbers here are invented test values."""

from __future__ import annotations

from datetime import date

import pytest

from worker.identity.kyc.national_id import accept, birth_date, is_valid, to_ascii

TODAY = date(2026, 12, 6)
GOOD = "29001011234567"  # 2 = 1900s, 1990-01-01, governorate 12, sequence, check digit
GOOD_2000S = "30502280112345"  # 2005-02-28, governorate 01


def arabic(number: str) -> str:
    return "".join(chr(0x0660 + int(d)) for d in number)


def test_good_numbers() -> None:
    assert is_valid(GOOD, today=TODAY)
    assert is_valid(GOOD_2000S, today=TODAY)
    assert birth_date(GOOD) == date(1990, 1, 1)


@pytest.mark.parametrize(
    "number",
    [
        "19001011234567",  # century 1
        "49001011234567",  # century 4
        "29013011234567",  # month 13
        "29002301234567",  # 30 Feb
        "29000001234567",  # day 0
        "32712011234567",  # 2027: in the future
        "29001010534567",  # governorate 05
        "29001019934567",  # governorate 99
        "2900101123456",  # 13 digits
        "290010112345678",  # 15 digits
        "2900101123456x",
        "",
    ],
)
def test_bad_numbers(number: str) -> None:
    assert not is_valid(number, today=TODAY)


def test_arabic_indic_is_normalised_before_checks() -> None:
    assert to_ascii(arabic(GOOD)) == GOOD
    extended = "".join(chr(0x06F0 + int(d)) for d in GOOD)
    assert to_ascii(extended) == GOOD
    assert not is_valid(arabic(GOOD), today=TODAY)  # is_valid wants ASCII


def test_accept_needs_both_sides_to_agree() -> None:
    assert accept(arabic(GOOD), GOOD, today=TODAY) == GOOD
    assert accept(GOOD, GOOD_2000S, today=TODAY) is None  # side mismatch
    assert accept(GOOD, None, today=TODAY) is None
    assert accept(None, GOOD, today=TODAY) is None
    assert accept("19001011234567", "19001011234567", today=TODAY) is None
