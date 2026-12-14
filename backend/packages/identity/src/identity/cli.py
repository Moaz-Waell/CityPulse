"""Identity admin CLI (D-M3-3): staff never sign up; they come from the seed manifest or this CLI.

    python -m identity.cli seed-users --manifest /seed/seed_manifest.json
    python -m identity.cli create-staff --role DISPATCHER --name "Dina Dispatcher" --phone 01…
    python -m identity.cli load-citizens --count 20

``seed-users`` upserts every ``users`` entry of ``infra/seed/seed_manifest.json`` by its **fixed
id** (role, kyc_status, full_name, phone, ``is_active = true``) with the password from
``SEED_USER_PASSWORD``; idempotent, run by the compose job ``seed-identity`` on every ``up``.
Outside ``APP_ENV=local`` the well-known default password is refused (exit 2).

``create-staff`` prompts for the password (no echo) and checks the password policy.

``load-citizens`` upserts the load-test citizens of QA 5.1 (fixed ids, ``UNVERIFIED``, the
``SEED_USER_PASSWORD``). Local stacks only: exit 2 for any ``APP_ENV`` other than local or test.

Runs as ``identity_svc`` (DML only). Never prints a password or a full phone number.
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import json
import sys
from collections import Counter
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Literal, TextIO
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from identity.adapters.password_hasher import Argon2PasswordHasher
from identity.adapters.user_repository import (
    NewUser,
    PhoneAlreadyRegisteredError,
    SqlUserRepository,
)
from identity.config import DEFAULT_SEED_USER_PASSWORD, Settings
from identity.domain.passwords import WeakPasswordError, check_password_policy
from identity.domain.users import (
    STAFF_ROLES,
    InvalidPhoneNumberError,
    KycStatus,
    Role,
    mask_phone,
    normalize_phone,
)


class SeedUser(BaseModel):
    """One ``users`` entry of the manifest (the other sections belong to civic)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: UUID
    full_name: str = Field(min_length=1, max_length=120)
    phone_number: str
    role: Literal["CITIZEN", "DISPATCHER", "WORKER", "MANAGER"]
    kyc_status: Literal["UNVERIFIED", "PENDING", "VERIFIED", "REJECTED"]


class SeedManifestUsers(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    users: list[SeedUser]


class CliError(Exception):
    """A clear one-line message for the operator (exit 1). Never contains secrets or phones."""

    exit_code = 1


class LocalOnlyError(CliError):
    """Allowed on a local stack, refused in this environment (exit 2)."""

    exit_code = 2


LOAD_ENVIRONMENTS = frozenset({"local", "test"})
LOAD_MAX_INDEX = 99_999  # the index fills the last 5 digits of the phone number


def load_seed_users(path: Path) -> list[SeedUser]:
    try:
        manifest = SeedManifestUsers.model_validate(json.loads(path.read_text(encoding="utf-8")))
    except FileNotFoundError:
        raise CliError(f"manifest not found: {path}") from None
    except (json.JSONDecodeError, ValidationError) as exc:
        raise CliError(f"manifest is invalid: {type(exc).__name__}") from None
    ids = [u.id for u in manifest.users]
    if len(ids) != len(set(ids)):
        raise CliError("manifest has duplicate user ids")
    return manifest.users


def seed_password(settings: Settings) -> str:
    secret = settings.seed_user_password
    password = secret.get_secret_value() if secret else DEFAULT_SEED_USER_PASSWORD
    if password == DEFAULT_SEED_USER_PASSWORD and not settings.is_local:
        raise LocalOnlyError(
            f"APP_ENV={settings.app_env}: refusing the default SEED_USER_PASSWORD. "
            "Set SEED_USER_PASSWORD to a private value."
        )
    try:
        check_password_policy(password)
    except WeakPasswordError as exc:
        raise CliError(f"SEED_USER_PASSWORD {exc.reason}") from None
    return password


def _repository(
    settings: Settings, database_url: str | None
) -> tuple[SqlUserRepository, AsyncEngine]:
    engine = create_async_engine(database_url or settings.database_url(), poolclass=NullPool)
    return SqlUserRepository(async_sessionmaker(engine, expire_on_commit=False)), engine


def _hasher(settings: Settings) -> Argon2PasswordHasher:
    return Argon2PasswordHasher(
        time_cost=settings.argon2_time_cost,
        memory_cost_kib=settings.argon2_memory_cost_kib,
        parallelism=settings.argon2_parallelism,
    )


async def seed_users(
    manifest: Path,
    settings: Settings,
    *,
    database_url: str | None = None,
    out: TextIO = sys.stdout,
) -> int:
    users = load_seed_users(manifest)
    password = seed_password(settings)
    hasher = _hasher(settings)
    rows: list[NewUser] = []
    for u in users:
        try:
            phone = normalize_phone(u.phone_number)
        except InvalidPhoneNumberError:
            raise CliError(f"user {u.id}: invalid phone number") from None
        rows.append(
            NewUser(
                id=u.id,
                phone_number=phone,
                full_name=u.full_name,
                password_hash=await hasher.hash(password),
                role=Role(u.role),
                kyc_status=KycStatus(u.kyc_status),
            )
        )
    repo, engine = _repository(settings, database_url)
    try:
        count = await repo.upsert_seed_users(rows)
    except PhoneAlreadyRegisteredError:
        raise CliError("a manifest phone number already belongs to another user") from None
    finally:
        await engine.dispose()
    by_role = Counter(r.role.value for r in rows)
    summary = ", ".join(f"{role} {by_role[role]}" for role in Role if by_role[role])
    print(f"seed-users: {count} users upserted ({summary})", file=out)
    return count


async def create_staff(
    role: str,
    name: str,
    phone_number: str,
    settings: Settings,
    *,
    read_password: Callable[[str], str] = getpass.getpass,
    database_url: str | None = None,
    out: TextIO = sys.stdout,
) -> UUID:
    try:
        staff_role = Role(role)
    except ValueError:
        staff_role = None
    if staff_role not in STAFF_ROLES:
        raise CliError("--role must be DISPATCHER, WORKER or MANAGER")
    name = name.strip()
    if not 1 <= len(name) <= 120:
        raise CliError("--name must be 1-120 characters")
    try:
        phone = normalize_phone(phone_number)
    except InvalidPhoneNumberError:
        raise CliError("--phone is not an Egyptian mobile number (01xxxxxxxxx)") from None

    password = read_password("Password: ")
    try:
        check_password_policy(password)
    except WeakPasswordError as exc:
        raise CliError(f"password {exc.reason}") from None
    if read_password("Repeat password: ") != password:
        raise CliError("passwords do not match")

    hasher = _hasher(settings)
    repo, engine = _repository(settings, database_url)
    try:
        user_id = await repo.create(
            NewUser(
                id=None,
                phone_number=phone,
                full_name=name,
                password_hash=await hasher.hash(password),
                role=staff_role,
                kyc_status=KycStatus.VERIFIED,  # staff do no e-KYC (same as the seed)
            )
        )
    except PhoneAlreadyRegisteredError:
        raise CliError(f"phone {mask_phone(phone)} is already registered") from None
    finally:
        await engine.dispose()
    print(f"create-staff: created {staff_role.value} {user_id} ({mask_phone(phone)})", file=out)
    return user_id


async def load_citizens(
    count: int,
    start: int,
    settings: Settings,
    *,
    database_url: str | None = None,
    out: TextIO = sys.stdout,
) -> int:
    if settings.app_env not in LOAD_ENVIRONMENTS:
        raise LocalOnlyError(f"APP_ENV={settings.app_env}: load users exist on local stacks only")
    if count < 1 or start < 1 or start + count - 1 > LOAD_MAX_INDEX:
        raise CliError(f"--start and --count must stay within 1-{LOAD_MAX_INDEX}")
    password_hash = await _hasher(settings).hash(seed_password(settings))
    rows = [
        NewUser(
            id=UUID(f"7c1a0000-0000-4000-9000-{index:012d}"),
            phone_number=normalize_phone(f"+2010900{index:05d}"),
            full_name=f"Load Citizen {index:03d}",
            password_hash=password_hash,
            role=Role.CITIZEN,
            kyc_status=KycStatus.UNVERIFIED,
        )
        for index in range(start, start + count)
    ]
    repo, engine = _repository(settings, database_url)
    try:
        upserted = await repo.upsert_seed_users(rows)
    except PhoneAlreadyRegisteredError:
        raise CliError("a load-user phone number already belongs to another user") from None
    finally:
        await engine.dispose()
    print(f"load-citizens: {upserted} citizens upserted", file=out)
    return upserted


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m identity.cli", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    seed = sub.add_parser("seed-users", help="upsert the manifest's users by fixed id")
    seed.add_argument("--manifest", type=Path, required=True)
    staff = sub.add_parser("create-staff", help="create a DISPATCHER, WORKER or MANAGER")
    staff.add_argument("--role", required=True, choices=sorted(r.value for r in STAFF_ROLES))
    staff.add_argument("--name", required=True)
    staff.add_argument("--phone", required=True)
    load = sub.add_parser("load-citizens", help="upsert N load-test citizens (local stacks only)")
    load.add_argument("--count", type=int, required=True)
    load.add_argument("--start", type=int, default=1)
    return parser


def main(argv: Sequence[str] | None = None, settings: Settings | None = None) -> int:
    args = _parser().parse_args(argv)
    settings = settings or Settings()
    try:
        if args.command == "seed-users":
            asyncio.run(seed_users(args.manifest, settings))
        elif args.command == "load-citizens":
            asyncio.run(load_citizens(args.count, args.start, settings))
        else:
            asyncio.run(create_staff(args.role, args.name, args.phone, settings))
    except CliError as exc:
        print(f"{args.command}: error: {exc}", file=sys.stderr)
        return exc.exit_code
    return 0


if __name__ == "__main__":
    sys.exit(main())
