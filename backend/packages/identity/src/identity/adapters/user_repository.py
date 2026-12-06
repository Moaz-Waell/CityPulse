"""PostgreSQL persistence of ``users`` and ``refresh_tokens`` (SQLAlchemy 2.x async, P1-01 models).

Each method is one transaction. Refresh-token rotation is a conditional ``UPDATE … RETURNING``
(only an active, unexpired token can be rotated), so two concurrent refreshes with the same token
cannot both succeed: the loser sees ``REVOKED`` and triggers the reuse rule.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from identity.adapters.models import RefreshToken
from identity.adapters.models import User as UserRow
from identity.domain.address import HomeAddress
from identity.domain.ports import Rotation, RotationStatus
from identity.domain.staff import StaffCursor, StaffMember
from identity.domain.users import (
    STAFF_ROLES,
    KycStatus,
    NewUser,
    PhoneAlreadyRegisteredError,
    Role,
    User,
)

__all__ = [
    "NewUser",
    "PhoneAlreadyRegisteredError",
    "SqlRefreshTokenRepository",
    "SqlUserRepository",
]

_STAFF_ROLE_VALUES = sorted(r.value for r in STAFF_ROLES)


def _address(row: UserRow) -> dict[str, Any] | None:
    """``home_lat/home_lng`` + ``address_details`` → the API ``address`` object (or None)."""
    if row.home_lat is None or row.home_lng is None or not row.address_details:
        return None
    details = row.address_details
    return HomeAddress(
        lat=float(row.home_lat),
        lng=float(row.home_lng),
        governorate=str(details.get("governorate") or ""),
        district=str(details.get("district") or ""),
        street=str(details.get("street") or ""),
        building=str(details.get("building") or ""),
        floor=details.get("floor"),
        apartment=details.get("apartment"),
    ).to_view()


def _to_member(row: UserRow) -> StaffMember:
    return StaffMember(
        id=row.id,
        full_name=row.full_name,
        phone_number=row.phone_number,
        role=Role(row.role),
        is_active=row.is_active,
        created_at=row.created_at,
    )


def _to_user(row: UserRow) -> User:
    return User(
        id=row.id,
        phone_number=row.phone_number,
        full_name=row.full_name,
        password_hash=row.password_hash,
        role=Role(row.role),
        kyc_status=KycStatus(row.kyc_status),
        is_active=row.is_active,
        address=_address(row),
    )


class SqlUserRepository:
    """Implements ``identity.domain.ports.UserRepository`` (+ CLI writes)."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def get_by_phone(self, phone_number: str) -> User | None:
        async with self._sessions() as session:
            row = await session.scalar(select(UserRow).where(UserRow.phone_number == phone_number))
            return _to_user(row) if row else None

    async def get_by_id(self, user_id: UUID) -> User | None:
        async with self._sessions() as session:
            row = await session.get(UserRow, user_id)
            return _to_user(row) if row else None

    async def upsert_seed_users(self, users: Sequence[NewUser]) -> int:
        """Insert or update by fixed id (role, kyc_status, full_name, phone, password; active)."""
        if not users:
            return 0
        values = [
            {
                "id": u.id,
                "phone_number": u.phone_number,
                "full_name": u.full_name,
                "password_hash": u.password_hash,
                "role": u.role.value,
                "kyc_status": u.kyc_status.value,
                "is_active": True,
            }
            for u in users
        ]
        stmt = insert(UserRow).values(values)
        stmt = stmt.on_conflict_do_update(
            index_elements=[UserRow.id],
            set_={
                "phone_number": stmt.excluded.phone_number,
                "full_name": stmt.excluded.full_name,
                "password_hash": stmt.excluded.password_hash,
                "role": stmt.excluded.role,
                "kyc_status": stmt.excluded.kyc_status,
                "is_active": True,
                # ON CONFLICT DO UPDATE does not fire the ORM onupdate: set it explicitly.
                "updated_at": func.now(),
            },
        )
        try:
            async with self._sessions.begin() as session:
                result = await session.execute(stmt)
        except IntegrityError as exc:  # a manifest phone belongs to another (non-seed) user
            raise PhoneAlreadyRegisteredError from exc
        return int(getattr(result, "rowcount", len(values)) or 0)

    async def create(self, user: NewUser) -> UUID:
        row = UserRow(
            phone_number=user.phone_number,
            full_name=user.full_name,
            password_hash=user.password_hash,
            role=user.role.value,
            kyc_status=user.kyc_status.value,
            phone_verified_at=user.phone_verified_at,
            is_active=True,
        )
        if user.id is not None:
            row.id = user.id
        try:
            async with self._sessions.begin() as session:
                session.add(row)
                await session.flush()
                return row.id
        except IntegrityError as exc:
            raise PhoneAlreadyRegisteredError from exc

    async def set_password_hash(self, user_id: UUID, password_hash: str) -> bool:
        async with self._sessions.begin() as session:
            found = await session.scalar(
                update(UserRow)
                .where(UserRow.id == user_id)
                .values(password_hash=password_hash, updated_at=func.now())
                .returning(UserRow.id)
            )
        return found is not None

    async def set_home_address(self, user_id: UUID, address: HomeAddress) -> bool:
        async with self._sessions.begin() as session:
            found = await session.scalar(
                update(UserRow)
                .where(UserRow.id == user_id)
                .values(
                    home_lat=Decimal(str(address.lat)),
                    home_lng=Decimal(str(address.lng)),
                    address_details=address.details(),
                    updated_at=func.now(),
                )
                .returning(UserRow.id)
            )
        return found is not None

    # ------------------------------------------------------------------ staff (MANAGER)
    async def list_staff(
        self, *, role: Role | None, limit: int, after: StaffCursor | None
    ) -> list[StaffMember]:
        stmt = select(UserRow).where(UserRow.role.in_(_STAFF_ROLE_VALUES))
        if role is not None:
            stmt = stmt.where(UserRow.role == role.value)
        if after is not None:
            stmt = stmt.where(
                or_(
                    UserRow.created_at > after.created_at,
                    and_(UserRow.created_at == after.created_at, UserRow.id > after.id),
                )
            )
        stmt = stmt.order_by(UserRow.created_at, UserRow.id).limit(limit)
        async with self._sessions() as session:
            rows = (await session.scalars(stmt)).all()
        return [_to_member(r) for r in rows]

    async def get_member(self, user_id: UUID) -> StaffMember | None:
        async with self._sessions() as session:
            row = await session.get(UserRow, user_id)
            return _to_member(row) if row else None

    async def update_member(
        self, user_id: UUID, *, role: Role | None, is_active: bool | None
    ) -> StaffMember | None:
        values: dict[str, Any] = {"updated_at": func.now()}
        if role is not None:
            values["role"] = role.value
        if is_active is not None:
            values["is_active"] = is_active
        async with self._sessions.begin() as session:
            row = await session.scalar(
                update(UserRow).where(UserRow.id == user_id).values(**values).returning(UserRow)
            )
            return _to_member(row) if row else None


class SqlRefreshTokenRepository:
    """Implements ``identity.domain.ports.RefreshTokenRepository`` (hashes only)."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def add(self, user_id: UUID, token_hash: str, expires_at: datetime) -> None:
        async with self._sessions.begin() as session:
            session.add(RefreshToken(user_id=user_id, token_hash=token_hash, expires_at=expires_at))

    async def rotate(
        self, old_hash: str, new_hash: str, new_expires_at: datetime, now: datetime
    ) -> Rotation:
        async with self._sessions.begin() as session:
            user_id = await session.scalar(
                update(RefreshToken)
                .where(
                    RefreshToken.token_hash == old_hash,
                    RefreshToken.revoked_at.is_(None),
                    RefreshToken.expires_at > now,
                )
                .values(revoked_at=now)
                .returning(RefreshToken.user_id)
            )
            if user_id is not None:
                session.add(
                    RefreshToken(user_id=user_id, token_hash=new_hash, expires_at=new_expires_at)
                )
                return Rotation(RotationStatus.ROTATED, user_id)

            existing = (
                await session.execute(
                    select(RefreshToken.user_id, RefreshToken.revoked_at).where(
                        RefreshToken.token_hash == old_hash
                    )
                )
            ).first()
        if existing is None:
            return Rotation(RotationStatus.UNKNOWN)
        if existing.revoked_at is not None:
            return Rotation(RotationStatus.REVOKED, existing.user_id)
        return Rotation(RotationStatus.EXPIRED, existing.user_id)

    async def revoke(self, user_id: UUID, token_hash: str, now: datetime) -> None:
        async with self._sessions.begin() as session:
            await session.execute(
                update(RefreshToken)
                .where(
                    RefreshToken.token_hash == token_hash,
                    RefreshToken.user_id == user_id,
                    RefreshToken.revoked_at.is_(None),
                )
                .values(revoked_at=now)
            )

    async def revoke_all(self, user_id: UUID, now: datetime) -> int:
        async with self._sessions.begin() as session:
            result = await session.execute(
                update(RefreshToken)
                .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
                .values(revoked_at=now)
            )
        return int(getattr(result, "rowcount", 0) or 0)
