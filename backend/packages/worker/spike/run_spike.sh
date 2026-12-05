#!/usr/bin/env bash
# P0-03 spike runner: OCR + face probes inside a spike image (R3, R4).
#   bash run_spike.sh cp-cv-315              # probes only
#   bash run_spike.sh cp-cv-314 --generate   # (re)draw the synthetic cards first, then probe
# Scripts, cards and local faces are bind-mounted read-only (cards read-write only with
# --generate); nothing is copied into an image. Containers run with --network none.
set -euo pipefail

image="${1:?usage: run_spike.sh <image> [--generate]}"
generate="${2:-}"

# Git Bash on Windows: stop MSYS rewriting container paths, give docker Windows host paths.
export MSYS_NO_PATHCONV=1
hostpath() { (cd "$1" && { pwd -W 2>/dev/null || pwd; }); }

here="$(hostpath "$(dirname "$0")")"
repo_cards="$(dirname "$0")/../../../../infra/seed/sample-images"
mkdir -p "$repo_cards"
cards="$(hostpath "$repo_cards")"

run() {
  docker run --rm --network none -e PYTHONPATH=/work/spike -e PYTHONDONTWRITEBYTECODE=1 \
    -v "$here:/work/spike:ro" "$@"
}

if [[ "$generate" == "--generate" ]]; then
  run -v "$cards:/work/cards" "$image" python /work/spike/make_synthetic_id.py --out /work/cards
fi

echo "== $image: OCR probe"
run -v "$cards:/work/cards:ro" "$image" python /work/spike/ocr_probe.py --cards /work/cards

echo "== $image: face probe"
# faces/ sits inside the mounted spike folder; the probe prints roles only, never file names.
run "$image" python /work/spike/face_probe.py --faces /work/spike/faces

echo "== $image: versions"
run "$image" python -c "import sys, cv2, dlib, numpy, pytesseract; print('VERSIONS python', sys.version.split()[0], 'cv2', cv2.__version__, 'dlib', dlib.__version__, 'numpy', numpy.__version__, 'tesseract', pytesseract.get_tesseract_version())"
docker images "$image" --format 'SIZE {{.Repository}}:{{.Tag}} {{.Size}}'
