"""Arabic-Indic digit classifier for the National ID number (ADR-014 §1-3, amended in P2-02).

The pinned ``opencv-python-headless`` 5.1 wheel has no ``cv2.ml`` and no ``HOGDescriptor`` (both
moved to contrib in OpenCV 5). So the features are built from OpenCV **core** + numpy: the
normalised glyph's pixels, a HOG (``Sobel`` + ``cartToPolar`` + numpy histograms) and three size
ratios. They are projected with a centred PCA and classified with k-NN in numpy. HOG alone confused
٢/٣ on a font left out of training (2-4 % glyph error); with the pixels the error is ~0 (P2-02
report §10). The model is an OpenCV ``FileStorage`` YAML written at image build time by
:mod:`worker.identity.kyc.train_digits`.

The **same** :func:`region_features` runs in training and at verification time (segmentation,
binarisation, normalisation, features), so the two cannot drift apart.

Confidence of one glyph = share of the ``k`` nearest neighbours that vote for the winning digit.
A number is read only if it has 14 glyphs and every one reaches the threshold. Only per-card
min/max confidence may be logged, never a digit.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final, Self

from worker.identity.kyc.card import Box, glyph_boxes

if TYPE_CHECKING:
    import numpy as np

DEFAULT_MODEL_PATH: Final = Path("/opt/citypulse/models/digits.yml")
MODEL_FORMAT: Final = "citypulse-digits-knn-v1"
GLYPH_PX: Final = 32  # normalised canvas
GLYPH_FIT: Final = 24  # the glyph's longer side inside the canvas
CELL: Final = 8
BINS: Final = 9
HOG_WEIGHT: Final = 0.5
GEOMETRY_WEIGHT: Final = 2.0
N_COMPONENTS: Final = 48
DEFAULT_K: Final = 7
#: 6 of 7 neighbours must agree (tuned on held-out fonts, P2-02 report §10).
DEFAULT_THRESHOLD: Final = 0.85
DIGITS: Final = "0123456789"


def ink_mask(region: np.ndarray) -> np.ndarray:
    """Binary ink mask (ink = 255), same binarisation as :func:`card.glyph_boxes`."""
    import cv2

    blurred = cv2.GaussianBlur(region, (3, 3), 0)
    _, ink = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    return ink


def normalise_glyph(ink_crop: np.ndarray) -> np.ndarray:
    """Tight ink box → longer side ``GLYPH_FIT`` px, centred on a ``GLYPH_PX`` canvas, 0..1."""
    import cv2
    import numpy as np

    ys, xs = np.nonzero(ink_crop)
    canvas = np.zeros((GLYPH_PX, GLYPH_PX), np.float32)
    if len(xs) == 0:
        return canvas
    tight = ink_crop[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
    h, w = tight.shape
    scale = GLYPH_FIT / max(h, w)
    nh, nw = max(1, round(h * scale)), max(1, round(w * scale))
    resized = cv2.resize(tight, (nw, nh), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    y0, x0 = (GLYPH_PX - nh) // 2, (GLYPH_PX - nw) // 2
    canvas[y0 : y0 + nh, x0 : x0 + nw] = resized
    return canvas


def hog(glyph: np.ndarray) -> np.ndarray:
    """Dalal-Triggs HOG on a ``GLYPH_PX`` square: unsigned gradients, ``BINS`` bins, ``CELL`` px
    cells, 2x2-cell blocks (stride 1 cell), L2-Hys normalised."""
    import cv2
    import numpy as np

    gx = cv2.Sobel(glyph, cv2.CV_32F, 1, 0, ksize=1)
    gy = cv2.Sobel(glyph, cv2.CV_32F, 0, 1, ksize=1)
    magnitude, angle = cv2.cartToPolar(gx, gy, angleInDegrees=True)
    bins = np.minimum((np.mod(angle, 180.0) / (180.0 / BINS)).astype(np.int32), BINS - 1)
    cells = GLYPH_PX // CELL
    hist = np.zeros((cells, cells, BINS), np.float32)
    for cy in range(cells):
        for cx in range(cells):
            sl = (slice(cy * CELL, (cy + 1) * CELL), slice(cx * CELL, (cx + 1) * CELL))
            hist[cy, cx] = np.bincount(
                bins[sl].ravel(), weights=magnitude[sl].ravel(), minlength=BINS
            )
    blocks = []
    for by in range(cells - 1):
        for bx in range(cells - 1):
            block = hist[by : by + 2, bx : bx + 2].ravel()
            block = np.minimum(block / np.sqrt(np.sum(block**2) + 1e-6), 0.2)
            blocks.append(block / np.sqrt(np.sum(block**2) + 1e-6))
    return np.concatenate(blocks).astype(np.float32)


def glyph_feature(glyph: np.ndarray, box: Box, median_h: float, median_cy: float) -> np.ndarray:
    """Pixels + weighted HOG + weighted size ratios of one normalised glyph."""
    import numpy as np

    _, y, w, h = box
    geometry = np.array(
        [h / median_h, w / median_h, (y + h / 2 - median_cy) / median_h], np.float32
    )
    parts = [glyph.ravel(), HOG_WEIGHT * hog(glyph), GEOMETRY_WEIGHT * geometry]
    return np.concatenate(parts).astype(np.float32)


def region_features(region: np.ndarray) -> np.ndarray:
    """One feature row per glyph of a number crop (left to right); shape ``(n, d)``."""
    import numpy as np

    boxes = glyph_boxes(region)
    if not boxes:
        return np.zeros((0, 0), np.float32)
    ink = ink_mask(region)
    median_h = float(np.median([b[3] for b in boxes]))
    median_cy = float(np.median([b[1] + b[3] / 2 for b in boxes]))
    rows = [
        glyph_feature(normalise_glyph(ink[y : y + h, x : x + w]), (x, y, w, h), median_h, median_cy)
        for x, y, w, h in boxes
    ]
    return np.vstack(rows)


@dataclass(frozen=True, slots=True)
class Reading:
    """Digits read from one number crop (ASCII) + per-glyph confidence. Keep out of logs."""

    digits: str
    confidences: tuple[float, ...]

    def __repr__(self) -> str:  # never show the digits
        return f"Reading(glyphs={len(self.digits)}, min_conf={self.min_confidence:.2f})"

    @property
    def min_confidence(self) -> float:
        return min(self.confidences, default=0.0)

    @property
    def max_confidence(self) -> float:
        return max(self.confidences, default=0.0)


class DigitClassifier:
    """Centre → PCA → k-NN (numpy)."""

    def __init__(
        self,
        *,
        mean: np.ndarray,
        components: np.ndarray,
        train: np.ndarray,
        labels: np.ndarray,
        k: int = DEFAULT_K,
        threshold: float = DEFAULT_THRESHOLD,
    ) -> None:
        self.mean, self.components = mean, components
        self.train, self.labels = train, labels
        self.k, self.threshold = k, threshold
        self._train_sq = (train**2).sum(axis=1)

    @classmethod
    def fit(
        cls,
        features: np.ndarray,
        labels: np.ndarray,
        *,
        n_components: int = N_COMPONENTS,
        k: int = DEFAULT_K,
        threshold: float = DEFAULT_THRESHOLD,
    ) -> Self:
        import numpy as np

        mean = features.mean(axis=0)
        _, _, vt = np.linalg.svd(features - mean, full_matrices=False)
        components = vt[:n_components].astype(np.float32)
        return cls(
            mean=mean.astype(np.float32),
            components=components,
            train=((features - mean) @ components.T).astype(np.float32),
            labels=labels.astype(np.int32),
            k=k,
            threshold=threshold,
        )

    def save(self, path: Path) -> None:
        import cv2
        import numpy as np

        path.parent.mkdir(parents=True, exist_ok=True)
        fs = cv2.FileStorage(str(path), cv2.FILE_STORAGE_WRITE | cv2.FILE_STORAGE_BASE64)
        try:
            fs.write("format", MODEL_FORMAT)
            fs.write("k", self.k)
            fs.write("threshold", self.threshold)
            fs.write("mean", self.mean.reshape(1, -1))
            fs.write("components", self.components)
            fs.write("train", self.train)
            fs.write("labels", self.labels.reshape(-1, 1).astype(np.int32))
        finally:
            fs.release()

    @classmethod
    def load(cls, path: Path = DEFAULT_MODEL_PATH, *, threshold: float | None = None) -> Self:
        import cv2

        if not path.is_file():
            raise FileNotFoundError(f"digit model not found: {path}")
        fs = cv2.FileStorage(str(path), cv2.FILE_STORAGE_READ)
        try:
            if fs.getNode("format").string() != MODEL_FORMAT:
                raise ValueError("unknown digit model format")
            return cls(
                mean=fs.getNode("mean").mat().ravel(),
                components=fs.getNode("components").mat(),
                train=fs.getNode("train").mat(),
                labels=fs.getNode("labels").mat().ravel(),
                k=int(fs.getNode("k").real()),
                threshold=(
                    float(fs.getNode("threshold").real()) if threshold is None else threshold
                ),
            )
        finally:
            fs.release()

    def predict(self, features: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """``(labels, confidences)`` for each feature row."""
        import numpy as np

        z = (features - self.mean) @ self.components.T
        d2 = (z**2).sum(axis=1)[:, None] + self._train_sq[None, :] - 2.0 * (z @ self.train.T)
        nearest = np.argpartition(d2, self.k, axis=1)[:, : self.k]
        votes = self.labels[nearest]
        counts = np.stack([(votes == digit).sum(axis=1) for digit in range(10)], axis=1)
        winners = counts.argmax(axis=1)
        return winners.astype(np.int32), (counts.max(axis=1) / self.k).astype(np.float32)

    def read(self, region: np.ndarray) -> Reading:
        """Read every glyph of a number crop. The caller checks length and confidence."""
        features = region_features(region)
        if features.shape[0] == 0:
            return Reading("", ())
        labels, confidences = self.predict(features)
        return Reading(
            "".join(DIGITS[i] for i in labels.tolist()),
            tuple(float(c) for c in confidences.tolist()),
        )

    def accepts(self, reading: Reading, length: int = 14) -> bool:
        return len(reading.digits) == length and reading.min_confidence >= self.threshold - 1e-6
