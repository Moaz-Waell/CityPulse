"""PostgreSQL persistence of ``users`` and ``refresh_tokens`` (SQLAlchemy 2.x async, P1-01 models).

Each method is one transaction. Refresh-token rotation is a conditional ``UPDATE … RETURNING``
(only an active, unexpired token can be rotated), so two concurrent refreshes with the same token
cannot both succeed: the loser sees ``REVOKED`` and triggers the reuse rule.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from identity.adapters.models import RefreshToken
from identity.adapters.models import User as UserRow
from identity.domain.ports import Rotation, RotationStatus
from identity.domain.users import KycStatus, Role, User


class PhoneAlreadyRegisteredError(Exception):
    """``users.phone_number`` is unique."""


def _to_user(row: UserRow) -> User:
    return User(
        id=row.id,
        phone_number=row.phone_number,
        full_name=row.full_name,
        password_hash=row.password_hash,
        role=Role(row.role),
        kyc_status=KycStatus(row.kyc_status),
        is_active=row.is_active,
        address=None,  # address read model arrives with P2-01 (PUT /me/address)
    )


@dataclass(frozen=True, slots=True)
class NewUser:
    """A user to write from the CLI / seed. ``password_hash`` is already Argon2id."""

    id: UUID | None
    phone_number: str
    full_name: str
    password_hash: str
    role: Role
    kyc_status: KycStatus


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
