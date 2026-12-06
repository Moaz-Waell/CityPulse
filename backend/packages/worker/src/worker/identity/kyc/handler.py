"""``kyc.verify`` consumer handler (FR-02; architecture.md §3.D, §15; SAD Table 4.8).

Life of one ``kyc.submitted`` v1 job:

1. Load the record. Not there yet (the API publishes before it commits) → re-read it up to
   ``record_wait_attempts`` times, ``record_wait_interval_s`` apart, then raise so the runtime
   redelivers (after ``min_idle``, i.e. a minute: the re-reads keep the normal case in seconds).
   Not ``PENDING`` → done already: ACK and do nothing (idempotent redelivery).
2. Run the checks off the event loop (:func:`pipeline.run_checks` in ``asyncio.to_thread``).
3. Encrypt the number and OCR fields (AES-256-GCM, AAD = record id), HMAC the number, look for
   another account's VERIFIED record with the same HMAC → ``DUPLICATE_IDENTITY``.
4. One transaction: record + ``users.kyc_status`` + audit. A unique-index race → rewritten as
   ``DUPLICATE_IDENTITY``.
5. **After** the commit: ``notify.push`` ``KYC_VERIFIED`` / ``KYC_REJECTED``.

``on_dead`` (5th failed delivery): a still-PENDING record ends as ``REJECTED`` + ``ID_UNREADABLE``
with a push, so the app offers a new attempt; a record that does not exist is left alone.

Logs carry the record id, the verdict, the face distance and digit confidences: never the number,
OCR text, object keys or URLs.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any, Protocol
from uuid import UUID

from citypulse_common.streams import NOTIFY_OUTBOUND, Envelope, StreamWriter, publish
from identity.adapters.kyc_verdicts import FinishOutcome, StoredAttempt
from identity.domain.kyc import (
    PUSH_DEEP_LINK,
    PUSH_REJECTED,
    PUSH_VERIFIED,
    SELFIE_COPY_DISTANCE,
    KycRecordStatus,
    KycRejection,
    KycVerdict,
    face_match_score,
    push_dedupe_key,
)
from worker.identity.kyc.pipeline import Checked, Job, Vision, run_checks
from worker.identity.kyc.storage import ObjectStore
from worker.identity.kyc.vault import Vault
from worker.runtime import HandlerContext

PRODUCER = "identity"


class RecordNotReadyError(Exception):
    """The record is not committed yet (or never will be): let the runtime redeliver."""


class VerdictStore(Protocol):
    async def get(self, kyc_record_id: UUID) -> StoredAttempt | None: ...

    async def hmac_verified_elsewhere(self, national_id_hmac: bytes, user_id: UUID) -> bool: ...

    async def finish(
        self, attempt: StoredAttempt, verdict: KycVerdict, *, now: datetime
    ) -> FinishOutcome: ...


def _record_id(envelope: Envelope) -> UUID:
    return UUID(str(envelope.data["kyc_record_id"]))


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass
class KycVerifyHandler:
    verdicts: VerdictStore
    store: ObjectStore
    vision: Vision
    vault: Vault
    redis: StreamWriter
    logger: logging.Logger
    clock: Callable[[], datetime] = _utc_now
    selfie_copy_distance: float = SELFIE_COPY_DISTANCE
    record_wait_attempts: int = 5
    record_wait_interval_s: float = 0.5
    publish_attempts: int = 3
    publish_backoff_s: float = 0.5

    # ------------------------------------------------------------------ consumer
    async def handle(self, envelope: Envelope, ctx: HandlerContext | None = None) -> None:
        started = time.perf_counter()
        record_id = _record_id(envelope)
        attempt = await self._wait_for_record(record_id)
        if attempt.status is not KycRecordStatus.PENDING:
            self.logger.info("kyc already decided", extra={"kyc_record_id": str(record_id)})
            return
        live: dict[str, Any] = dict(envelope.data.get("liveness") or {})
        job = Job(
            keys={
                "id_front": attempt.id_front_key,
                "id_back": attempt.id_back_key,
                "selfie": attempt.selfie_key,
            },
            challenge=str(live.get("challenge", "")),
            completed_at=str(live.get("completed_at", "")),
            submitted_at=attempt.submitted_at,
        )
        checked = await asyncio.to_thread(
            run_checks,
            job,
            self.store,
            self.vision,
            selfie_copy_distance=self.selfie_copy_distance,
        )
        written = await self._commit(attempt, await self._verdict(attempt, checked))
        if written is None:
            return
        verdict = written
        self.logger.info(
            "kyc verdict",
            extra={
                "kyc_record_id": str(record_id),
                "status": verdict.status.value,
                "rejection_code": verdict.rejection.value if verdict.rejection else None,
                "face_distance": (
                    None if checked.face_distance is None else round(checked.face_distance, 3)
                ),
                "digit_conf_min": checked.confidence[0] if checked.confidence else None,
                "digit_conf_max": checked.confidence[1] if checked.confidence else None,
                "duration_ms": round((time.perf_counter() - started) * 1000),
            },
        )
        await self._push(attempt, verdict)

    async def on_dead(self, envelope: Envelope) -> None:
        try:
            record_id = _record_id(envelope)
        except KeyError, ValueError:
            return
        attempt = await self.verdicts.get(record_id)
        if attempt is None or attempt.status is not KycRecordStatus.PENDING:
            return
        verdict = KycVerdict(KycRecordStatus.REJECTED, KycRejection.ID_UNREADABLE)
        if await self.verdicts.finish(attempt, verdict, now=self.clock()) is FinishOutcome.WRITTEN:
            self.logger.warning(
                "kyc dead-lettered: rejected",
                extra={"kyc_record_id": str(record_id), "rejection_code": "ID_UNREADABLE"},
            )
            await self._push(attempt, verdict)

    # ------------------------------------------------------------------ steps
    async def _wait_for_record(self, record_id: UUID) -> StoredAttempt:
        """The record, re-read while the API's transaction may still be committing."""
        attempt = await self.verdicts.get(record_id)
        rereads = 0
        while attempt is None and rereads < self.record_wait_attempts:
            rereads += 1
            await asyncio.sleep(self.record_wait_interval_s)
            attempt = await self.verdicts.get(record_id)
        if attempt is None:
            raise RecordNotReadyError
        if rereads:
            self.logger.info(
                "kyc record appeared after re-read",
                extra={"kyc_record_id": str(record_id), "rereads": rereads},
            )
        return attempt

    async def _verdict(self, attempt: StoredAttempt, checked: Checked) -> KycVerdict:
        number_blob = ocr_blob = hmac = None
        if checked.national_id is not None:
            number_blob = self.vault.encrypt(
                checked.national_id.encode("ascii"), kyc_record_id=attempt.id
            )
            hmac = self.vault.national_id_hmac(checked.national_id)
        if checked.ocr_fields is not None:
            ocr_blob = self.vault.encrypt(
                json.dumps(checked.ocr_fields, ensure_ascii=False).encode("utf-8"),
                kyc_record_id=attempt.id,
            )
        rejection = checked.rejection
        if (
            rejection is None
            and hmac is not None
            and await self.verdicts.hmac_verified_elsewhere(hmac, attempt.user_id)
        ):
            rejection = KycRejection.DUPLICATE_IDENTITY
        status = KycRecordStatus.VERIFIED if rejection is None else KycRecordStatus.REJECTED
        return KycVerdict(
            status=status,
            rejection=rejection,
            national_id_encrypted=number_blob,
            national_id_hmac=hmac if status is KycRecordStatus.VERIFIED else None,
            ocr_fields_encrypted=ocr_blob,
            face_match_score=(
                None if checked.face_distance is None else face_match_score(checked.face_distance)
            ),
            liveness_passed=checked.liveness_passed,
        )

    async def _commit(self, attempt: StoredAttempt, verdict: KycVerdict) -> KycVerdict | None:
        """Write the verdict; ``None`` if another delivery already wrote one."""
        outcome = await self.verdicts.finish(attempt, verdict, now=self.clock())
        if outcome is FinishOutcome.DUPLICATE:  # lost the race on the HMAC unique index
            verdict = replace(
                verdict,
                status=KycRecordStatus.REJECTED,
                rejection=KycRejection.DUPLICATE_IDENTITY,
                national_id_hmac=None,
            )
            outcome = await self.verdicts.finish(attempt, verdict, now=self.clock())
        if outcome is FinishOutcome.ALREADY_FINAL:
            self.logger.info("kyc already decided", extra={"kyc_record_id": str(attempt.id)})
            return None
        return verdict

    async def _push(self, attempt: StoredAttempt, verdict: KycVerdict) -> None:
        """``notify.push`` after the commit (architecture.md §15). A broker failure after the
        retries is logged, not raised: the verdict is final and the app also polls."""
        verified = verdict.status is KycRecordStatus.VERIFIED
        params = {"rejection_code": verdict.rejection.value} if verdict.rejection else {}
        envelope = Envelope(
            type="notify.push",
            producer=PRODUCER,
            data={
                "user_id": str(attempt.user_id),
                "template": PUSH_VERIFIED if verified else PUSH_REJECTED,
                "params": params,
                "deep_link": PUSH_DEEP_LINK,
                "dedupe_key": push_dedupe_key(attempt.id, verdict.status),
            },
        )
        for attempt_no in range(1, self.publish_attempts + 1):
            try:
                await publish(self.redis, NOTIFY_OUTBOUND, envelope)
                return
            except Exception as exc:
                if attempt_no == self.publish_attempts:
                    self.logger.warning(
                        "kyc push not published",
                        extra={"kyc_record_id": str(attempt.id), "error": type(exc).__name__},
                    )
                    return
                await asyncio.sleep(self.publish_backoff_s * attempt_no)
