"""``kyc.verify`` handler with fakes for storage, CV, database and Redis (P2-02 R5, R8, R9, R12).

The fake store keeps one timeline (``events``) of commits and publishes, so the tests can prove
that the push is published only after the verdict is committed.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest

from citypulse_common.streams import Envelope
from identity.adapters.kyc_verdicts import FinishOutcome, StoredAttempt
from identity.domain.kyc import KycRecordStatus, KycRejection, KycVerdict, object_keys
from worker.identity.kyc.handler import KycVerifyHandler, RecordNotReadyError
from worker.identity.kyc.pipeline import NumberRead
from worker.identity.kyc.storage import ObjectTooLargeError
from worker.identity.kyc.vault import Vault

NUMBER = "29001011234567"
ARABIC = "".join(chr(0x0660 + int(d)) for d in NUMBER)
NAME = "Synthetic Test Name"
NOW = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)


# ---------------------------------------------------------------- fakes
@dataclass
class FakeVerdicts:
    events: list[str]
    attempts: dict[UUID, StoredAttempt] = field(default_factory=dict)
    written: dict[UUID, KycVerdict] = field(default_factory=dict)
    verified_hmacs: dict[bytes, UUID] = field(default_factory=dict)
    #: Simulate losing the race on the HMAC unique index on the next VERIFIED write.
    unique_violation_once: bool = False
    #: Reads that still miss the record (API transaction not committed yet).
    hidden_reads: int = 0
    reads: int = 0

    async def get(self, kyc_record_id: UUID) -> StoredAttempt | None:
        self.reads += 1
        if self.hidden_reads:
            self.hidden_reads -= 1
            return None
        return self.attempts.get(kyc_record_id)

    async def hmac_verified_elsewhere(self, national_id_hmac: bytes, user_id: UUID) -> bool:
        owner = self.verified_hmacs.get(national_id_hmac)
        return owner is not None and owner != user_id

    async def finish(
        self, attempt: StoredAttempt, verdict: KycVerdict, *, now: datetime
    ) -> FinishOutcome:
        current = self.attempts[attempt.id]
        if current.status is not KycRecordStatus.PENDING:
            return FinishOutcome.ALREADY_FINAL
        if verdict.status is KycRecordStatus.VERIFIED and self.unique_violation_once:
            self.unique_violation_once = False
            return FinishOutcome.DUPLICATE
        self.attempts[attempt.id] = replace(current, status=verdict.status)
        self.written[attempt.id] = verdict
        if verdict.national_id_hmac is not None:
            self.verified_hmacs[verdict.national_id_hmac] = attempt.user_id
        self.events.append(f"commit:{verdict.status.value}")
        return FinishOutcome.WRITTEN


@dataclass
class FakeStore:
    objects: dict[str, bytes | type[Exception]] = field(default_factory=dict)

    def fetch(self, key: str) -> bytes | None:
        value = self.objects.get(key)
        if isinstance(value, type):
            raise value()
        return value


@dataclass
class FakeVision:
    selfie_faces: int = 1
    front: str | None = ARABIC
    back: str | None = ARABIC
    distance: float | None = 0.45
    undecodable_selfie: bool = False

    def count_faces(self, image: bytes) -> int:
        if self.undecodable_selfie:
            raise ValueError("image is not decodable")
        return self.selfie_faces

    def read_number(self, image: bytes, side: str) -> NumberRead:
        digits = self.front if side == "front" else self.back
        return NumberRead(digits, 0.86 if digits else 0.43, 1.0)

    def read_text_fields(self, id_front: bytes) -> dict[str, str]:
        return {"name": NAME, "address": "Synthetic Street 1"}

    def face_distance(self, id_front: bytes, selfie: bytes) -> float | None:
        return self.distance


@dataclass
class FakeRedis:
    events: list[str]
    entries: list[tuple[str, dict[str, str]]] = field(default_factory=list)
    fail: int = 0

    async def xadd(
        self,
        name: str,
        fields: dict[Any, Any],
        *,
        maxlen: int | None = None,
        approximate: bool = True,
    ) -> str:
        if self.fail:
            self.fail -= 1
            raise ConnectionError("redis down")
        self.entries.append((name, fields))
        self.events.append(f"publish:{name}")
        return f"{len(self.entries)}-0"

    def pushes(self) -> list[dict[str, Any]]:
        return [json.loads(f["data"]) for name, f in self.entries if name == "notify.outbound"]


@dataclass
class World:
    handler: KycVerifyHandler
    verdicts: FakeVerdicts
    store: FakeStore
    vision: FakeVision
    redis: FakeRedis
    vault: Vault
    events: list[str]

    def attempt(self, *, user: UUID | None = None, upload: bool = True) -> StoredAttempt:
        user_id = user or uuid4()
        record_id = uuid4()
        keys = object_keys(user_id, record_id)
        attempt = StoredAttempt(
            id=record_id,
            user_id=user_id,
            status=KycRecordStatus.PENDING,
            id_front_key=keys["id_front"],
            id_back_key=keys["id_back"],
            selfie_key=keys["selfie"],
            submitted_at=NOW,
        )
        self.verdicts.attempts[record_id] = attempt
        if upload:
            for key in (keys["id_front"], keys["id_back"], keys["selfie"]):
                self.store.objects[key] = b"\xff\xd8 fake jpeg"
        return attempt


def envelope(attempt: StoredAttempt, **liveness: str) -> Envelope:
    live = {"challenge": "BLINK", "completed_at": "2026-12-06T11:59:30Z", **liveness}
    return Envelope(
        type="kyc.submitted",
        producer="identity",
        data={
            "kyc_record_id": str(attempt.id),
            "user_id": str(attempt.user_id),
            "keys": object_keys(attempt.user_id, attempt.id),
            "liveness": live,
            "submitted_at": "2026-12-06T12:00:00Z",
        },
    )


@pytest.fixture
def w() -> World:
    events: list[str] = []
    verdicts, store, vision, redis = (
        FakeVerdicts(events),
        FakeStore(),
        FakeVision(),
        FakeRedis(events),
    )
    vault = Vault(os.urandom(32), os.urandom(32))
    handler = KycVerifyHandler(
        verdicts=verdicts,
        store=store,
        vision=vision,
        vault=vault,
        redis=redis,
        logger=logging.getLogger("test.kyc"),
        clock=lambda: NOW + timedelta(seconds=5),
        publish_backoff_s=0,
        record_wait_interval_s=0,
    )
    return World(handler, verdicts, store, vision, redis, vault, events)


async def run(w: World, attempt: StoredAttempt, **liveness: str) -> KycVerdict:
    await w.handler.handle(envelope(attempt, **liveness))
    return w.verdicts.written[attempt.id]


# ---------------------------------------------------------------- verdicts
async def test_verified(w: World) -> None:
    attempt = w.attempt()
    verdict = await run(w, attempt)
    assert verdict.status is KycRecordStatus.VERIFIED
    assert verdict.rejection is None
    assert verdict.liveness_passed is True
    assert verdict.face_match_score == 0.55
    assert verdict.national_id_hmac == w.vault.national_id_hmac(NUMBER)  # ASCII before HMAC
    assert verdict.national_id_encrypted is not None
    assert w.vault.decrypt(verdict.national_id_encrypted, kyc_record_id=attempt.id) == (
        NUMBER.encode()
    )
    assert verdict.ocr_fields_encrypted is not None
    ocr = json.loads(w.vault.decrypt(verdict.ocr_fields_encrypted, kyc_record_id=attempt.id))
    assert ocr == {"name": NAME, "address": "Synthetic Street 1"}
    (push,) = w.redis.pushes()
    assert push == {
        "user_id": str(attempt.user_id),
        "template": "KYC_VERIFIED",
        "params": {},
        "deep_link": "citypulse://onboarding/kyc",
        "dedupe_key": f"kyc:{attempt.id}:VERIFIED",
    }
    assert w.events == ["commit:VERIFIED", "publish:notify.outbound"]  # push after commit


async def test_upload_missing(w: World) -> None:
    attempt = w.attempt()
    del w.store.objects[attempt.id_back_key]
    verdict = await run(w, attempt)
    assert verdict.rejection is KycRejection.UPLOAD_MISSING
    assert verdict.national_id_encrypted is None
    assert verdict.liveness_passed is None
    (push,) = w.redis.pushes()
    assert push["template"] == "KYC_REJECTED"
    assert push["params"] == {"rejection_code": "UPLOAD_MISSING"}
    assert push["dedupe_key"] == f"kyc:{attempt.id}:REJECTED"


@pytest.mark.parametrize(
    "liveness",
    [
        {"challenge": "SMILE"},
        {"completed_at": "2026-12-06T12:00:31Z"},  # > 30 s after submit
        {"completed_at": "2026-12-06T11:49:59Z"},  # > 10 min before submit
        {"completed_at": "2026-12-06T11:59:30"},  # naive
        {"completed_at": "soon"},
    ],
)
async def test_liveness_claims_fail(w: World, liveness: dict[str, str]) -> None:
    verdict = await run(w, w.attempt(), **liveness)
    assert verdict.rejection is KycRejection.LIVENESS_FAILED
    assert verdict.liveness_passed is False


@pytest.mark.parametrize("faces", [0, 2])
async def test_liveness_needs_exactly_one_face(w: World, faces: int) -> None:
    w.vision.selfie_faces = faces
    assert (await run(w, w.attempt())).rejection is KycRejection.LIVENESS_FAILED


async def test_liveness_window_is_measured_from_submission_not_now(w: World) -> None:
    w.handler.clock = lambda: NOW + timedelta(hours=3)  # slow queue / redelivery
    assert (await run(w, w.attempt())).status is KycRecordStatus.VERIFIED


async def test_selfie_undecodable_or_too_large_is_liveness_failed(w: World) -> None:
    w.vision.undecodable_selfie = True
    assert (await run(w, w.attempt())).rejection is KycRejection.LIVENESS_FAILED
    w.vision.undecodable_selfie = False
    attempt = w.attempt()
    w.store.objects[attempt.selfie_key] = ObjectTooLargeError
    assert (await run(w, attempt)).rejection is KycRejection.LIVENESS_FAILED


async def test_id_too_large_is_unreadable(w: World) -> None:
    attempt = w.attempt()
    w.store.objects[attempt.id_front_key] = ObjectTooLargeError
    verdict = await run(w, attempt)
    assert verdict.rejection is KycRejection.ID_UNREADABLE
    assert verdict.liveness_passed is True


@pytest.mark.parametrize(
    ("front", "back"),
    [
        (None, ARABIC),  # a glyph under the confidence threshold
        (ARABIC, "29001011234568"),  # sides disagree
        ("19001011234567", "19001011234567"),  # bad century
    ],
)
async def test_number_unreadable(w: World, front: str | None, back: str | None) -> None:
    w.vision.front, w.vision.back = front, back
    verdict = await run(w, w.attempt())
    assert verdict.rejection is KycRejection.ID_UNREADABLE
    assert verdict.national_id_encrypted is None
    assert verdict.national_id_hmac is None


@pytest.mark.parametrize("distance", [None, 0.61, 0.9])
async def test_face_mismatch(w: World, distance: float | None) -> None:
    w.vision.distance = distance
    attempt = w.attempt()
    verdict = await run(w, attempt)
    assert verdict.rejection is KycRejection.FACE_MISMATCH
    assert verdict.liveness_passed is True
    assert verdict.national_id_encrypted is not None  # the number was read (AC3)
    assert verdict.national_id_hmac is None  # HMAC only on VERIFIED
    assert verdict.face_match_score == (None if distance is None else round(1 - distance, 3))


async def test_threshold_is_inclusive(w: World) -> None:
    w.vision.distance = 0.6
    assert (await run(w, w.attempt())).status is KycRecordStatus.VERIFIED


async def test_duplicate_identity_via_hmac(w: World) -> None:
    first = await run(w, w.attempt())
    assert first.status is KycRecordStatus.VERIFIED
    second = await run(w, w.attempt())  # another user, same card
    assert second.rejection is KycRejection.DUPLICATE_IDENTITY
    assert second.national_id_hmac is None


async def test_duplicate_identity_via_unique_violation(w: World) -> None:
    w.verdicts.unique_violation_once = True
    attempt = w.attempt()
    verdict = await run(w, attempt)
    assert verdict.rejection is KycRejection.DUPLICATE_IDENTITY
    assert verdict.national_id_hmac is None
    assert w.redis.pushes()[0]["params"] == {"rejection_code": "DUPLICATE_IDENTITY"}


async def test_same_user_again_is_not_a_duplicate(w: World) -> None:
    user = uuid4()
    w.verdicts.verified_hmacs[w.vault.national_id_hmac(NUMBER)] = user
    assert (await run(w, w.attempt(user=user))).status is KycRecordStatus.VERIFIED


# ---------------------------------------------------------------- delivery semantics
async def test_redelivery_does_nothing(w: World) -> None:
    attempt = w.attempt()
    await w.handler.handle(envelope(attempt))
    await w.handler.handle(envelope(attempt))  # e.g. worker killed before XACK
    assert w.events == ["commit:VERIFIED", "publish:notify.outbound"]
    assert len(w.redis.pushes()) == 1


async def test_missing_record_is_retried_not_acked(w: World) -> None:
    attempt = w.attempt()
    del w.verdicts.attempts[attempt.id]  # never committed
    with pytest.raises(RecordNotReadyError):
        await w.handler.handle(envelope(attempt))
    assert w.verdicts.reads == 1 + 5  # first read + 5 re-reads, then left for redelivery
    assert w.events == []


async def test_record_found_on_second_reread_gives_a_normal_verdict(w: World) -> None:
    w.verdicts.hidden_reads = 2  # first read + first re-read miss (publish-before-commit race)
    attempt = w.attempt()
    await w.handler.handle(envelope(attempt))  # no raise
    assert w.verdicts.reads == 3
    assert w.verdicts.written[attempt.id].status is KycRecordStatus.VERIFIED
    assert w.events == ["commit:VERIFIED", "publish:notify.outbound"]


async def test_rereads_are_spaced_by_the_interval(
    w: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    slept: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        slept.append(seconds)

    monkeypatch.setattr("worker.identity.kyc.handler.asyncio.sleep", fake_sleep)
    w.handler.record_wait_interval_s = 0.5
    attempt = w.attempt()
    del w.verdicts.attempts[attempt.id]
    with pytest.raises(RecordNotReadyError):
        await w.handler.handle(envelope(attempt))
    assert slept == [0.5] * 5


def test_record_wait_settings_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    from worker.identity.kyc import KycWorkerSettings

    defaults = KycWorkerSettings()
    assert (defaults.kyc_record_wait_attempts, defaults.kyc_record_wait_interval_s) == (5, 0.5)
    monkeypatch.setenv("KYC_RECORD_WAIT_ATTEMPTS", "3")
    monkeypatch.setenv("KYC_RECORD_WAIT_INTERVAL_S", "0.25")
    custom = KycWorkerSettings()
    assert (custom.kyc_record_wait_attempts, custom.kyc_record_wait_interval_s) == (3, 0.25)


async def test_dead_letter_rejects_a_pending_record(w: World) -> None:
    attempt = w.attempt()
    await w.handler.on_dead(envelope(attempt))
    verdict = w.verdicts.written[attempt.id]
    assert verdict.rejection is KycRejection.ID_UNREADABLE
    assert w.redis.pushes()[0]["params"] == {"rejection_code": "ID_UNREADABLE"}
    assert w.events == ["commit:REJECTED", "publish:notify.outbound"]


async def test_dead_letter_without_record_does_nothing(w: World) -> None:
    attempt = w.attempt()
    del w.verdicts.attempts[attempt.id]
    await w.handler.on_dead(envelope(attempt))
    await w.handler.on_dead(Envelope(type="kyc.submitted", producer="identity", data={}))
    assert w.events == []


async def test_dead_letter_after_a_verdict_does_nothing(w: World) -> None:
    attempt = w.attempt()
    await w.handler.handle(envelope(attempt))
    await w.handler.on_dead(envelope(attempt))
    assert len(w.redis.pushes()) == 1


async def test_push_failure_after_commit_is_logged_not_raised(
    w: World, caplog: pytest.LogCaptureFixture
) -> None:
    w.redis.fail = 3
    attempt = w.attempt()
    with caplog.at_level(logging.WARNING, logger="test.kyc"):
        await w.handler.handle(envelope(attempt))
    assert w.verdicts.written[attempt.id].status is KycRecordStatus.VERIFIED
    assert "kyc push not published" in caplog.text


async def test_push_retries_then_succeeds(w: World) -> None:
    w.redis.fail = 2
    await w.handler.handle(envelope(w.attempt()))
    assert len(w.redis.pushes()) == 1


# ---------------------------------------------------------------- logs (QA 5.3)
async def test_logs_hold_ids_and_scores_only(w: World, capsys: pytest.CaptureFixture[str]) -> None:
    """No National ID number, name, object key or URL in the worker's KYC log lines."""
    from citypulse_common.logging import configure_logging

    configure_logging("worker", "DEBUG")
    w.handler.logger = logging.getLogger("worker.identity.kyc")
    verified = w.attempt()
    await w.handler.handle(envelope(verified))
    w.vision.distance = 0.8
    mismatch = w.attempt()
    await w.handler.handle(envelope(mismatch))
    await w.handler.handle(envelope(mismatch))  # redelivery
    dead = w.attempt()
    await w.handler.on_dead(envelope(dead))
    w.redis.fail = 3
    await w.handler.handle(envelope(w.attempt()))

    out = capsys.readouterr()
    text = out.out + out.err
    assert "kyc verdict" in text
    assert "kyc push not published" in text
    assert str(verified.id) in text  # ids are fine
    assert "0.8" in text  # the face distance is logged (ADR-014 §6)
    for forbidden in (NUMBER, ARABIC, NAME, "Synthetic Street", "X-Amz", "kyc-private"):
        assert forbidden not in text, forbidden
    for attempt in (verified, mismatch, dead):
        for key in (attempt.id_front_key, attempt.id_back_key, attempt.selfie_key):
            assert key not in text


# ---------------------------------------------------------------- selfie = copy of the ID photo
async def test_selfie_copy_of_id_photo_fails_liveness(w: World) -> None:
    w.vision.distance = 0.1
    verdict = await run(w, w.attempt())
    assert verdict.rejection is KycRejection.LIVENESS_FAILED
    assert verdict.liveness_passed is False
    assert verdict.national_id_encrypted is None  # stopped before the number step
    assert w.redis.pushes()[0]["params"] == {"rejection_code": "LIVENESS_FAILED"}


async def test_live_selfie_distance_continues(w: World) -> None:
    w.vision.distance = 0.45
    verdict = await run(w, w.attempt())
    assert verdict.status is KycRecordStatus.VERIFIED
    assert verdict.liveness_passed is True


async def test_selfie_copy_threshold_is_a_setting(w: World) -> None:
    w.handler.selfie_copy_distance = 0.05
    w.vision.distance = 0.1
    assert (await run(w, w.attempt())).status is KycRecordStatus.VERIFIED


def test_selfie_copy_setting_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    from worker.identity.kyc import KycWorkerSettings

    assert KycWorkerSettings().kyc_selfie_copy_distance == 0.2
    monkeypatch.setenv("KYC_SELFIE_COPY_DISTANCE", "0.25")
    assert KycWorkerSettings().kyc_selfie_copy_distance == 0.25
    monkeypatch.setenv("KYC_SELFIE_COPY_DISTANCE", "0.7")  # not below the match threshold
    with pytest.raises(ValueError, match=r"less than 0.6"):
        KycWorkerSettings()
