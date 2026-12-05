"""Insert-only ``audit_log`` writer (architecture.md §4.1). One committed row per call, so a row
written on a failed login survives the 401 that follows."""

from __future__ import annotations

import ipaddress
from collections.abc import Mapping
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from identity.adapters.models import AuditLog as AuditLogRow


def _valid_ip(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:  # e.g. "testclient": the INET column would reject it
        return None


class SqlAuditLog:
    """Implements ``identity.domain.ports.AuditLog``."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def record(
        self,
        action: str,
        *,
        actor_id: UUID | None,
        target_type: str,
        target_id: str | None,
        ip_address: str | None,
        details: Mapping[str, Any],
    ) -> None:
        async with self._sessions.begin() as session:
            session.add(
                AuditLogRow(
                    actor_id=actor_id,
                    action=action,
                    target_type=target_type,
                    target_id=target_id,
                    ip_address=_valid_ip(ip_address),
                    details={k: v for k, v in details.items() if v is not None} or None,
                )
            )
