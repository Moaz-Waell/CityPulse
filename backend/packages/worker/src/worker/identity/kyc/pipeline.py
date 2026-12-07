"""The ``kyc.verify`` checks, in the order of architecture.md §15 (first failure wins):

``UPLOAD_MISSING`` → ``LIVENESS_FAILED`` (incl. a selfie that is a copy of the ID photo) →
``ID_UNREADABLE`` → ``FACE_MISMATCH`` → (the handler: ``DUPLICATE_IDENTITY``) → ``VERIFIED``.

:func:`run_checks` is plain, synchronous orchestration over two ports (``ObjectStore`` for the
bytes, ``Vision`` for the CV work), so every rejection path is unit-tested in CI with fakes. The
handler calls it through ``asyncio.to_thread``. :class:`CvVision` is the real implementation; it
imports OpenCV, ``face_recognition`` and Tesseract only when called.

The returned :class:`Checked` holds the plaintext number and OCR fields **only** until the
handler encrypts them; its ``repr`` hides them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from identity.domain.kyc import FACE_DISTANCE_THRESHOLD, SELFIE_COPY_DISTANCE, KycRejection
from worker.identity.kyc import liveness, national_id
from worker.identity.kyc.storage import ObjectStore, ObjectTooLargeError

if TYPE_CHECKING:
    from worker.identity.kyc.digits import DigitClassifier


@dataclass(frozen=True, slots=True)
class NumberRead:
    """One side's number (ASCII) if all 14 glyphs passed the confidence gate; never logged."""

    digits: str | None = field(repr=False)
    min_confidence: float = 0.0
    max_confidence: float = 0.0


class Vision(Protocol):
    def count_faces(self, image: bytes) -> int:
        """Faces on a photo; ``ValueError`` if it cannot be decoded."""
        ...

    def read_number(self, image: bytes, side: str) -> NumberRead:
        """Number of the ``front``/``back`` side; ``digits=None`` if it cannot be read."""
        ...

    def read_text_fields(self, id_front: bytes) -> dict[str, str]:
        """Best-effort ``{name, address}``; never raises."""
        ...

    def face_distance(self, id_front: bytes, selfie: bytes) -> float | None:
        """``None`` if either photo has no face."""
        ...


@dataclass(frozen=True, slots=True)
class Job:
    keys: dict[str, str]
    challenge: str
    completed_at: str
    submitted_at: datetime


@dataclass(frozen=True, slots=True)
class Checked:
    rejection: KycRejection | None
    liveness_passed: bool | None = None
    national_id: str | None = field(default=None, repr=False)
    ocr_fields: dict[str, str] | None = field(default=None, repr=False)
    face_distance: float | None = None
    confidence: tuple[float, float] | None = None  # min/max over both sides (loggable)


def _fetch_all(store: ObjectStore, keys: dict[str, str]) -> dict[str, bytes | None] | None:
    """Bytes per document (``None`` = too large); ``None`` overall if any object is missing."""
    found: dict[str, bytes | None] = {}
    for doc in ("id_front", "id_back", "selfie"):
        try:
            data = store.fetch(keys[doc])
        except ObjectTooLargeError:
            found[doc] = None
            continue
        if data is None:
            return None
        found[doc] = data
    return found


def run_checks(
    job: Job,
    store: ObjectStore,
    vision: Vision,
    *,
    selfie_copy_distance: float = SELFIE_COPY_DISTANCE,
) -> Checked:
    """``selfie_copy_distance``: a selfie whose face is closer than this to the ID photo is a copy
    of the ID photo, not a live capture → ``LIVENESS_FAILED`` (architect review of P2-02)."""
    objects = _fetch_all(store, job.keys)
    if objects is None:
        return Checked(KycRejection.UPLOAD_MISSING)

    # Liveness: claims, then exactly one face on a decodable selfie.
    selfie = objects["selfie"]
    faces = 0
    if selfie is not None and liveness.claims_ok(job.challenge, job.completed_at, job.submitted_at):
        try:
            faces = vision.count_faces(selfie)
        except ValueError:
            faces = 0
    if selfie is None or not liveness.passed(
        job.challenge, job.completed_at, job.submitted_at, faces
    ):
        return Checked(KycRejection.LIVENESS_FAILED, liveness_passed=False)

    # Liveness, last part: the selfie must not be a copy of the ID photo. The distance is reused
    # by the face match below (``None`` = no face on the ID photo → FACE_MISMATCH later).
    front, back = objects["id_front"], objects["id_back"]
    distance = vision.face_distance(front, selfie) if front is not None else None
    if distance is not None and distance < selfie_copy_distance:
        return Checked(KycRejection.LIVENESS_FAILED, liveness_passed=False, face_distance=distance)

    # National ID number (ADR-014): both sides, structure check, sides agree.
    if front is None or back is None:
        return Checked(KycRejection.ID_UNREADABLE, liveness_passed=True)
    reads = [vision.read_number(front, "front"), vision.read_number(back, "back")]
    confidence = (
        min(r.min_confidence for r in reads),
        max(r.max_confidence for r in reads),
    )
    number = national_id.accept(reads[0].digits, reads[1].digits)
    if number is None:
        return Checked(KycRejection.ID_UNREADABLE, liveness_passed=True, confidence=confidence)

    ocr = vision.read_text_fields(front)  # best effort, never a reject reason
    rejection = (
        KycRejection.FACE_MISMATCH
        if distance is None or distance > FACE_DISTANCE_THRESHOLD
        else None
    )
    return Checked(
        rejection,
        liveness_passed=True,
        national_id=number,
        ocr_fields=ocr,
        face_distance=distance,
        confidence=confidence,
    )


class CvVision:
    """The real CV stack (worker image, ``cv`` extra). The digit model loads on first use."""

    def __init__(self, model_path: Path, *, threshold: float | None = None) -> None:
        self._model_path = model_path
        self._threshold = threshold
        self._model: DigitClassifier | None = None

    def _digits(self) -> DigitClassifier:
        if self._model is None:
            from worker.identity.kyc.digits import DigitClassifier

            self._model = DigitClassifier.load(self._model_path, threshold=self._threshold)
        return self._model

    def count_faces(self, image: bytes) -> int:
        from worker.identity.kyc import face

        return face.count_faces(image)

    def read_number(self, image: bytes, side: str) -> NumberRead:
        from worker.identity.kyc import card

        try:
            upright = card.deskew_card(card.decode_gray(image))
        except ValueError:  # undecodable or no card
            return NumberRead(None)
        model = self._digits()
        reading = model.read(card.crop(upright, card.number_box(side)))
        return NumberRead(
            reading.digits if model.accepts(reading) else None,
            reading.min_confidence,
            reading.max_confidence,
        )

    def read_text_fields(self, id_front: bytes) -> dict[str, str]:
        from worker.identity.kyc import card, text_fields

        try:
            return text_fields.read(card.deskew_card(card.decode_gray(id_front)))
        except Exception:
            return {"name": "", "address": ""}

    def face_distance(self, id_front: bytes, selfie: bytes) -> float | None:
        from worker.identity.kyc import face

        try:
            return face.distance(id_front, selfie)
        except ValueError:
            return None
