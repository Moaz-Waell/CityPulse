"""``SMS_PROVIDER=console``: the development sender (CLAUDE.md §9).

With ``APP_ENV=local`` an OTP is printed as ``OTP for +20…78: 123456`` so a developer can sign
up without a phone. That line goes straight to stdout and is flushed: the JSON log formatter
redacts ``code`` on purpose, and this is the one place allowed to show it
(``citypulse_common.logging``). Any other environment, and every non-OTP SMS, only logs
``sms sent (console)`` with the template name.
"""

from __future__ import annotations

import logging
import sys
from typing import TextIO

from worker.identity.notify.sms import SmsMessage, mask_phone

logger = logging.getLogger("worker.identity.notify")


class ConsoleSmsSender:
    name = "console"

    def __init__(self, *, is_local: bool, stream: TextIO | None = None) -> None:
        self._is_local = is_local
        self._stream = stream

    async def send(self, message: SmsMessage) -> None:
        if self._is_local and message.otp_code is not None:
            stream = self._stream or sys.stdout
            stream.write(f"OTP for {mask_phone(message.phone_number)}: {message.otp_code}\n")
            stream.flush()
            return
        logger.info("sms sent (console)", extra={"template": message.template})


__all__ = ["ConsoleSmsSender"]
