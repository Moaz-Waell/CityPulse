"""Fakes shared by the notify tests (P2-03). No network, no Redis, no database."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import pytest

from identity.domain.devices import DeviceToken
from identity.domain.users import KycStatus, Role, User
from worker.identity.notify.push import PushMessage
from worker.identity.notify.sms import SmsMessage
from worker.runtime import HandlerContext


class FakeRedis:
    """The subset of ``redis.asyncio.Redis`` the notify handler uses."""

    def __init__(self) -> None:
        self.keys: dict[str, tuple[str, int | None]] = {}
        self.deleted: list[tuple[str, str]] = []

    async def exists(self, *names: str) -> int:
        return sum(1 for n in names if n in self.keys)

    async def set(self, name: str, value: str, *, nx: bool = False, ex: int | None = None) -> bool:
        if nx and name in self.keys:
            return False
        self.keys[name] = (value, ex)
        return True

    async def xdel(self, stream: str, *ids: str) -> int:
        self.deleted += [(stream, i) for i in ids]
        return len(ids)


class FakeUsers:
    def __init__(self, *users: User) -> None:
        self.by_id = {u.id: u for u in users}
        self.asked: list[UUID] = []

    async def get_by_id(self, user_id: UUID) -> User | None:
        self.asked.append(user_id)
        return self.by_id.get(user_id)


class FakeTokens:
    def __init__(self, tokens: dict[UUID, list[str]] | None = None) -> None:
        self.tokens = tokens or {}
        self.deleted: list[str] = []

    async def list_for_user(self, user_id: UUID) -> list[DeviceToken]:
        return [DeviceToken(fcm_token=t, platform="ANDROID") for t in self.tokens.get(user_id, [])]

    async def delete_token(self, fcm_token: str) -> None:
        self.deleted.append(fcm_token)


class RecordingSms:
    name = "recording"

    def __init__(self, error: Exception | None = None) -> None:
        self.sent: list[SmsMessage] = []
        self.error = error

    async def send(self, message: SmsMessage) -> None:
        if self.error is not None:
            raise self.error
        self.sent.append(message)


class RecordingPush:
    name = "recording"

    def __init__(self) -> None:
        self.sent: list[PushMessage] = []

    async def send(self, message: PushMessage) -> None:
        self.sent.append(message)


def make_user(user_id: UUID, *, phone: str = "+201012345699", active: bool = True) -> User:
    return User(
        id=user_id,
        phone_number=phone,
        full_name="Nour Citizen",
        password_hash="x",
        role=Role.CITIZEN,
        kyc_status=KycStatus.UNVERIFIED,
        is_active=active,
    )


def make_ctx(redis: FakeRedis, entry_id: str = "1700000000000-0") -> HandlerContext:
    anything: Any = None
    fake: Any = redis
    return HandlerContext(
        engine=anything, redis=fake, logger=logging.getLogger("t"), entry_id=entry_id
    )


def raw_log_text(caplog: pytest.LogCaptureFixture) -> str:
    """Every message and every attribute of every captured record, **before** any formatter
    (the JSON formatter would hide leaks of ``+20…`` numbers and ``code``/``token`` keys)."""
    return "\n".join(f"{r.getMessage()} {vars(r)!r}" for r in caplog.records)


@dataclass(frozen=True)
class Fakes:
    """Handed to tests by the ``fx`` fixture (``--import-mode=importlib`` cannot import
    conftest from a test module)."""

    Redis: type[FakeRedis] = FakeRedis
    Users: type[FakeUsers] = FakeUsers
    Tokens: type[FakeTokens] = FakeTokens
    Sms: type[RecordingSms] = RecordingSms
    Push: type[RecordingPush] = RecordingPush
    user: Callable[..., User] = make_user
    ctx: Callable[..., HandlerContext] = make_ctx
    raw_logs: Callable[[pytest.LogCaptureFixture], str] = raw_log_text


@pytest.fixture
def fx(caplog: pytest.LogCaptureFixture) -> Fakes:
    caplog.set_level(logging.DEBUG)
    return Fakes()
