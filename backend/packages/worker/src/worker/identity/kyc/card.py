"""Find the ID card on a photo, deskew it, and cut the National ID number into glyphs (ADR-014 §1).

Ported from the P0-03 spike (``spike/ocr_probe.py``), which split 6/6 synthetic numbers. Layout
boxes are the spike card's (856 x 540 px upright card, ID-1 ratio). ``cv2`` and ``numpy`` are
imported inside the functions: CI has no ``cv`` extra.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Final

if TYPE_CHECKING:
    import numpy as np

CARD_W: Final = 856
CARD_H: Final = 540
# Regions on the upright card (x0, y0, x1, y1).
FRONT_NAME_BOX: Final = (270, 100, 836, 225)
FRONT_ADDRESS_BOX: Final = (270, 240, 836, 340)
FRONT_NUMBER_BOX: Final = (270, 400, 836, 490)
BACK_NUMBER_BOX: Final = (270, 100, 836, 200)
MIN_BLOB_AREA: Final = 30
#: Decompression-bomb guard: a few KB of PNG can decode to gigabytes. The app sends <= 1920x1080.
MAX_IMAGE_PIXELS: Final = 4096 * 4096
NUMBER_GLYPHS: Final = 14

Box = tuple[int, int, int, int]


class CardNotFoundError(ValueError):
    """No card-like region on the photo."""


def check_dimensions(data: bytes) -> tuple[int, int]:
    """``(width, height)`` from the image header only (nothing decoded); ``ValueError`` if it is
    not an image or has more than :data:`MAX_IMAGE_PIXELS` pixels."""
    import io

    from PIL import Image, UnidentifiedImageError

    try:
        with Image.open(io.BytesIO(data)) as image:
            width, height = image.size
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError("image is not decodable") from exc
    if width * height > MAX_IMAGE_PIXELS:
        raise ValueError("image is too large")
    return width, height


def decode_gray(data: bytes) -> np.ndarray:
    """JPEG/PNG bytes → 8-bit grayscale; ``ValueError`` if not decodable or too large."""
    import cv2
    import numpy as np

    check_dimensions(data)
    image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    if image is None or image.size == 0:
        raise ValueError("image is not decodable")
    return image


def _order_corners(pts: np.ndarray) -> np.ndarray:
    import numpy as np

    s = pts.sum(axis=1)
    d = pts[:, 1] - pts[:, 0]
    return np.array([pts[np.argmin(s)], pts[np.argmin(d)], pts[np.argmax(s)], pts[np.argmax(d)]])


def deskew_card(gray: np.ndarray) -> np.ndarray:
    """Find the (lighter) card on the photo and warp it upright to ``CARD_W x CARD_H``."""
    import cv2
    import numpy as np

    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    _, mask = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        raise CardNotFoundError
    card = max(contours, key=cv2.contourArea)
    if cv2.contourArea(card) < 0.15 * gray.shape[0] * gray.shape[1]:
        raise CardNotFoundError
    corners = _order_corners(cv2.boxPoints(cv2.minAreaRect(card)).astype(np.float32))
    target = np.array(
        [[0, 0], [CARD_W - 1, 0], [CARD_W - 1, CARD_H - 1], [0, CARD_H - 1]], np.float32
    )
    matrix = cv2.getPerspectiveTransform(corners.astype(np.float32), target)
    warped: np.ndarray = cv2.warpPerspective(gray, matrix, (CARD_W, CARD_H), flags=cv2.INTER_CUBIC)
    return warped


def glyph_boxes(region: np.ndarray) -> list[Box]:
    """Ink blobs ``(x, y, w, h)`` left to right; horizontally overlapping parts merged."""
    import cv2

    blurred = cv2.GaussianBlur(region, (3, 3), 0)
    _, ink = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    _, _, stats, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    merged: list[Box] = []
    rows: list[list[Any]] = sorted(stats[1:].tolist(), key=lambda s: s[0])
    for x, y, w, h, area in rows:
        if area < MIN_BLOB_AREA:
            continue
        if merged and x <= merged[-1][0] + merged[-1][2] - 2:
            mx, my, mw, mh = merged[-1]
            nx, ny = min(mx, x), min(my, y)
            merged[-1] = (nx, ny, max(mx + mw, x + w) - nx, max(my + mh, y + h) - ny)
        else:
            merged.append((int(x), int(y), int(w), int(h)))
    return merged


def cut_glyphs(region: np.ndarray) -> tuple[list[np.ndarray], list[Box]]:
    """Grayscale crops of every glyph in ``region`` (left to right) and their boxes."""
    boxes = glyph_boxes(region)
    return [region[y : y + h, x : x + w] for x, y, w, h in boxes], boxes


def crop(card: np.ndarray, box: Box) -> np.ndarray:
    x0, y0, x1, y1 = box
    return card[y0:y1, x0:x1]


def number_box(side: str) -> Box:
    return FRONT_NUMBER_BOX if side == "front" else BACK_NUMBER_BOX
