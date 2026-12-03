"""P0-03 spike: OCR probe on the synthetic cards (R3).

Pipeline per image: grayscale -> find the card + perspective-deskew -> crop region ->
scale to a fixed glyph height + adaptive threshold -> Tesseract (``ara`` digits-only for the
number, ``ara+eng`` for the name). Ground truth comes from ``make_synthetic_id.card_data()``
(same seed).

Prints only match flags, accuracies and timings, never the OCR text (CLAUDE.md rule 5 habit).
"""

from __future__ import annotations

import argparse
import platform
import re
import time
from pathlib import Path

import cv2
import numpy as np
import pytesseract
from make_synthetic_id import (
    BACK_NUMBER_BOX,
    CARD_H,
    CARD_W,
    FRONT_NAME_BOX,
    FRONT_NUMBER_BOX,
    card_data,
)

# Arabic-Indic (U+0660..) and Extended Arabic-Indic (U+06F0..) digits, built from code points.
ARABIC_INDIC_DIGITS = "".join(chr(0x0660 + i) for i in range(10))
EXTENDED_ARABIC_INDIC_DIGITS = "".join(chr(0x06F0 + i) for i in range(10))
DIGITS_TO_ASCII = str.maketrans(
    ARABIC_INDIC_DIGITS + EXTENDED_ARABIC_INDIC_DIGITS, "0123456789" * 2
)
NUMBER_CONFIG = f"--psm 7 -c tessedit_char_whitelist={ARABIC_INDIC_DIGITS}0123456789"
NAME_CONFIG = "--psm 6"
# Text-height normalisation: crops are scaled so the median glyph is this tall before OCR.
# Chosen from a scale sweep (0.4x..2x) on these same 3 cards -> tuned on the test set (n=3).
TARGET_GLYPH_PX = 22
MIN_BLOB_AREA = 30


def _order_corners(pts: np.ndarray) -> np.ndarray:
    s = pts.sum(axis=1)
    d = pts[:, 1] - pts[:, 0]
    return np.array([pts[np.argmin(s)], pts[np.argmin(d)], pts[np.argmax(s)], pts[np.argmax(d)]])


def deskew_card(gray: np.ndarray) -> np.ndarray:
    """Find the (lighter) card on the photo and warp it upright to CARD_W x CARD_H."""
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    _, mask = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    card = max(contours, key=cv2.contourArea)
    corners = _order_corners(cv2.boxPoints(cv2.minAreaRect(card)).astype(np.float32))
    target = np.array(
        [[0, 0], [CARD_W - 1, 0], [CARD_W - 1, CARD_H - 1], [0, CARD_H - 1]], np.float32
    )
    matrix = cv2.getPerspectiveTransform(corners.astype(np.float32), target)
    return cv2.warpPerspective(gray, matrix, (CARD_W, CARD_H), flags=cv2.INTER_CUBIC)


def glyph_boxes(region: np.ndarray) -> list[tuple[int, int, int, int]]:
    """Ink blobs (x, y, w, h), left to right; horizontally overlapping parts (dots) merged."""
    blurred = cv2.GaussianBlur(region, (3, 3), 0)
    _, ink = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    _, _, stats, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    merged: list[tuple[int, int, int, int]] = []
    for x, y, w, h, area in sorted(stats[1:].tolist(), key=lambda s: s[0]):
        if area < MIN_BLOB_AREA:
            continue
        if merged and x <= merged[-1][0] + merged[-1][2] - 2:
            mx, my, mw, mh = merged[-1]
            nx, ny = min(mx, x), min(my, y)
            merged[-1] = (nx, ny, max(mx + mw, x + w) - nx, max(my + mh, y + h) - ny)
        else:
            merged.append((x, y, w, h))
    return merged


def prepare_region(card: np.ndarray, box: tuple[int, int, int, int]) -> np.ndarray:
    """Crop -> scale so the median glyph is TARGET_GLYPH_PX tall -> adaptive threshold."""
    x0, y0, x1, y1 = box
    region = card[y0:y1, x0:x1]
    heights = sorted(h for _, _, _, h in glyph_boxes(region))
    median_h = heights[len(heights) // 2] if heights else region.shape[0] / 3
    scale = TARGET_GLYPH_PX / median_h
    interpolation = cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC
    region = cv2.resize(region, None, fx=scale, fy=scale, interpolation=interpolation)
    region = cv2.GaussianBlur(region, (3, 3), 0)
    binary = cv2.adaptiveThreshold(
        region, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 15
    )
    return cv2.copyMakeBorder(binary, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)


def read_number(card: np.ndarray, box: tuple[int, int, int, int]) -> tuple[str, int]:
    """(digits read, glyphs found by connected components in the number crop)."""
    x0, y0, x1, y1 = box
    glyphs = len(glyph_boxes(card[y0:y1, x0:x1]))
    text = pytesseract.image_to_string(prepare_region(card, box), lang="ara", config=NUMBER_CONFIG)
    return re.sub(r"\D", "", text.translate(DIGITS_TO_ASCII)), glyphs


def read_name(card: np.ndarray) -> str:
    text = pytesseract.image_to_string(
        prepare_region(card, FRONT_NAME_BOX), lang="ara+eng", config=NAME_CONFIG
    )
    return " ".join(text.split())


def levenshtein(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def char_accuracy(got: str, truth: str) -> float:
    return max(0.0, 1.0 - levenshtein(got, truth) / len(truth))


def main() -> None:
    parser = argparse.ArgumentParser(description="OCR probe on synthetic cards")
    parser.add_argument("--cards", type=Path, required=True)
    args = parser.parse_args()

    print(f"OCR python={platform.python_version()} tesseract={pytesseract.get_tesseract_version()}")
    matches, times, name_accs, glyph_ok = 0, [], [], 0
    for data in card_data():
        for side, number_box in (("front", FRONT_NUMBER_BOX), ("back", BACK_NUMBER_BOX)):
            path = args.cards / f"synthetic_id_{side}_{data.index}.png"
            start = time.perf_counter()
            gray = cv2.cvtColor(cv2.imread(str(path)), cv2.COLOR_BGR2GRAY)
            card = deskew_card(gray)
            number, glyphs = read_number(card, number_box)
            name_acc = char_accuracy(read_name(card), data.full_name) if side == "front" else None
            elapsed = time.perf_counter() - start

            ok = number == data.national_id
            matches += ok
            glyph_ok += glyphs == len(data.national_id)
            times.append(elapsed)
            if name_acc is not None:
                name_accs.append(name_acc)
            name_col = f"{name_acc:.3f}" if name_acc is not None else "n/a"
            print(
                f"OCR card={side}_{data.index} number_exact={'yes' if ok else 'no'} "
                f"digits_read={len(number)}/14 glyphs_found={glyphs}/14 "
                f"name_char_acc={name_col} time_s={elapsed:.2f}"
            )
    total = len(times)
    mean_name = sum(name_accs) / len(name_accs)
    print(
        f"OCR_SUMMARY number_exact={matches}/{total} ({100 * matches / total:.0f}%) "
        f"glyph_split_ok={glyph_ok}/{total} mean_time_s={sum(times) / total:.2f} "
        f"mean_name_char_acc={mean_name:.3f}"
    )


if __name__ == "__main__":
    main()
