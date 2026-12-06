"""Password policy for accounts created by Identity (seed, ``create-staff``; sign-up in P2-01).

Login never applies the policy: it only verifies the stored hash.
"""

from __future__ import annotations

from typing import Final

MIN_LENGTH: Final = 8
MAX_LENGTH: Final = 128


class WeakPasswordError(ValueError):
    """The password breaks the policy. ``reason`` is a short English sentence, never the value."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def check_password_policy(password: str) -> None:
    """8-128 characters, at least one letter and one digit, not only whitespace."""
    if not MIN_LENGTH <= len(password) <= MAX_LENGTH:
        raise WeakPasswordError(f"must be {MIN_LENGTH}-{MAX_LENGTH} characters long")
    if not password.strip():
        raise WeakPasswordError("must not be only whitespace")
    if not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
        raise WeakPasswordError("must contain at least one letter and one digit")
