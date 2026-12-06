"""Faces on the selfie and the ID photo (``face_recognition`` 1.3, HOG detector, ADR-014 §6).

``face_recognition_models`` is imported before ``face_recognition`` (CLAUDE.md §2); both, like
Pillow and numpy, only inside functions (CI has no ``cv`` extra). Only distances are ever logged.
"""

from __future__ import annotations

import importlib
import io
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import numpy as np


#: Longest side for face detection: bounds CPU/memory of the HOG detector (and its upsampling).
MAX_SIDE = 1920


def load_rgb(data: bytes) -> np.ndarray:
    """Image bytes → upright RGB array (EXIF orientation applied, longest side ≤ ``MAX_SIDE``);
    ``ValueError`` if broken or too large to decode safely."""
    import numpy as np
    from PIL import Image, ImageOps, UnidentifiedImageError

    from worker.identity.kyc.card import check_dimensions

    check_dimensions(data)
    try:
        with Image.open(io.BytesIO(data)) as image:
            upright = (ImageOps.exif_transpose(image) or image).convert("RGB")
            upright.thumbnail((MAX_SIDE, MAX_SIDE))
            return np.asarray(upright)
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("image is not decodable") from exc


def _face_recognition() -> Any:
    importlib.import_module("face_recognition_models")  # first: CLAUDE.md §2
    import face_recognition

    return face_recognition


def locate(image: np.ndarray) -> list[tuple[int, int, int, int]]:
    """Face boxes ``(top, right, bottom, left)``; one more upsample if none is found (small,
    printed ID photos)."""
    fr = _face_recognition()
    boxes: list[tuple[int, int, int, int]] = fr.face_locations(
        image, number_of_times_to_upsample=1, model="hog"
    )
    if not boxes:
        boxes = fr.face_locations(image, number_of_times_to_upsample=2, model="hog")
    return boxes


def count_faces(data: bytes) -> int:
    return len(locate(load_rgb(data)))


def largest_encoding(data: bytes) -> np.ndarray | None:
    """128-d encoding of the largest face, or ``None`` if there is no face."""
    image = load_rgb(data)
    boxes = locate(image)
    if not boxes:
        return None
    largest = max(boxes, key=lambda b: (b[2] - b[0]) * (b[1] - b[3]))
    fr = _face_recognition()
    encodings = fr.face_encodings(image, known_face_locations=[largest], num_jitters=1)
    return encodings[0] if encodings else None


def distance(id_photo: bytes, selfie: bytes) -> float | None:
    """Face distance ID photo ↔ selfie; ``None`` if either image has no face."""
    fr = _face_recognition()
    a, b = largest_encoding(id_photo), largest_encoding(selfie)
    if a is None or b is None:
        return None
    return float(fr.face_distance([a], b)[0])
