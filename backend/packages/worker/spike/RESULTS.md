# P0-03 CV spike — results and decision

Date: 2026-12-03 · Host: Windows 11, Docker Desktop 29.10.1 (WSL2 VM: 12 CPU, ~3.9 GB RAM) ·
Images: `cp-cv-315` (`python:3.15-slim`), `cp-cv-314` (`python:3.14-slim`), Debian trixie base.

## Decision (R6)

**Worker image on Python 3.15** (`python:3.15-slim`). The whole CV stack (Tesseract 5.5.0 +
`ara`/`eng`, OpenCV 5.1.0, dlib 20.0.1 compiled from source, `face_recognition` 1.3.0, Pillow
with raqm) **builds, installs and imports on 3.15**. Every probe number is identical on 3.14
and 3.15, so no result depends on the Python version. R-04 did not occur: no ADR-014 needed.
The package keeps `requires-python >=3.14` (R7), so switching back is a one-line
`PYTHON_IMAGE` change in `backend/packages/worker/Dockerfile`.

One gap, stated openly: R6 says "build **and pass R3/R4** on 3.15". R4 (face) passes. R3 (OCR)
does not read the 14-digit number on **either** Python (0/6). The OCR gap is a Tesseract
model limitation for Arabic-Indic digits (risk R-07), not a Python-version issue, so it cannot
tip the 3.15/3.14 choice. It is listed under "Unresolved" and in the report.

## Results table

| Python | Build ok | Build time (uncached) | Image size | OCR number exact | OCR mean time / image | Face distances (same / different) | Notes |
|---|---|---|---|---|---|---|---|
| **3.15.2** | ✅ (compile + install + import) | **442 s** total; dlib step 307.4 s (`-j2`) | 1.54 GB (437 MB content) | **0/6 (0 %)**; glyph split 6/6 | 0.12 s | 0.459, 0.525, 0.538 / 0.762, 0.789, 0.837 | all binary wheels (numpy, OpenCV abi3, Pillow) exist for cp315 |
| **3.14.10** | ✅ (compile + install + import) | ~501 s summed per step (apt 107.2 + dlib 328.4 + wheels 25.2 + face_recognition 38.0 + check 2.7) | 1.54 GB (437 MB content) | **0/6 (0 %)**; glyph split 6/6 | 0.15 s | 0.459, 0.525, 0.538 / 0.762, 0.789, 0.837 | identical results |

Build times are network-bound (the apt step took 107 s on 3.14 vs 43 s on 3.15 for the same
packages); the comparable CPU figure is the dlib compile: **307 s (3.15) vs 328 s (3.14)**.
The 3.14 total is a sum of per-step times from two runs (the run that compiled dlib was cut
off by a full disk, the next one reused its cached layers), so it is marked "summed".

Face match score (`kyc_records.face_match_score`, NUMERIC(4,3)) = `max(0, 1 - distance)`:
same person 0.541 / 0.475 / 0.462, different person 0.238 / 0.211 / 0.163.
**Recommended threshold: distance 0.6 (score ≥ 0.400)** — separates every pair:
`same_max 0.538 < 0.6 < diff_min 0.762`.

## Installed versions (both images, from the build's import check)

`dlib 20.0.1` · `face_recognition 1.3.0` · `face_recognition_models 0.3.0` ·
`opencv-python-headless 5.1.0.95` (cv2 5.1.0) · `numpy 2.5.5` · `pillow 13.0.0`
(`features.check('raqm') == True`) · `pytesseract 0.3.13` · `setuptools 81.0.0` ·
Tesseract `5.5.0`, languages `['ara', 'eng', 'osd']` (Debian `tesseract-ocr-ara/eng 4.1.0`).

## dlib build parallelism (memory safety)

dlib 20.0.1's `setup.py` (`num_available_cpu_cores`) honours `CMAKE_BUILD_PARALLEL_LEVEL` and
turns it into `make -jN`. Both spike Dockerfiles set `CMAKE_BUILD_PARALLEL_LEVEL=2` and grep
dlib's own log line; the builds printed:

```
DLIB: Building extension for Python 3.15.2 (main, Nov 24 2026, 04:57:38) [GCC 14.2.0]
DLIB: Invoking CMake build: 'cmake --build . --config Release -- -j2'
DLIB: Building extension for Python 3.14.10 (main, Nov 24 2026, 04:58:47) [GCC 14.2.0]
DLIB: Invoking CMake build: 'cmake --build . --config Release -- -j2'
```

On this VM (12 CPU, 3.69 GiB) dlib's own memory rule, `min(cpu_count, floor(RAM_GiB / 2 + 0.5))`,
would *also* give 2, so the log line alone does not prove the variable is in control. Proof
that it takes priority: running only dlib 20.0.1's `num_available_cpu_cores(2)` (extracted from
its `setup.py`) in a `python:3.15-slim` container gives
`unset → -j2 · CMAKE_BUILD_PARALLEL_LEVEL=1 → -j1 · =2 → -j2 · =8 → -j8`.
The final worker Dockerfile sets the same variable in its builder stage. uv hides the build
backend's output there, so `-j2` in that image is inferred (same variable, same `setup.py`,
dlib built in ~331 s like the spike's 307–328 s), not printed.

## Synthetic card data

All names, addresses, jobs and dates are drawn at random from generic word lists (seed
`20261203`); the face area is a drawn silhouette. The 14-digit number follows the National ID
layout (century digit 2/3, YYMMDD birth date, governorate code, 4-digit sequence with odd =
male, check digit), but **digit 14 is an unofficial placeholder** (a weighted sum mod 11): the
real algorithm is not public. Do not reuse it to validate real ID numbers. The noisy variant-3
cards are ~1.5 MB each (noise does not compress).

## OCR probe (R3) — per card, identical on 3.15 and 3.14

Pipeline: grayscale → find the card (Otsu + largest contour) → perspective deskew to 856×540 →
crop region → scale so the median glyph is 22 px tall → Gaussian blur + **adaptive threshold**
→ Tesseract `ara` with an Arabic-Indic + ASCII digit whitelist (`--psm 7`) for the number,
`ara+eng --psm 6` for the name. Ground truth comes from `make_synthetic_id.card_data()` (same
seed); nothing but flags, counts and timings is printed.

| Card | Variant | Number exact | Digits read | Glyphs found | Name char accuracy | Time (3.15) |
|---|---|---|---|---|---|---|
| front_1 | clean | no | 3/14 | 14/14 | 0.273 | 0.16 s |
| back_1 | clean | no | 3/14 | 14/14 | n/a | 0.05 s |
| front_2 | +3°, blur 1.2 | no | 1/14 | 14/14 | 0.100 | 0.16 s |
| back_2 | +3°, blur 1.2 | no | 0/14 | 14/14 | n/a | 0.05 s |
| front_3 | −4°, noise σ10, blur 0.6 | no | 1/14 | 14/14 | 0.905 | 0.19 s |
| back_3 | −4°, noise σ10, blur 0.6 | no | 1/14 | 14/14 | n/a | 0.10 s |
| **total** | | **0/6** | | **6/6** | **mean 0.426** | **mean 0.12 s** |

What was ruled out (debug runs on the same cards, not committed):
- **Preprocessing is not the cause.** The deskewed card and number crop are clean and sharp,
  and connected components split every number into exactly 14 glyphs (6/6).
- **Model:** Debian `ara` (fast), upstream `tessdata` `ara` and `tessdata_best` `ara` (12.6 MB)
  all fail; best single result was 13/14 digits read on front_1 with `tessdata_best`, still wrong.
- **Scale / binarisation:** sweep 0.4×–2× × {gray, Otsu, adaptive}: no setting reads a number.
- **Per-glyph** (`--psm 10` on each of the 14 segmented glyphs, both models): most digits
  misclassified.
- The 22 px glyph-height normalisation was chosen from that sweep **on these same 3 cards**
  (tuned on the test set, n = 3). It raised mean name accuracy from 0.337 to 0.426.

Conclusion for R-07 / QA 5.4: Tesseract (any public `ara` model) does **not** reliably read
Arabic-Indic digits, which is how Egyptian National IDs print the number. Arabic **names** are
read well on some cards (0.905) and poorly on others. See next steps below.

## Face probe (R4)

Local, gitignored photos of two consenting teammates in `spike/faces/` (mounted read-only at
run time, never copied into an image, never printed by name): 2 photos of teammate A, 1
ID-style photo of A, 1 photo of B. HOG detector, 1 face found in each photo, encode time
0.4–0.7 s per photo.

| Pair | Person | Distance | face_match_score |
|---|---|---|---|
| same_1 ~ same_2 | same | 0.459 | 0.541 |
| same_1 ~ id_crop | same | 0.525 | 0.475 |
| same_2 ~ id_crop | same | 0.538 | 0.462 |
| same_1 ~ other_1 | different | 0.762 | 0.238 |
| id_crop ~ other_1 | different | 0.789 | 0.211 |
| same_2 ~ other_1 | different | 0.837 | 0.163 |

The production pair is **selfie vs ID photo** (0.525 / 0.538): only 0.06–0.075 below the 0.6
threshold, measured on one person. It separates here, but the margin is thin; P2-02 should log
distances (not images) on test sign-ups before tightening or loosening it.

## Attempt history (not R-04 evidence)

| Attempt | Outcome | Cause |
|---|---|---|
| 1 (both images in parallel) | apt step failed after ~11 min | DNS / connection timeouts to `deb.debian.org` (mobile data ran out) |
| 2 (sequential, apt retries) | 3.14: `403 Forbidden` from the mirror; 3.15: BuildKit `DeadlineExceeded` | same network problem |
| 3 (new network) | 3.14 dlib compiled, then Docker Desktop crashed | host disk C: reached 0 bytes free |
| 4 | both images built; but the import check exited 0 with "Please install `face_recognition_models`" | `setuptools 84.2.1` has no `pkg_resources` (removed in 82.0.0); `face_recognition` hides the error and calls `quit()` (exit 0) |
| 5 (setuptools 81.0.0, import `face_recognition_models` first) | ✅ both build, import and probe | — |

The `ftp.de.debian.org` mirror fallback (`--build-arg DEBIAN_MIRROR=…`) was never needed after
the network was fixed.

## Proposed design changes / notes for later tasks

1. **CI does not install the `cv` extra.** CV packages are in `citypulse-worker[cv]`
   (dlib is source-only; compiling it on every CI run or on Windows is not viable). CI runs
   `uv sync --all-packages --frozen` without extras. **In P2-02, any worker test or module that
   imports `cv2`, `face_recognition`, `pytesseract` or `dlib` must import lazily or skip when
   they are missing** (e.g. `pytest.importorskip("face_recognition")`).
2. **`setuptools>=81.0.0,<82` in the `cv` extra** — an upper bound, not just ">= tested":
   `face_recognition_models 0.3.0` loads its model files via `pkg_resources`, which setuptools
   removed in 82.0.0. Revisit if `face_recognition_models` is ever updated.
3. **`face_recognition` exits 0 when its models fail to load** (`print(...); quit()` on import).
   Under `restart: unless-stopped` that is a silent exit-0 restart loop. The `kyc.verify`
   consumer (P2-02) should `import face_recognition_models` explicitly before
   `face_recognition` so a broken install raises a real error.
4. **OCR of the National ID number (R-07):** Tesseract is not enough. Proposed next step:
   keep the OpenCV pipeline (deskew + glyph split already works 6/6) and classify the 14
   segmented glyphs with a small 10-class Arabic-Indic digit recognizer (e.g. OpenCV kNN/SVM
   or a tiny model), trained on digit images from fonts **other than** the test font or from
   consented real-card samples, and validated against the National ID structure (century
   digit, valid date, governorate code — not the check digit, whose algorithm is unknown). Keep the manual-review fallback for rejected
   attempts (R-07 mitigation). This is a design change (SAD names only `pytesseract` for
   OCR) → architect decision.
5. **Face threshold:** keep distance 0.6 (score ≥ 0.400) for M3; re-measure on more people.

## Reproduce

```bash
cd backend/packages/worker/spike
docker build -t cp-cv-315 -f Dockerfile.py315 .     # mirror fallback: --build-arg DEBIAN_MIRROR=ftp.de.debian.org
docker build -t cp-cv-314 -f Dockerfile.py314 .
bash run_spike.sh cp-cv-315 --generate              # redraws the 6 cards (same seed), then probes
bash run_spike.sh cp-cv-314
```
