"""``python -m identity.cli`` seed-users / create-staff against PostgreSQL (task P1-03 R4, R6)."""

from __future__ import annotations

import io
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from identity import cli
from identity.adapters.audit_log import SqlAuditLog
from identity.adapters.password_hasher import Argon2PasswordHasher
from identity.adapters.token_signer import RsaTokenSigner
from identity.adapters.user_repository import SqlRefreshTokenRepository, SqlUserRepository
from identity.config import Settings
from identity.domain.session import SessionService

REPO = Path(__file__).resolve().parents[4]
MANIFEST = REPO / "infra" / "seed" / "seed_manifest.json"
DEFAULT = "CityPulse-dev-2026"
FAST = {"argon2_time_cost": 1, "argon2_memory_cost_kib": 1024, "argon2_parallelism": 1}


def settings(**values: Any) -> Settings:
    return Settings(**{**FAST, **values})


@pytest.fixture(scope="module")
def identity_url(postgres: Any) -> str:
    db = postgres.package("identity")
    db.alembic(command.upgrade, "head")
    url: str = db.url("identity_svc")
    return url


@pytest.fixture
def manifest_users() -> list[dict[str, Any]]:
    users: list[dict[str, Any]] = json.loads(MANIFEST.read_text(encoding="utf-8"))["users"]
    return users


class Clock:
    def now(self) -> Any:
        from datetime import UTC, datetime

        return datetime.now(UTC)


async def _count(url: str, sql: str, **params: Any) -> Any:
    engine = create_async_engine(url)
    try:
        async with engine.connect() as conn:
            return (await conn.execute(text(sql), params)).scalar()
    finally:
        await engine.dispose()


# ---------------------------------------------------------------- pure checks (no database)
def test_manifest_users_parse() -> None:
    users = cli.load_seed_users(MANIFEST)
    assert len(users) == 10
    assert {u.role for u in users} == {"CITIZEN", "DISPATCHER", "WORKER", "MANAGER"}


def test_default_password_refused_outside_local() -> None:
    with pytest.raises(cli.CliError, match="refusing the default SEED_USER_PASSWORD"):
        cli.seed_password(settings(app_env="demo"))
    with pytest.raises(cli.CliError, match="refusing"):
        cli.seed_password(settings(app_env="demo", seed_user_password=DEFAULT))
    assert cli.seed_password(settings(app_env="demo", seed_user_password="Private-2027x")) == (
        "Private-2027x"
    )
    assert cli.seed_password(settings(app_env="local")) == DEFAULT


def test_main_exits_1_with_clear_message(capsys: pytest.CaptureFixture[str]) -> None:
    code = cli.main(["seed-users", "--manifest", str(MANIFEST)], settings(app_env="demo"))
    assert code == 1
    err = capsys.readouterr().err
    assert "refusing the default SEED_USER_PASSWORD" in err
    assert DEFAULT not in err


def test_weak_seed_password_is_refused() -> None:
    with pytest.raises(cli.CliError, match="SEED_USER_PASSWORD must"):
        cli.seed_password(settings(seed_user_password="short"))


def test_bad_manifest(tmp_path: Path) -> None:
    with pytest.raises(cli.CliError, match="not found"):
        cli.load_seed_users(tmp_path / "missing.json")
    (tmp_path / "bad.json").write_text('{"users": [{"id": "x"}]}')
    with pytest.raises(cli.CliError, match="invalid"):
        cli.load_seed_users(tmp_path / "bad.json")


@pytest.mark.parametrize(
    ("role", "name", "phone", "message"),
    [
        ("CITIZEN", "A", "01000000099", "--role"),
        ("WORKER", " ", "01000000099", "--name"),
        ("WORKER", "Ok", "12345", "--phone"),
    ],
)
async def test_create_staff_validates_input(role: str, name: str, phone: str, message: str) -> None:
    with pytest.raises(cli.CliError, match=message):
        await cli.create_staff(role, name, phone, settings(), read_password=lambda _: "x")


async def test_create_staff_checks_password_policy_and_repeat() -> None:
    with pytest.raises(cli.CliError, match="password must"):
        await cli.create_staff(
            "WORKER", "W", "01011111111", settings(), read_password=lambda _: "x"
        )
    answers: Iterator[str] = iter(["Good-pass-1", "Other-pass-1"])
    with pytest.raises(cli.CliError, match="do not match"):
        await cli.create_staff(
            "WORKER", "W", "01011111111", settings(), read_password=lambda _: next(answers)
        )


# ---------------------------------------------------------------- against PostgreSQL
async def test_seed_users_is_idempotent_and_never_prints_secrets(
    identity_url: str, manifest_users: list[dict[str, Any]]
) -> None:
    ids = [u["id"] for u in manifest_users]
    s = settings(seed_user_password=DEFAULT)
    for _ in range(2):
        out = io.StringIO()
        assert await cli.seed_users(MANIFEST, s, database_url=identity_url, out=out) == 10
        printed = out.getvalue()
        assert "10 users upserted" in printed
        assert DEFAULT not in printed
        assert "+20" not in printed
        assert all(u["phone_number"] not in printed for u in manifest_users)

    count = await _count(
        identity_url,
        "SELECT count(*) FROM users WHERE id = ANY(CAST(:ids AS uuid[])) AND is_active",
        ids=ids,
    )
    assert count == 10
    manager = next(u for u in manifest_users if u["role"] == "MANAGER")
    row_role = await _count(
        identity_url, "SELECT role::text FROM users WHERE id = CAST(:i AS uuid)", i=manager["id"]
    )
    assert row_role == "MANAGER"


async def test_seed_user_can_log_in(
    identity_url: str, manifest_users: list[dict[str, Any]], rsa_key: RSAPrivateKey
) -> None:
    await cli.seed_users(
        MANIFEST, settings(seed_user_password=DEFAULT), database_url=identity_url, out=io.StringIO()
    )
    engine = create_async_engine(identity_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        svc = SessionService(
            users=SqlUserRepository(sessions),
            refresh_tokens=SqlRefreshTokenRepository(sessions),
            issuer=RsaTokenSigner(rsa_key),
            hasher=Argon2PasswordHasher(time_cost=1, memory_cost_kib=1024, parallelism=1),
            audit=SqlAuditLog(sessions),
            clock=Clock(),
        )
        manager = next(u for u in manifest_users if u["role"] == "MANAGER")
        result = await svc.login("0" + manager["phone_number"][3:], DEFAULT)
        assert str(result.user.id) == manager["id"]
        assert result.user.role.value == "MANAGER"
    finally:
        await engine.dispose()


async def test_seed_reactivates_and_restores_a_changed_seed_user(
    identity_url: str, manifest_users: list[dict[str, Any]]
) -> None:
    s = settings(seed_user_password=DEFAULT)
    await cli.seed_users(MANIFEST, s, database_url=identity_url, out=io.StringIO())
    worker = next(u for u in manifest_users if u["role"] == "WORKER")
    engine = create_async_engine(identity_url)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE users SET is_active = false, full_name = 'Changed', "
                    "updated_at = now() - interval '1 day' WHERE id = CAST(:i AS uuid)"
                ),
                {"i": worker["id"]},
            )
    finally:
        await engine.dispose()
    await cli.seed_users(MANIFEST, s, database_url=identity_url, out=io.StringIO())
    row = await _count(
        identity_url,
        "SELECT (is_active AND full_name = :n AND updated_at > now() - interval '1 minute') "
        "FROM users WHERE id = CAST(:i AS uuid)",
        i=worker["id"],
        n=worker["full_name"],
    )
    assert row is True


async def test_create_staff_creates_and_rejects_duplicates(identity_url: str) -> None:
    out = io.StringIO()
    user_id = await cli.create_staff(
        "DISPATCHER",
        "Nour Dispatcher",
        "01512345670",
        settings(),
        read_password=lambda _: "Strong-pass-1",
        database_url=identity_url,
        out=out,
    )
    printed = out.getvalue()
    assert str(user_id) in printed
    assert "+20********70" in printed
    assert "01512345670" not in printed
    assert "+201512345670" not in printed
    assert "Strong-pass-1" not in printed
    role = await _count(
        identity_url, "SELECT role::text FROM users WHERE id = CAST(:i AS uuid)", i=str(user_id)
    )
    assert role == "DISPATCHER"
    with pytest.raises(cli.CliError, match="already registered"):
        await cli.create_staff(
            "WORKER",
            "Someone",
            "+201512345670",
            settings(),
            read_password=lambda _: "Strong-pass-1",
            database_url=identity_url,
        )
