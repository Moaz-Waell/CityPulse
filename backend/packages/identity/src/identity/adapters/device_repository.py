"""PostgreSQL persistence of ``device_tokens`` (architecture.md §4.1). Imported by the worker's
``notify.outbound`` consumer (P2-03): keep the four method names and signatures.

Tokens are never logged.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from identity.adapters.models import DeviceToken as DeviceTokenRow
from identity.domain.devices import DeviceToken


class DeviceTokenRepository:
    """Implements ``identity.domain.devices.DeviceTokens``."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def upsert(self, user_id: UUID, fcm_token: str, platform: str) -> None:
        """Insert, or move the token to ``user_id`` (the device changed hands / accounts)."""
        stmt = insert(DeviceTokenRow).values(
            user_id=user_id, fcm_token=fcm_token, platform=platform
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=[DeviceTokenRow.fcm_token],
            set_={
                "user_id": stmt.excluded.user_id,
                "platform": stmt.excluded.platform,
                "updated_at": func.now(),
            },
        )
        async with self._sessions.begin() as session:
            await session.execute(stmt)

    async def delete_for_user(self, user_id: UUID, fcm_token: str) -> None:
        async with self._sessions.begin() as session:
            await session.execute(
                delete(DeviceTokenRow).where(
                    DeviceTokenRow.fcm_token == fcm_token, DeviceTokenRow.user_id == user_id
                )
            )

    async def list_for_user(self, user_id: UUID) -> list[DeviceToken]:
        async with self._sessions() as session:
            rows = (
                await session.execute(
                    select(DeviceTokenRow.fcm_token, DeviceTokenRow.platform)
                    .where(DeviceTokenRow.user_id == user_id)
                    .order_by(DeviceTokenRow.updated_at.desc())
                )
            ).all()
        return [DeviceToken(fcm_token=r.fcm_token, platform=r.platform) for r in rows]

    async def delete_token(self, fcm_token: str) -> None:
        async with self._sessions.begin() as session:
            await session.execute(
                delete(DeviceTokenRow).where(DeviceTokenRow.fcm_token == fcm_token)
            )
