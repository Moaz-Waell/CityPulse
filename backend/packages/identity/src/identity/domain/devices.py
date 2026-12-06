"""FCM device tokens (FR-11 push prerequisite; SAD Table 4.3 ``/me/devices``).

``DeviceToken`` and the :class:`DeviceTokens` port are imported by the worker's notify consumer
(P2-03). Tokens are secrets for push delivery: never logged, never returned to another user.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Final, Protocol
from uuid import UUID

PLATFORMS: Final = frozenset({"ANDROID", "IOS"})


@dataclass(frozen=True, slots=True)
class DeviceToken:
    fcm_token: str = field(repr=False)
    platform: str


class DeviceTokens(Protocol):
    """Implemented by ``identity.adapters.device_repository.DeviceTokenRepository``."""

    async def upsert(self, user_id: UUID, fcm_token: str, platform: str) -> None:
        """Insert, or move an existing token to ``user_id`` (one token = one device)."""
        ...

    async def delete_for_user(self, user_id: UUID, fcm_token: str) -> None:
        """Delete only the caller's own row; idempotent."""
        ...

    async def list_for_user(self, user_id: UUID) -> list[DeviceToken]: ...

    async def delete_token(self, fcm_token: str) -> None:
        """Delete a dead token whoever owns it (FCM said UNREGISTERED)."""
        ...


class DeviceService:
    def __init__(self, tokens: DeviceTokens) -> None:
        self._tokens = tokens

    async def register(self, user_id: UUID, fcm_token: str, platform: str) -> None:
        if platform not in PLATFORMS:
            raise ValueError("platform must be ANDROID or IOS")
        await self._tokens.upsert(user_id, fcm_token, platform)

    async def unregister(self, user_id: UUID, fcm_token: str) -> None:
        await self._tokens.delete_for_user(user_id, fcm_token)
