"""Synthetic demo ID card with a consenting teammate's own photo (P2-02 R11, live demos only).

    python make_demo_card.py --face <photo.jpg> --out <repo>/local/kyc-demo/ [--seed N]

Reuses the P0-03 spike renderer (``spike/make_synthetic_id.py``): invented name, address and a
structurally valid invented National ID number; the card says "SYNTHETIC TEST CARD". The photo
replaces the drawn silhouette in the face box. Writes ``demo_front.png`` and ``demo_back.png``.

Rules (CLAUDE.md §12): the output goes **only** into the gitignored ``local/`` folder (the tool
refuses anything else), is never committed, never used in tests and never shared in chat. The tool
prints file names only, never the number or the name. Real ID cards never enter this workflow.

Runs in the spike image (Noto Arabic fonts + Pillow with raqm + face_recognition), e.g. from the
repo root in Git Bash::

    docker build -t cp-cv-315 -f backend/packages/worker/spike/Dockerfile.py315 \\
      backend/packages/worker/spike
    MSYS_NO_PATHCONV=1 docker run --rm --network none \\
      -v "$(pwd -W)/backend/packages/worker:/work/worker:ro" \\
      -v "$(pwd -W)/local:/work/local" \\
      cp-cv-315 python /work/worker/tools/make_demo_card.py \\
        --face /work/local/kyc-demo/me.jpg --out /work/local/kyc-demo
"""

from __future__ import annotations

import argparse
import importlib.util
import secrets
import sys
from pathlib import Path
from types import ModuleType

import numpy as np
from PIL import Image, ImageOps

SPIKE = Path(__file__).resolve().parents[1] / "spike" / "make_synthetic_id.py"
FACE_BOX = (40, 100, 240, 370)  # the spike card's silhouette area (x0, y0, x1, y1)


def _spike() -> ModuleType:
    spec = importlib.util.spec_from_file_location("make_synthetic_id", SPIKE)
    if spec is None or spec.loader is None:
        raise SystemExit("spike renderer not found")
    module = importlib.util.module_from_spec(spec)
    sys.modules["make_synthetic_id"] = module
    spec.loader.exec_module(module)
    return module


def _face_crop(photo: Image.Image, size: tuple[int, int]) -> Image.Image:
    """Crop around the largest face (face_recognition if available, else the centre) and fit
    it to ``size`` (portrait), like an ID photo."""
    rgb = photo.convert("RGB")
    box = None
    try:
        importlib.import_module("face_recognition_models")  # first: CLAUDE.md §2
        import face_recognition

        found = face_recognition.face_locations(np.asarray(rgb), model="hog")
        if found:
            top, right, bottom, left = max(found, key=lambda b: (b[2] - b[0]) * (b[1] - b[3]))
            h, w = bottom - top, right - left
            box = (
                max(0, left - w // 2),
                max(0, top - int(h * 0.7)),
                min(rgb.width, right + w // 2),
                min(rgb.height, bottom + int(h * 0.9)),
            )
    except ImportError:
        pass
    if box is not None:
        rgb = rgb.crop(box)
    return ImageOps.fit(rgb, size, method=Image.Resampling.LANCZOS)


def _check_out(out: Path) -> Path:
    resolved = out.resolve()
    if "local" not in resolved.parts:
        raise SystemExit("refusing to write outside the gitignored local/ folder")
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--face", type=Path, required=True, help="the teammate's own photo")
    parser.add_argument("--out", type=Path, required=True, help="a folder under local/")
    parser.add_argument("--seed", type=int, default=None, help="default: random")
    args = parser.parse_args(argv)
    out = _check_out(args.out)
    spike = _spike()

    seed = args.seed if args.seed is not None else secrets.randbits(32)
    data = spike.card_data(seed=seed, count=1)[0]
    front = spike.render_front(data)
    x0, y0, x1, y1 = FACE_BOX
    with Image.open(args.face) as photo:
        face = _face_crop(ImageOps.exif_transpose(photo) or photo, (x1 - x0, y1 - y0))
    front.paste(face, (x0, y0))
    back = spike.render_back(data)

    clean = spike.VARIANTS[1]
    rng = np.random.default_rng(seed + 1)
    for side, card in (("front", front), ("back", back)):
        path = out / f"demo_{side}.png"
        spike.photograph(card, clean, rng).save(path, optimize=True)
        print(f"wrote {path.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
