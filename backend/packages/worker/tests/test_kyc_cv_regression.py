"""ADR-014 acceptance bar: the 6 synthetic sides in ``infra/seed/sample-images`` read exactly.

Marked ``cv``: needs the worker's ``cv`` extra and the digit model trained at image build time, so
it runs in the ``cv-test`` image (see ``backend/packages/worker/Dockerfile``) and is skipped in
CI. Ground truth comes from the spike's ``card_data()`` (same seed as the cards). Prints only
match flags and confidences, never a number.
"""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path
from types import ModuleType

import pytest

pytestmark = pytest.mark.cv
pytest.importorskip("cv2")
pytest.importorskip("numpy")

from worker.identity.kyc import national_id  # noqa: E402
from worker.identity.kyc.digits import DEFAULT_MODEL_PATH  # noqa: E402
from worker.identity.kyc.pipeline import CvVision  # noqa: E402

HERE = Path(__file__).resolve().parent
_REPO_SAMPLES = "../../../../infra/seed/sample-images"  # from this folder, in a repo checkout
SAMPLES = Path(os.environ.get("KYC_SAMPLE_IMAGES") or (HERE / _REPO_SAMPLES).resolve())
MODEL = Path(os.environ.get("KYC_DIGIT_MODEL", str(DEFAULT_MODEL_PATH)))


def _spike() -> ModuleType:
    path = HERE.parent / "spike" / "make_synthetic_id.py"
    spec = importlib.util.spec_from_file_location("make_synthetic_id", path)
    if spec is None or spec.loader is None:
        pytest.skip("spike card generator not available")
    module = importlib.util.module_from_spec(spec)
    sys.modules["make_synthetic_id"] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def truth() -> dict[int, str]:
    return {card.index: card.national_id for card in _spike().card_data()}


@pytest.fixture(scope="module")
def vision() -> CvVision:
    if not MODEL.is_file():
        pytest.skip(f"digit model not found at {MODEL}")
    return CvVision(MODEL)


def _image(side: str, index: int) -> bytes:
    path = SAMPLES / f"synthetic_id_{side}_{index}.png"
    if not path.is_file():
        pytest.skip(f"sample image missing: {path.name}")
    return path.read_bytes()


@pytest.mark.parametrize("index", [1, 2, 3])
@pytest.mark.parametrize("side", ["front", "back"])
def test_number_is_read_exactly(
    vision: CvVision, truth: dict[int, str], side: str, index: int
) -> None:
    read = vision.read_number(_image(side, index), side)
    exact = read.digits == truth[index]
    print(
        f"\ncard {index} {side}: exact={exact} "
        f"conf min={read.min_confidence:.2f} max={read.max_confidence:.2f}"
    )
    assert exact


@pytest.mark.parametrize("index", [1, 2, 3])
def test_both_sides_pass_the_structure_check(
    vision: CvVision, truth: dict[int, str], index: int
) -> None:
    front = vision.read_number(_image("front", index), "front").digits
    back = vision.read_number(_image("back", index), "back").digits
    assert national_id.accept(front, back) == truth[index]


def test_silhouette_card_has_no_face(vision: CvVision) -> None:
    pytest.importorskip("face_recognition")
    front = _image("front", 1)
    assert vision.count_faces(front) == 0
    assert vision.face_distance(front, front) is None  # → FACE_MISMATCH (AC3)


def test_text_fields_never_raise(vision: CvVision) -> None:
    pytest.importorskip("pytesseract")
    fields = vision.read_text_fields(_image("front", 1))
    assert set(fields) == {"name", "address"}


def test_decompression_bomb_is_refused_before_decoding(vision: CvVision) -> None:
    import io

    from PIL import Image

    buffer = io.BytesIO()
    Image.new("L", (5000, 5000), 255).save(buffer, format="PNG")  # a few KB, 25 MP decoded
    data = buffer.getvalue()
    assert len(data) < 100_000
    assert vision.read_number(data, "front").digits is None  # → ID_UNREADABLE
    with pytest.raises(ValueError, match="too large"):
        vision.count_faces(data)  # → LIVENESS_FAILED
