"""Name and address from the ID front with Tesseract ``ara+eng`` (ADR-014 §5): best effort only.

A weak or failed read never rejects an attempt; the result is stored encrypted as
``ocr_fields_encrypted`` (JSON ``{name, address}``). The National ID **number** is never read here
(ADR-014). ``pytesseract`` is imported inside the function. Never log the text.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from worker.identity.kyc.card import FRONT_ADDRESS_BOX, FRONT_NAME_BOX, Box, crop, glyph_boxes

if TYPE_CHECKING:
    import numpy as np

TARGET_GLYPH_PX: Final = 22  # from the P0-03 spike's scale sweep
CONFIG: Final = "--psm 6"


def _prepare(card: np.ndarray, box: Box) -> np.ndarray:
    """Crop → scale so the median glyph is ``TARGET_GLYPH_PX`` tall → adaptive threshold."""
    import cv2

    region = crop(card, box)
    heights = sorted(h for _, _, _, h in glyph_boxes(region))
    median_h = heights[len(heights) // 2] if heights else region.shape[0] / 3
    scale = TARGET_GLYPH_PX / max(median_h, 1)
    region = cv2.resize(
        region, None, fx=scale, fy=scale,
        interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC,
    )  # fmt: skip
    region = cv2.GaussianBlur(region, (3, 3), 0)
    binary = cv2.adaptiveThreshold(
        region, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 15
    )
    return cv2.copyMakeBorder(binary, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)


def read(card: np.ndarray) -> dict[str, str]:
    """``{"name": …, "address": …}`` from an upright front card; empty strings on failure."""
    import pytesseract

    fields = {}
    for name, box in (("name", FRONT_NAME_BOX), ("address", FRONT_ADDRESS_BOX)):
        try:
            text = pytesseract.image_to_string(_prepare(card, box), lang="ara+eng", config=CONFIG)
        except Exception:
            text = ""
        fields[name] = " ".join(text.split())
    return fields
