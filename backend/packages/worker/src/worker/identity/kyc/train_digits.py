"""Train the Arabic-Indic digit classifier at worker image build time (ADR-014 §2).

    python -m worker.identity.kyc.train_digits --out /opt/citypulse/models/digits.yml

Renders random 14-digit numbers with several Arabic fonts that are **not** the test cards' font
(Noto Naskh Arabic is excluded), augments them with a fixed seed (rotation ±5°, blur, noise, stroke
width, contrast, scale), cuts them with the same segmentation as verification, and fits
:class:`~worker.identity.kyc.digits.DigitClassifier`. Deterministic: same fonts + seed → same model.
No model file is committed; the image build writes it.
"""

from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Final

from worker.identity.kyc.digits import DigitClassifier, region_features
from worker.identity.kyc.national_id import ARABIC_INDIC

if TYPE_CHECKING:
    import numpy as np
    from PIL import ImageFont

SEED: Final = 20261206
FONT_DIRS: Final = (Path("/usr/share/fonts"),)
#: Test-card font family: never used for training (ADR-014 §2).
EXCLUDED: Final = ("NotoNaskhArabic",)
#: Font files we train on (exact names; Debian packages fonts-hosny-amiri, fonts-sil-lateef,
#: fonts-sil-scheherazade, fonts-dejavu-core, fonts-freefont-ttf, fonts-noto-core, fonts-arabeyes).
#: Readable text faces only: decorative faces would teach shapes no ID card uses.
WANTED: Final = frozenset(
    {
        "Amiri-Regular.ttf", "Amiri-Bold.ttf",
        "Lateef-Regular.ttf", "Lateef-Bold.ttf",
        "Scheherazade-Regular.ttf", "Scheherazade-Bold.ttf",
        "DejaVuSans.ttf", "DejaVuSans-Bold.ttf",
        "FreeSerif.ttf", "FreeSerifBold.ttf",
        "NotoSansArabic-Regular.ttf", "NotoSansArabic-Bold.ttf",
        "NotoKufiArabic-Regular.ttf", "NotoKufiArabic-Bold.ttf",
        "ae_AlArabiya.ttf", "ae_Arab.ttf", "ae_Furat.ttf", "ae_Salem.ttf",
    }
)  # fmt: skip
MIN_FONTS: Final = 3


def find_fonts(dirs: Sequence[Path] = FONT_DIRS) -> list[Path]:
    paths = sorted(
        {
            p
            for d in dirs
            if d.is_dir()
            for p in d.rglob("*")
            if p.suffix.lower() in {".ttf", ".otf"}
        }
    )
    return [
        p for p in paths if p.name in WANTED and not any(p.name.startswith(x) for x in EXCLUDED)
    ]


def has_digits(font: ImageFont.FreeTypeFont) -> bool:
    """True if every Arabic-Indic digit has its own glyph (not the .notdef box)."""
    missing = bytes(font.getmask(""))
    masks = [bytes(font.getmask(ch)) for ch in ARABIC_INDIC]
    return all(m != missing and any(m) for m in masks) and len(set(masks)) == 10


def render(digits: str, font: ImageFont.FreeTypeFont, rng: np.random.Generator) -> np.ndarray:
    """Draw one number (each digit at its own advance + a random gap), dark ink on light."""
    import numpy as np
    from PIL import Image, ImageDraw

    size = int(font.size)
    gaps = rng.integers(max(2, size // 10), max(4, size // 3), len(digits))
    widths = [font.getbbox(ARABIC_INDIC[int(d)])[2] for d in digits]
    width = int(sum(widths) + gaps.sum() + 2 * size)
    height = int(size * 2.2)
    background = int(rng.integers(185, 250))
    ink = int(rng.integers(0, 80))
    image = Image.new("L", (width, height), background)
    draw = ImageDraw.Draw(image)
    x = float(size)
    baseline = size * 1.5
    for d, w, gap in zip(digits, widths, gaps, strict=True):
        draw.text((x, baseline), ARABIC_INDIC[int(d)], font=font, fill=ink, anchor="ls")
        x += w + int(gap)
    return np.asarray(image)


def augment(gray: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    import cv2
    import numpy as np

    h, w = gray.shape
    border = int(np.median(gray))
    angle = float(rng.uniform(-5, 5))
    matrix = cv2.getRotationMatrix2D((w / 2, h / 2), angle, float(rng.uniform(0.85, 1.15)))
    out = cv2.warpAffine(
        gray, matrix, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT,
        borderValue=border,
    )  # fmt: skip
    stroke = int(rng.integers(-1, 2))  # -1 thinner, 0 same, +1 bolder (ink is dark)
    if stroke:
        kernel = np.ones((2, 2), np.uint8)
        out = cv2.erode(out, kernel) if stroke > 0 else cv2.dilate(out, kernel)
    if rng.random() < 0.5:  # resample like the perspective warp does
        f = float(rng.uniform(0.6, 0.95))
        small = cv2.resize(out, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
        out = cv2.resize(small, (w, h), interpolation=cv2.INTER_CUBIC)
    sigma = float(rng.uniform(0, 1.4))
    if sigma > 0.2:
        out = cv2.GaussianBlur(out, (0, 0), sigma)
    noise = float(rng.uniform(0, 12))
    if noise > 1:
        out = np.clip(out.astype(np.float32) + rng.normal(0, noise, out.shape), 0, 255)
    return out.astype(np.uint8)


def samples(
    fonts: Sequence[Path], per_font: int, seed: int = SEED
) -> Iterator[tuple[np.ndarray, np.ndarray]]:
    """``(features, labels)`` per rendered number whose segmentation found exactly 14 glyphs."""
    import numpy as np
    from PIL import ImageFont

    rng = np.random.default_rng(seed)
    for path in fonts:
        for _ in range(per_font):
            font = ImageFont.truetype(str(path), int(rng.integers(34, 62)))
            digits = "".join(str(int(d)) for d in rng.integers(0, 10, 14))
            features = region_features(augment(render(digits, font, rng), rng))
            if features.shape[0] == len(digits):
                yield features, np.array([int(d) for d in digits], np.int32)


def train(out: Path, *, per_font: int = 60, seed: int = SEED) -> int:
    import numpy as np
    from PIL import ImageFont

    started = time.perf_counter()
    fonts = [p for p in find_fonts() if has_digits(ImageFont.truetype(str(p), 40))]
    print(f"fonts: {len(fonts)} -> {', '.join(p.name for p in fonts)}")
    if len(fonts) < MIN_FONTS:
        print(f"need at least {MIN_FONTS} Arabic fonts, found {len(fonts)}", file=sys.stderr)
        return 1
    feats, labels, kept = [], [], 0
    for f, y in samples(fonts, per_font, seed):
        feats.append(f)
        labels.append(y)
        kept += 1
    x = np.vstack(feats)
    y = np.concatenate(labels)
    model = DigitClassifier.fit(x, y)
    out.parent.mkdir(parents=True, exist_ok=True)
    model.save(out)
    print(
        f"numbers kept: {kept}/{len(fonts) * per_font}; glyphs: {len(y)}; "
        f"per digit: {np.bincount(y, minlength=10).tolist()}; "
        f"model: {out} ({out.stat().st_size // 1024} KiB); {time.perf_counter() - started:.1f} s"
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--per-font", type=int, default=60)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args(argv)
    return train(args.out, per_font=args.per_font, seed=args.seed)


if __name__ == "__main__":
    sys.exit(main())
