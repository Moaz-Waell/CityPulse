"""e-KYC verification (``kyc.verify`` consumer) of the worker's identity module (P2-02).

CV packages (``cv2``, ``face_recognition``, ``pytesseract``, ``numpy``, ``PIL``) are imported only
inside functions: CI has no ``cv`` extra, and this package must import without it.
"""

from __future__ import annotations

import logging
from pathlib import Path

from pydantic import Field

from citypulse_common.presign import storage_client
from citypulse_common.settings import BaseServiceSettings
from citypulse_common.streams import GROUPS, KYC_VERIFY, Envelope
from identity.adapters.kyc_verdicts import SqlKycVerdicts
from identity.domain.kyc import SELFIE_COPY_DISTANCE
from worker.identity.kyc.digits import DEFAULT_MODEL_PATH
from worker.identity.kyc.handler import KycVerifyHandler
from worker.identity.kyc.pipeline import CvVision
from worker.identity.kyc.storage import S3ObjectStore
from worker.identity.kyc.vault import Vault
from worker.runtime import Consumer, HandlerContext, Registry


class KycWorkerSettings(BaseServiceSettings):
    """Worker-only e-KYC settings (env ``KYC_DIGIT_MODEL``, ``KYC_DIGIT_THRESHOLD``,
    ``KYC_SELFIE_COPY_DISTANCE``, ``KYC_RECORD_WAIT_ATTEMPTS``, ``KYC_RECORD_WAIT_INTERVAL_S``)."""

    kyc_digit_model: Path = DEFAULT_MODEL_PATH
    kyc_digit_threshold: float | None = None
    kyc_selfie_copy_distance: float = Field(default=SELFIE_COPY_DISTANCE, ge=0.0, lt=0.6)
    #: Re-reads of a not-yet-committed record before the job is left for redelivery.
    kyc_record_wait_attempts: int = Field(default=5, ge=0, le=20)
    kyc_record_wait_interval_s: float = Field(default=0.5, gt=0.0, le=5.0)


def build_consumer(registry: Registry, settings: BaseServiceSettings) -> Consumer:
    """Wire the handler. Fails fast at start if the vault keys or storage credentials are
    missing; the digit model and the CV packages load on the first job."""
    kyc = KycWorkerSettings(secrets_dir=settings.secrets_dir)
    handler = KycVerifyHandler(
        verdicts=SqlKycVerdicts(registry.engine),
        store=S3ObjectStore(storage_client(settings), settings.kyc_bucket),
        vision=CvVision(kyc.kyc_digit_model, threshold=kyc.kyc_digit_threshold),
        vault=Vault.from_settings(settings),
        selfie_copy_distance=kyc.kyc_selfie_copy_distance,
        record_wait_attempts=kyc.kyc_record_wait_attempts,
        record_wait_interval_s=kyc.kyc_record_wait_interval_s,
        redis=registry.redis,
        logger=logging.getLogger("worker.identity.kyc"),
    )

    async def handle(envelope: Envelope, ctx: HandlerContext) -> None:
        await handler.handle(envelope, ctx)

    # concurrency 1 + batch 1: native code (dlib, OpenCV) can crash the process.
    return Consumer(
        KYC_VERIFY,
        GROUPS[KYC_VERIFY],
        handle,
        concurrency=1,
        batch=1,
        on_dead=handler.on_dead,
    )


__all__ = ["DEFAULT_MODEL_PATH", "KycWorkerSettings", "build_consumer"]
