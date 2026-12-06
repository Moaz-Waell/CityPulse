"""National ID number rules (ADR-014 §3, §4). Pure Python: runs in CI without the ``cv`` extra.

Layout of the 14 digits: century (``2`` = 1900s, ``3`` = 2000s) · YYMMDD date of birth ·
governorate code (2 digits) · sequence (4) · check digit (1). The real check-digit algorithm is
not public, so digit 14 is **not** validated. A number is accepted only if it passes every rule and
both card sides agree; anything else ends as ``ID_UNREADABLE``.

Never log a number, not even a part of it.
"""

from __future__ import annotations

from datetime import date
from typing import Final

ARABIC_INDIC: Final = "".join(chr(0x0660 + i) for i in range(10))
EXTENDED_ARABIC_INDIC: Final = "".join(chr(0x06F0 + i) for i in range(10))
_TO_ASCII: Final = str.maketrans(ARABIC_INDIC + EXTENDED_ARABIC_INDIC, "0123456789" * 2)

LENGTH: Final = 14
#: Governorate codes of the National ID (digits 8-9); 88 = born abroad.
GOVERNORATES: Final = frozenset(
    {"01", "02", "03", "04", "11", "12", "13", "14", "15", "16", "17", "18", "19",
     "21", "22", "23", "24", "25", "26", "27", "28", "29", "31", "32", "33", "34",
     "35", "88"}
)  # fmt: skip
_CENTURY: Final = {"2": 1900, "3": 2000}


def to_ascii(number: str) -> str:
    """Arabic-Indic / Extended Arabic-Indic digits → ASCII ``0-9`` (other characters unchanged)."""
    return number.translate(_TO_ASCII)


def birth_date(number: str) -> date | None:
    """Date of birth encoded in an ASCII number, or ``None`` if it is not a real date."""
    base = _CENTURY.get(number[:1])
    if base is None or len(number) < 7 or not number[1:7].isdigit():
        return None
    try:
        return date(base + int(number[1:3]), int(number[3:5]), int(number[5:7]))
    except ValueError:
        return None


def is_valid(number: str, *, today: date | None = None) -> bool:
    """Structure check of one ASCII number (length, century, real past date, governorate)."""
    if len(number) != LENGTH or not number.isascii() or not number.isdigit():
        return False
    born = birth_date(number)
    if born is None or born > (today or date.today()):
        return False
    return number[7:9] in GOVERNORATES


def accept(front: str | None, back: str | None, *, today: date | None = None) -> str | None:
    """The ASCII number if both sides were read, agree and pass :func:`is_valid`; else ``None``."""
    if front is None or back is None:
        return None
    front, back = to_ascii(front), to_ascii(back)
    if front != back or not is_valid(front, today=today):
        return None
    return front
