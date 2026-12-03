"""P0-03 spike: face-match probe (R4).

Expects LOCAL, gitignored photos of consenting teammates in ``spike/faces/`` (mounted read-only
at run time, never copied into an image):
    same_1.*, same_2.*  two photos of teammate A
    id_crop.*           an ID-style (printed / mock card) photo of teammate A
    other_1.*           a photo of teammate B
Prints only role labels, distances, scores and timings. It never prints file names, paths or
face encodings, and writes nothing to disk.
"""

from __future__ import annotations

import argparse
import platform
import time
from itertools import combinations
from pathlib import Path

import face_recognition
import numpy as np

ROLES = ("same_1", "same_2", "id_crop", "other_1")
PERSON = {"same_1": "A", "same_2": "A", "id_crop": "A", "other_1": "B"}
DEFAULT_THRESHOLD = 0.6
EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp")


def find_photo(folder: Path, role: str) -> Path | None:
    for ext in EXTENSIONS:
        for candidate in (folder / f"{role}{ext}", folder / f"{role}{ext.upper()}"):
            if candidate.is_file():
                return candidate
    return None


def encode(path: Path) -> tuple[np.ndarray | None, int, float]:
    """Return (encoding of the largest face or None, faces found, seconds)."""
    start = time.perf_counter()
    image = face_recognition.load_image_file(str(path))
    boxes = face_recognition.face_locations(image, number_of_times_to_upsample=1, model="hog")
    if not boxes:  # small or printed ID photos: try one more upsample
        boxes = face_recognition.face_locations(image, number_of_times_to_upsample=2, model="hog")
    if not boxes:
        return None, 0, time.perf_counter() - start
    largest = max(boxes, key=lambda b: (b[2] - b[0]) * (b[1] - b[3]))
    encoding = face_recognition.face_encodings(
        image, known_face_locations=[largest], num_jitters=1
    )[0]
    return encoding, len(boxes), time.perf_counter() - start


def score(distance: float) -> float:
    """face_match_score as stored in kyc_records (NUMERIC(4,3))."""
    return round(max(0.0, 1.0 - distance), 3)


def main() -> None:
    parser = argparse.ArgumentParser(description="Face-match probe on local photos")
    parser.add_argument("--faces", type=Path, required=True)
    args = parser.parse_args()
    print(f"FACE python={platform.python_version()}")

    encodings: dict[str, np.ndarray] = {}
    for role in ROLES:
        path = find_photo(args.faces, role) if args.faces.is_dir() else None
        if path is None:
            print(f"FACE role={role} status=missing")
            continue
        encoding, found, seconds = encode(path)
        print(f"FACE role={role} faces_detected={found} encode_time_s={seconds:.2f}")
        if encoding is not None:
            encodings[role] = encoding

    same, diff = [], []
    for a, b in combinations([r for r in ROLES if r in encodings], 2):
        distance = float(face_recognition.face_distance([encodings[a]], encodings[b])[0])
        kind = "same" if PERSON[a] == PERSON[b] else "different"
        (same if kind == "same" else diff).append(distance)
        print(
            f"FACE pair={a}~{b} person={kind} distance={distance:.3f} "
            f"face_match_score={score(distance):.3f}"
        )

    if not same or not diff:
        print("FACE_SUMMARY status=incomplete (need >=1 same-person and >=1 different-person pair)")
        return
    same_max, diff_min = max(same), min(diff)
    separable = same_max < DEFAULT_THRESHOLD < diff_min
    threshold = DEFAULT_THRESHOLD if separable else round((same_max + diff_min) / 2, 3)
    print(
        f"FACE_SUMMARY same_max={same_max:.3f} diff_min={diff_min:.3f} "
        f"default_0.6_separates={'yes' if separable else 'no'} "
        f"recommended_threshold={threshold:.3f} "
        f"(score >= {score(threshold):.3f})"
    )


if __name__ == "__main__":
    main()
