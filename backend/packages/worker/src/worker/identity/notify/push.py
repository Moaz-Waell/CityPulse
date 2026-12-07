"""Push sender port (``PUSH_PROVIDER``: ``log`` | ``fcm``, CLAUDE.md §9)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class PushMessage:
    user_id: UUID
    template: str
    title: str
    body: str
    #: FCM ``data`` (strings only): ``template``, ``deep_link`` and the params.
    data: Mapping[str, str] = field(repr=False)


class PushSender(Protocol):
    name: str

    async def send(self, message: PushMessage) -> None:
        """Deliver to every device of the user, or raise (see :class:`SmsSender`)."""
        ...


__all__ = ["PushMessage", "PushSender"]
