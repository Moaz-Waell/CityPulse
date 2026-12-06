"""User entity, roles, KYC status and phone-number rules (SAD Table 3.15, architecture.md §4.1)."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any, Final
from uuid import UUID


class Role(StrEnum):
    CITIZEN = "CITIZEN"
    DISPATCHER = "DISPATCHER"
    WORKER = "WORKER"
    MANAGER = "MANAGER"


#: Roles created only through the seed manifest or ``identity.cli create-staff`` (D-M3-3).
STAFF_ROLES: Final = frozenset({Role.DISPATCHER, Role.WORKER, Role.MANAGER})


class KycStatus(StrEnum):
    UNVERIFIED = "UNVERIFIED"
    PENDING = "PENDING"
    VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"


@dataclass(frozen=True, slots=True)
class User:
    """A row of ``users``. ``phone_number`` (E.164) and ``password_hash`` stay out of ``repr``."""

    id: UUID
    phone_number: str = field(repr=False)
    full_name: str
    password_hash: str = field(repr=False)
    role: Role
    kyc_status: KycStatus
    is_active: bool
    address: Mapping[str, Any] | None = None


class InvalidPhoneNumberError(ValueError):
    """Not an Egyptian mobile number. The message never repeats the input."""

    def __init__(self) -> None:
        super().__init__("not an Egyptian mobile number (expected 01xxxxxxxxx or +201xxxxxxxxx)")


# Egyptian mobile: 1 + operator digit (0 Vodafone, 1 Etisalat, 2 Orange, 5 WE) + 8 digits.
# ASCII digits only: `\d` also matches Arabic-Indic digits (١٢٣), which the mobile client rejects.
_NATIONAL = re.compile(r"1[0125][0-9]{8}")
_SEPARATORS = re.compile(r"[\s\-().]")


def normalize_phone(raw: str) -> str:
    """E.164: ``01xxxxxxxxx`` / ``00201…`` / ``201…`` / ``+201…`` → ``+201xxxxxxxxx``."""
    digits = _SEPARATORS.sub("", raw.strip())
    if digits.startswith("+20"):
        national = digits[3:]
    elif digits.startswith("0020"):
        national = digits[4:]
    elif digits.startswith("20") and len(digits) == 12:
        national = digits[2:]
    elif digits.startswith("0"):
        national = digits[1:]
    else:
        national = digits
    if not _NATIONAL.fullmatch(national):
        raise InvalidPhoneNumberError
    return "+20" + national


def mask_phone(e164: str) -> str:
    """``+201000000001`` → ``+20********01``: safe for logs, audit details and CLI output."""
    if len(e164) <= 5:
        return "*" * len(e164)
    return e164[:3] + "*" * (len(e164) - 5) + e164[-2:]


class PhoneAlreadyRegisteredError(Exception):
    """``users.phone_number`` is unique (sign-up race, staff creation, seed clash)."""


@dataclass(frozen=True, slots=True)
class NewUser:
    """A user to insert. ``password_hash`` is already Argon2id (or deliberately unusable)."""

    id: UUID | None
    phone_number: str = field(repr=False)
    full_name: str
    password_hash: str = field(repr=False)
    role: Role
    kyc_status: KycStatus
    phone_verified_at: datetime | None = None


FULL_NAME_MIN: Final = 2
FULL_NAME_MAX: Final = 100


class InvalidFullNameError(ValueError):
    def __init__(self) -> None:
        super().__init__(f"must be {FULL_NAME_MIN}-{FULL_NAME_MAX} characters after trimming")


def clean_full_name(raw: str) -> str:
    """Trim; 2-100 characters (sign-up and staff creation)."""
    name = raw.strip()
    if not FULL_NAME_MIN <= len(name) <= FULL_NAME_MAX:
        raise InvalidFullNameError
    return name
