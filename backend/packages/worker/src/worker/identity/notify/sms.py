"""SMS sender port (``SMS_PROVIDER``: ``console`` | ``android_gateway``, CLAUDE.md §9)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True, slots=True)
class SmsMessage:
    """One rendered SMS. Every field except ``template`` is personal data: never log it."""

    template: str
    phone_number: str = field(repr=False)  # E.164
    text: str = field(repr=False)
    #: Set only for OTP templates, so the local console sender can print the code (§9).
    otp_code: str | None = field(default=None, repr=False)


class SmsSender(Protocol):
    name: str

    async def send(self, message: SmsMessage) -> None:
        """Deliver or raise (TransientError / CircuitOpenError / ProviderUnavailableError →
        retried by the runtime; PermanentError → dead-lettered at once)."""
        ...


def mask_phone(phone_number: str) -> str:
    """``+201012345678`` → ``+20…78``: only the country code and the last two digits."""
    if len(phone_number) <= 5:
        return "…"
    return f"{phone_number[:3]}…{phone_number[-2:]}"


__all__ = ["SmsMessage", "SmsSender", "mask_phone"]
