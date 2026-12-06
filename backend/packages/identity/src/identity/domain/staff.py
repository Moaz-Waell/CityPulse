"""Staff accounts managed by a MANAGER (SAD Table 4.3 ``/staff``; architecture.md §15).

* Created with an **unusable** password hash and ``kyc_status = VERIFIED`` (e-KYC is for
  citizens only); the staff member sets a password through OTP ``RESET``.
* A manager may not change their own role or deactivate themselves.
* A role change or a deactivation revokes the user's refresh tokens.
* Citizens are not staff: listing skips them, and PATCH on a citizen is ``404``.
"""

from __future__ import annotations

import base64
import binascii
import json
import secrets
from dataclasses import dataclass, field
from datetime import datetime
from typing import Final, Protocol
from uuid import UUID

from identity.domain.ports import AuditLog, Clock, RefreshTokenRepository
from identity.domain.users import (
    STAFF_ROLES,
    KycStatus,
    NewUser,
    Role,
    clean_full_name,
    mask_phone,
)

STAFF_CREATED: Final = "STAFF_CREATED"
STAFF_UPDATED: Final = "STAFF_UPDATED"

DEFAULT_LIMIT: Final = 20
MAX_LIMIT: Final = 100

#: Prefix that can never be produced by Argon2 (``$argon2id$…``): verify always fails.
UNUSABLE_HASH_PREFIX: Final = "!unusable!"


def unusable_password_hash() -> str:
    return UNUSABLE_HASH_PREFIX + secrets.token_urlsafe(24)


@dataclass(frozen=True, slots=True)
class StaffMember:
    id: UUID
    full_name: str
    phone_number: str = field(repr=False)
    role: Role
    is_active: bool
    created_at: datetime


@dataclass(frozen=True, slots=True)
class StaffCursor:
    """Keyset position: list order is ``created_at, id``."""

    created_at: datetime
    id: UUID

    def encode(self) -> str:
        raw = json.dumps({"c": self.created_at.isoformat(), "i": str(self.id)})
        return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")

    @classmethod
    def decode(cls, token: str) -> StaffCursor:
        try:
            padded = token + "=" * (-len(token) % 4)
            data = json.loads(base64.urlsafe_b64decode(padded.encode()))
            created_at = datetime.fromisoformat(data["c"])
            if created_at.utcoffset() is None:
                raise ValueError
            return cls(created_at=created_at, id=UUID(data["i"]))
        except (ValueError, KeyError, TypeError, binascii.Error) as exc:
            raise InvalidCursorError from exc


@dataclass(frozen=True, slots=True)
class StaffPage:
    items: list[StaffMember]
    next_cursor: str | None


class StaffRepository(Protocol):
    async def list_staff(
        self, *, role: Role | None, limit: int, after: StaffCursor | None
    ) -> list[StaffMember]:
        """Staff roles only, ordered by ``created_at, id``, strictly after ``after``."""
        ...

    async def create(self, user: NewUser) -> UUID:
        """Raises ``PhoneAlreadyRegisteredError``."""
        ...

    async def get_member(self, user_id: UUID) -> StaffMember | None:
        """Any role (the caller decides what a citizen means)."""
        ...

    async def update_member(
        self, user_id: UUID, *, role: Role | None, is_active: bool | None
    ) -> StaffMember | None: ...


class StaffError(Exception):
    pass


class InvalidCursorError(StaffError):
    pass


class StaffNotFoundError(StaffError):
    pass


class SelfChangeError(StaffError):
    def __init__(self, field_name: str, message: str) -> None:
        super().__init__(message)
        self.field = field_name
        self.message = message


class StaffService:
    def __init__(
        self,
        *,
        staff: StaffRepository,
        refresh_tokens: RefreshTokenRepository,
        audit: AuditLog,
        clock: Clock,
    ) -> None:
        self._staff = staff
        self._refresh_tokens = refresh_tokens
        self._audit = audit
        self._clock = clock

    async def list_page(self, *, role: Role | None, limit: int, cursor: str | None) -> StaffPage:
        if role is not None and role not in STAFF_ROLES:
            raise ValueError("role must be a staff role")
        limit = max(1, min(limit, MAX_LIMIT))
        after = StaffCursor.decode(cursor) if cursor else None
        rows = await self._staff.list_staff(role=role, limit=limit + 1, after=after)
        items = rows[:limit]
        next_cursor = None
        if len(rows) > limit:
            last = items[-1]
            next_cursor = StaffCursor(last.created_at, last.id).encode()
        return StaffPage(items=items, next_cursor=next_cursor)

    async def create(
        self,
        *,
        actor_id: UUID,
        full_name: str,
        phone_number: str,
        role: Role,
        ip_address: str | None = None,
    ) -> StaffMember:
        """``phone_number`` is E.164. Raises ``PhoneAlreadyRegisteredError``."""
        if role not in STAFF_ROLES:
            raise ValueError("role must be a staff role")
        user_id = await self._staff.create(
            NewUser(
                id=None,
                phone_number=phone_number,
                full_name=clean_full_name(full_name),
                password_hash=unusable_password_hash(),
                role=role,
                kyc_status=KycStatus.VERIFIED,
            )
        )
        member = await self._staff.get_member(user_id)
        if member is None:  # pragma: no cover - just inserted
            raise RuntimeError("created staff member not found")
        await self._audit.record(
            STAFF_CREATED,
            actor_id=actor_id,
            target_type="user",
            target_id=str(user_id),
            ip_address=ip_address,
            details={"role": role.value, "phone": mask_phone(phone_number)},
        )
        return member

    async def update(
        self,
        *,
        actor_id: UUID,
        user_id: UUID,
        role: Role | None,
        is_active: bool | None,
        ip_address: str | None = None,
    ) -> StaffMember:
        if role is not None and role not in STAFF_ROLES:
            raise ValueError("role must be a staff role")
        current = await self._staff.get_member(user_id)
        if current is None or current.role not in STAFF_ROLES:
            raise StaffNotFoundError
        if user_id == actor_id:
            if role is not None and role != current.role:
                raise SelfChangeError("role", "You cannot change your own role.")
            if is_active is False:
                raise SelfChangeError("is_active", "You cannot deactivate your own account.")

        updated = await self._staff.update_member(user_id, role=role, is_active=is_active)
        if updated is None:  # pragma: no cover - deleted in between (users are never deleted)
            raise StaffNotFoundError
        role_changed = updated.role != current.role
        deactivated = current.is_active and not updated.is_active
        revoked = 0
        if role_changed or deactivated:
            revoked = await self._refresh_tokens.revoke_all(user_id, self._clock.now())
        await self._audit.record(
            STAFF_UPDATED,
            actor_id=actor_id,
            target_type="user",
            target_id=str(user_id),
            ip_address=ip_address,
            details={
                "role_from": current.role.value,
                "role_to": updated.role.value,
                "is_active": updated.is_active,
                "revoked_tokens": revoked,
            },
        )
        return updated
