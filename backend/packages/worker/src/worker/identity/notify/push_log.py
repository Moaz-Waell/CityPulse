"""``PUSH_PROVIDER=log``: logs the template and the user id only (no title, body or params)."""

from __future__ import annotations

import logging

from worker.identity.notify.push import PushMessage

logger = logging.getLogger("worker.identity.notify")


class LogPushSender:
    name = "log"

    async def send(self, message: PushMessage) -> None:
        logger.info(
            "push sent (log)",
            extra={"template": message.template, "user_id": str(message.user_id)},
        )


__all__ = ["LogPushSender"]
