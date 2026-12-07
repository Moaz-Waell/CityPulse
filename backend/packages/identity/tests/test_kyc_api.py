"""e-KYC routes through HTTP with fakes (P2-02 R2-R4, R10, R12).

``ScanningClient`` (conftest) fails any test whose response leaks a phone number or hash.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterator
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import jwt
import pytest
from fastapi.testclient import TestClient

from citypulse_common.auth import StaticKeySource
from identity.domain.jobs import KycKeys, Liveness
from identity.domain.kyc import KycService
from identity.domain.kyc_ports import KycStatusRow, NewKycRecord, SubmitOutcome, UploadTicket
from identity.domain.users import KycStatus, Role
from identity.main import IdentityServices, create_app

PREFIX = "/api/identity"
PASSWORD = "CityPulse-dev-2026"
World = Any  # the `world` fixture of conftest.py


class ScanningClient(TestClient):
    """Fails the test if a JSON response leaks a phone number or a password hash."""

    def request(self, *args: Any, **kwargs: Any) -> Any:
        response = super().request(*args, **kwargs)
        if not response.request.url.path.endswith("/openapi.json"):
            for forbidden in ("phone_number", "password_hash", "+2010000000"):
                assert forbidden not in response.text, forbidden
        return response


@dataclass
class StoredRecord:
    record: NewKycRecord
    status: str = "PENDING"
    rejection_reason: str | None = None


@dataclass
class FakeKycRepository:
    world: World
    records: dict[UUID, StoredRecord] = field(default_factory=dict)
    audit: list[tuple[str, UUID, str]] = field(default_factory=list)
    #: Simulates another request inserting the same id between owner_of and the insert.
    race_owner: UUID | None = None
    #: Simulates another request moving the user to PENDING after the pre-check.
    race_status: KycStatus | None = None

    async def status(self, user_id: UUID) -> KycStatusRow | None:
        user = self.world.users.by_id.get(user_id)
        if user is None:
            return None
        mine = [r for r in self.records.values() if r.record.user_id == user_id]
        latest = max(mine, key=lambda r: r.record.submitted_at, default=None)
        return KycStatusRow(
            status=user.kyc_status,
            updated_at=self.world.clock.now(),
            latest_rejection_reason=latest.rejection_reason if latest else None,
        )

    async def owner_of(self, kyc_record_id: UUID) -> UUID | None:
        stored = self.records.get(kyc_record_id)
        return stored.record.user_id if stored else None

    async def submit(
        self,
        record: NewKycRecord,
        *,
        ip_address: str | None,
        publish: Callable[[], Awaitable[None]],
    ) -> SubmitOutcome:
        if self.race_status is not None:
            self.world.users.update(record.user_id, kyc_status=self.race_status)
        if self.race_owner is not None:
            self.records[record.id] = StoredRecord(
                NewKycRecord(record.id, self.race_owner, "a", "b", "c", record.submitted_at)
            )
            return SubmitOutcome.RECORD_ID_TAKEN
        user = self.world.users.by_id[record.user_id]
        if user.kyc_status not in (KycStatus.UNVERIFIED, KycStatus.REJECTED):
            return SubmitOutcome.STATUS_CONFLICT
        before = user.kyc_status
        self.world.users.update(record.user_id, kyc_status=KycStatus.PENDING)
        self.records[record.id] = StoredRecord(record)
        self.audit.append(("KYC_SUBMITTED", record.user_id, str(record.id)))
        try:
            await publish()
        except BaseException:  # roll back like the SQL adapter
            self.world.users.update(record.user_id, kyc_status=before)
            del self.records[record.id]
            self.audit.pop()
            raise
        return SubmitOutcome.SUBMITTED


class FakeSigner:
    def presign_put(self, key: str) -> UploadTicket:
        return UploadTicket(
            url=f"http://localhost:9000/kyc-private/{key}?X-Amz-Signature=abc",
            key=key,
            method="PUT",
            headers={"Content-Type": "image/jpeg"},
            expires_at=datetime(2026, 12, 6, 12, 15, tzinfo=datetime.now().astimezone().tzinfo),
        )


@dataclass
class FakeJobs:
    calls: list[dict[str, Any]] = field(default_factory=list)
    fail: bool = False

    async def submit_kyc(
        self,
        *,
        kyc_record_id: UUID,
        user_id: UUID,
        keys: KycKeys,
        liveness: Liveness,
        submitted_at: datetime,
    ) -> str:
        if self.fail:
            raise ConnectionError("redis down")
        self.calls.append(
            {
                "kyc_record_id": kyc_record_id,
                "user_id": user_id,
                "keys": dict(keys),
                "liveness": dict(liveness),
                "submitted_at": submitted_at,
            }
        )
        return "1-0"


@dataclass
class Kyc:
    repo: FakeKycRepository
    jobs: FakeJobs


@pytest.fixture
def kyc(world: World) -> Kyc:
    return Kyc(FakeKycRepository(world), FakeJobs())


@pytest.fixture
def api(world: World, kyc: Kyc) -> Iterator[TestClient]:
    assert world.signer is not None
    service = KycService(repository=kyc.repo, signer=FakeSigner(), jobs=kyc.jobs, clock=world.clock)
    services = IdentityServices(
        sessions=world.service, keys=StaticKeySource(world.signer.public_keys), kyc=service
    )
    with ScanningClient(create_app(services=services)) as client:
        yield client


def problem(resp: Any, status: int, code: str) -> dict[str, Any]:
    assert resp.status_code == status, resp.text
    assert resp.headers["content-type"] == "application/problem+json"
    body: dict[str, Any] = resp.json()
    assert body["code"] == code
    return body


def citizen(
    api: TestClient, world: World, *, kyc: KycStatus = KycStatus.UNVERIFIED, n: int = 10
) -> tuple[UUID, dict[str, str]]:
    phone = f"+2010000000{n:02d}"
    user = world.users.add(phone=phone, role=Role.CITIZEN, kyc=kyc, name="Salma Citizen")
    resp = api.post(
        f"{PREFIX}/auth/login", json={"phone_number": "0" + phone[3:], "password": PASSWORD}
    )
    assert resp.status_code == 200, resp.text
    return user.id, {"Authorization": f"Bearer {resp.json()['access_token']}"}


def liveness(world: World, delta: timedelta = timedelta(seconds=-5)) -> dict[str, str]:
    completed = (world.clock.now() + delta).isoformat().replace("+00:00", "Z")
    return {"challenge": "BLINK", "completed_at": completed}


def start(api: TestClient, headers: dict[str, str]) -> str:
    resp = api.post(f"{PREFIX}/kyc/upload-urls", json={}, headers=headers)
    assert resp.status_code == 200, resp.text
    return str(resp.json()["kyc_record_id"])


def submit(api: TestClient, headers: dict[str, str], record_id: str, world: World) -> Any:
    return api.post(
        f"{PREFIX}/kyc",
        json={"kyc_record_id": record_id, "liveness": liveness(world)},
        headers=headers,
    )


# ---------------------------------------------------------------- upload-urls
def test_upload_urls_shape_and_no_row(api: TestClient, world: World, kyc: Kyc) -> None:
    sub, headers = citizen(api, world)
    resp = api.post(f"{PREFIX}/kyc/upload-urls", json={}, headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    record_id = UUID(body["kyc_record_id"])
    assert set(body["uploads"]) == {"id_front", "id_back", "selfie"}
    for doc, upload in body["uploads"].items():
        assert upload["key"] == f"{sub}/{record_id}/{doc}.jpg"
        assert upload["method"] == "PUT"
        assert upload["headers"] == {"Content-Type": "image/jpeg"}
        assert upload["url"].startswith("http://localhost:9000/kyc-private/")
        assert upload["expires_at"]
    assert kyc.repo.records == {}  # §15: no row
    assert world.users.by_id[sub].kyc_status is KycStatus.UNVERIFIED


@pytest.mark.parametrize(
    ("status", "code"),
    [(KycStatus.VERIFIED, "KYC_ALREADY_VERIFIED"), (KycStatus.PENDING, "KYC_IN_PROGRESS")],
)
def test_upload_urls_refused(api: TestClient, world: World, status: KycStatus, code: str) -> None:
    _, headers = citizen(api, world, kyc=status)
    problem(api.post(f"{PREFIX}/kyc/upload-urls", json={}, headers=headers), 409, code)


def test_rejected_user_may_start_again(api: TestClient, world: World) -> None:
    _, headers = citizen(api, world, kyc=KycStatus.REJECTED)
    start(api, headers)


# ---------------------------------------------------------------- submit
def test_submit_happy_path(api: TestClient, world: World, kyc: Kyc) -> None:
    sub, headers = citizen(api, world)
    record_id = start(api, headers)
    resp = submit(api, headers, record_id, world)
    assert resp.status_code == 202, resp.text
    assert resp.json() == {"kyc_record_id": record_id, "status": "PENDING"}
    stored = kyc.repo.records[UUID(record_id)]
    assert stored.record.id_front_key == f"{sub}/{record_id}/id_front.jpg"
    assert stored.record.selfie_key == f"{sub}/{record_id}/selfie.jpg"
    assert world.users.by_id[sub].kyc_status is KycStatus.PENDING
    assert kyc.repo.audit == [("KYC_SUBMITTED", sub, record_id)]
    (call,) = kyc.jobs.calls
    assert call["keys"] == {
        "id_front": f"{sub}/{record_id}/id_front.jpg",
        "id_back": f"{sub}/{record_id}/id_back.jpg",
        "selfie": f"{sub}/{record_id}/selfie.jpg",
    }
    assert call["liveness"]["challenge"] == "BLINK"
    assert call["liveness"]["completed_at"].endswith("Z")
    assert call["user_id"] == sub


def test_client_sent_keys_are_refused(api: TestClient, world: World, kyc: Kyc) -> None:
    _, headers = citizen(api, world)
    record_id = start(api, headers)
    resp = api.post(
        f"{PREFIX}/kyc",
        json={
            "kyc_record_id": record_id,
            "liveness": liveness(world),
            "keys": {"id_front": "someone-else/x/id_front.jpg"},
        },
        headers=headers,
    )
    problem(resp, 422, "VALIDATION_FAILED")
    assert kyc.repo.records == {}


def test_submit_publish_failure_rolls_back(api: TestClient, world: World, kyc: Kyc) -> None:
    sub, headers = citizen(api, world)
    record_id = start(api, headers)
    kyc.jobs.fail = True
    body = problem(submit(api, headers, record_id, world), 503, "SERVICE_UNAVAILABLE")
    assert body["retryable"] is True
    assert kyc.repo.records == {}
    assert kyc.repo.audit == []
    assert world.users.by_id[sub].kyc_status is KycStatus.UNVERIFIED
    kyc.jobs.fail = False  # the app retries with the same id
    assert submit(api, headers, record_id, world).status_code == 202


def test_submit_foreign_record_is_403(api: TestClient, world: World, kyc: Kyc) -> None:
    _, other_headers = citizen(api, world, n=11)
    record_id = start(api, other_headers)
    assert submit(api, other_headers, record_id, world).status_code == 202
    _, headers = citizen(api, world, n=12)
    problem(submit(api, headers, record_id, world), 403, "KYC_KEY_NOT_OWNED")


def test_submit_own_used_record_is_422(api: TestClient, world: World, kyc: Kyc) -> None:
    sub, headers = citizen(api, world)
    record_id = start(api, headers)
    assert submit(api, headers, record_id, world).status_code == 202
    world.users.update(sub, kyc_status=KycStatus.REJECTED)  # worker verdict
    body = problem(submit(api, headers, record_id, world), 422, "VALIDATION_FAILED")
    assert body["errors"] == [
        {
            "field": "kyc_record_id",
            "code": "ALREADY_USED",
            "message": "Start a new attempt to get a new id.",
        }
    ]


@pytest.mark.parametrize(
    ("own", "status", "code"), [(True, 422, "VALIDATION_FAILED"), (False, 403, "KYC_KEY_NOT_OWNED")]
)
def test_submit_pk_race(
    api: TestClient, world: World, kyc: Kyc, own: bool, status: int, code: str
) -> None:
    sub, headers = citizen(api, world)
    record_id = start(api, headers)
    kyc.repo.race_owner = sub if own else uuid4()
    problem(submit(api, headers, record_id, world), status, code)
    assert kyc.jobs.calls == []


def test_submit_while_pending_is_409(api: TestClient, world: World) -> None:
    _, headers = citizen(api, world, kyc=KycStatus.PENDING)
    problem(submit(api, headers, str(uuid4()), world), 409, "KYC_IN_PROGRESS")


def test_submit_when_verified_is_409(api: TestClient, world: World) -> None:
    _, headers = citizen(api, world, kyc=KycStatus.VERIFIED)
    problem(submit(api, headers, str(uuid4()), world), 409, "KYC_ALREADY_VERIFIED")


def test_concurrent_submit_loses_with_409(api: TestClient, world: World, kyc: Kyc) -> None:
    _, headers = citizen(api, world)
    record_id = start(api, headers)
    kyc.repo.race_status = KycStatus.PENDING
    problem(submit(api, headers, record_id, world), 409, "KYC_IN_PROGRESS")
    assert kyc.jobs.calls == []


@pytest.mark.parametrize(
    "live",
    [
        {"challenge": "SMILE", "completed_at": "2026-12-06T10:00:00Z"},
        {"challenge": "BLINK", "completed_at": "2026-12-06T10:00:00"},  # naive
        {"challenge": "BLINK", "completed_at": "yesterday"},
        {"challenge": "BLINK"},
    ],
)
def test_bad_liveness_is_422(api: TestClient, world: World, live: dict[str, str]) -> None:
    _, headers = citizen(api, world)
    resp = api.post(
        f"{PREFIX}/kyc", json={"kyc_record_id": str(uuid4()), "liveness": live}, headers=headers
    )
    problem(resp, 422, "VALIDATION_FAILED")


# ---------------------------------------------------------------- status
def test_status_follows_user_and_latest_record(api: TestClient, world: World, kyc: Kyc) -> None:
    sub, headers = citizen(api, world)
    resp = api.get(f"{PREFIX}/kyc/status", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["status"] == "UNVERIFIED"
    assert "rejection_code" not in resp.json()
    record_id = start(api, headers)
    submit(api, headers, record_id, world)
    assert api.get(f"{PREFIX}/kyc/status", headers=headers).json()["status"] == "PENDING"
    stored = kyc.repo.records[UUID(record_id)]
    stored.status, stored.rejection_reason = "REJECTED", "FACE_MISMATCH"
    world.users.update(sub, kyc_status=KycStatus.REJECTED)
    body = api.get(f"{PREFIX}/kyc/status", headers=headers).json()
    assert body["status"] == "REJECTED"
    assert body["rejection_code"] == "FACE_MISMATCH"
    assert body["updated_at"].endswith("Z")


# ---------------------------------------------------------------- guards
@pytest.mark.parametrize(
    ("method", "path"),
    [("post", "/kyc/upload-urls"), ("post", "/kyc"), ("get", "/kyc/status")],
)
def test_guards(api: TestClient, world: World, method: str, path: str) -> None:
    problem(getattr(api, method)(f"{PREFIX}{path}"), 401, "AUTH_REQUIRED")
    world.users.add(role=Role.MANAGER)
    token = api.post(
        f"{PREFIX}/auth/login", json={"phone_number": "01000000001", "password": PASSWORD}
    ).json()["access_token"]
    resp = getattr(api, method)(f"{PREFIX}{path}", headers={"Authorization": f"Bearer {token}"})
    problem(resp, 403, "AUTH_ROLE_FORBIDDEN")


# ---------------------------------------------------------------- R10 (D7-2)
def test_refresh_after_verified_carries_the_new_claim(api: TestClient, world: World) -> None:
    user = world.users.add(phone="+201000000020", role=Role.CITIZEN, kyc=KycStatus.PENDING)
    tokens = api.post(
        f"{PREFIX}/auth/login", json={"phone_number": "01000000020", "password": PASSWORD}
    ).json()
    old = jwt.decode(tokens["access_token"], options={"verify_signature": False})
    assert old["kyc_status"] == "PENDING"
    world.users.update(user.id, kyc_status=KycStatus.VERIFIED)  # the worker's verdict
    resp = api.post(f"{PREFIX}/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert resp.status_code == 200, resp.text
    new = jwt.decode(resp.json()["access_token"], options={"verify_signature": False})
    assert new["kyc_status"] == "VERIFIED"


def test_routes_are_tagged_onboarding(api: TestClient) -> None:
    spec = api.get(f"{PREFIX}/openapi.json").json()
    for path in ("/kyc/upload-urls", "/kyc", "/kyc/status"):
        for op in spec["paths"][f"{PREFIX}{path}"].values():
            assert op["tags"] == ["Onboarding"]
            assert op["summary"]
