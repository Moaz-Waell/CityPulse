# P0-03 — Completion Report

| Field | Value |
|---|---|
| Task | P0-03 — CV spike (OCR + face match) on Python 3.15 vs 3.14 and the final worker image |
| Member | Youstina Mamdouh (`YoustinaM`) |
| Agent / model | Claude Code — Claude Opus 5.5 (`claude-opus-5-5`) |
| Branch | `feat/P0-03-cv-spike` @ `a1baff4` (code) + this report commit |
| PR | not opened yet (member opens it) |
| Rebased on `origin/dev` at | `f86b7f4` |
| Overall status | ⚠️ Complete with open issues — OCR of the 14-digit number fails on both Pythons (R-07), see §6 |

## 1. Summary
- Built two spike images (`python:3.15-slim` / `python:3.14-slim`, identical except `FROM`) with Tesseract `ara`+`eng`, OpenCV, dlib (compiled, `-j2`), `face_recognition`, Pillow+raqm. **Both build, install and import.**
- **Decision (R6): worker on Python 3.15.** Every OCR and face number is identical on 3.14 and 3.15; R-04 did not happen, no ADR-014 needed.
- Face match works: same-person distance ≤ 0.538 < threshold **0.6** < different-person ≥ 0.762 (score ≥ 0.400).
- OCR: card detection, deskew and digit-glyph split work (6/6), but **Tesseract reads 0/6 National ID numbers** (Arabic-Indic digits) with any public `ara` model — the R-07 risk, with a proposed next step.
- Final `backend/packages/worker/Dockerfile`: multi-stage uv build on 3.15, `cv` extra, Tesseract `ara`/`eng`, non-root, `worker.main` / `worker.healthcheck`; starts and stops cleanly. CV deps are an optional `cv` extra so CI and Windows never compile dlib.

## 2. Files created / edited
| Path | Action | What changed |
|---|---|---|
| `.gitignore` | edited | + `backend/packages/worker/spike/faces/` (committed first, before any photo existed) |
| `backend/packages/worker/spike/Dockerfile.py315`, `Dockerfile.py314` | created | Spike images; differ only in `FROM`; `ARG DEBIAN_MIRROR`, pip timeout/retries, `CMAKE_BUILD_PARALLEL_LEVEL=2`, loud import check |
| `backend/packages/worker/spike/.dockerignore` | created | Excludes everything incl. `faces/` (approved extra) — images copy no data |
| `backend/packages/worker/spike/make_synthetic_id.py` | created | Seeded generator of 3 front + 3 back invented cards (clean / rotated+blur / rotated+noise) |
| `backend/packages/worker/spike/ocr_probe.py` | created | OpenCV pipeline + pytesseract; truth from `card_data()` (same seed) |
| `backend/packages/worker/spike/face_probe.py` | created | Distances + `face_match_score` by role only; no file names / encodings |
| `backend/packages/worker/spike/run_spike.sh` | created | Runs probes with read-only mounts, `--network none`, `--generate` option |
| `backend/packages/worker/spike/RESULTS.md` | created | Results table, decision, OCR/face detail, attempt history, proposed changes |
| `infra/seed/sample-images/synthetic_id_{front,back}_{1..3}.png` | created | Generated synthetic cards (no real people, silhouette instead of a face) |
| `backend/packages/worker/Dockerfile` | created | Final worker image |
| `backend/packages/worker/pyproject.toml` | edited | `[project.optional-dependencies] cv = [...]` only |
| `backend/uv.lock` | edited | Re-locked inside a Linux container (`uv 0.13.12`, `UV_HTTP_TIMEOUT=300`) |
| `docs/m3/reports/P0-03_REPORT.md` | created | This report |

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| `backend/packages/worker/spike/.dockerignore` | Approved by the member ("keep the face photos out of every image") |

`backend/.dockerignore`, `compose*`, `infra/**` (except `sample-images/`), `worker/main.py` were **not** touched.

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 Both spike images attempted, table filled with real numbers | ✅ | `RESULTS.md` table; 3.15: 442 s uncached, dlib 307 s; 3.14: dlib 328 s; both 1.54 GB |
| AC2 OCR rate + mean time on 6 cards; clean variants read, or gap explained | ⚠️ | `number_exact=0/6`, mean 0.12 s (3.15) / 0.15 s (3.14). Clean cards **not** read → gap explained with what was ruled out + next steps (`RESULTS.md` "OCR probe", "Proposed design changes" 4) |
| AC3 same < threshold < different | ✅ | `FACE_SUMMARY same_max=0.538 diff_min=0.762 default_0.6_separates=yes` on both images |
| AC4 Decision stated with R6 rule | ✅ | Python 3.15; strict-R3 gap stated in `RESULTS.md` "Decision" |
| AC5 Final Dockerfile builds; import check prints tesseract version; start/stop clean | ✅ | `5.1.0 5.5.0`; `HEALTH_OK`; `docker stop` → `exit_code=0`, logs `stop signal received` + `worker stopped` |
| AC6 No face photos / encodings / real ID data in git | ✅ | `git ls-files \| grep -i face` → only `spike/face_probe.py`; `NO_FACE_DATA_COMMITTED`; image file search clean on `cp-worker`, `cp-cv-314`, `cp-cv-315` (§4) |
| AC7 All Verification Commands pass; report written | ✅ | §4 |

## 4. Verification commands — real results

### Results table (from `RESULTS.md`)

| Python | Build ok | Build time (uncached) | Image size | OCR number exact | OCR mean time / image | Face distances (same / different) | Notes |
|---|---|---|---|---|---|---|---|
| **3.15.2** | ✅ (compile + install + import) | **442 s** total; dlib step 307.4 s (`-j2`) | 1.54 GB (437 MB content) | **0/6 (0 %)**; glyph split 6/6 | 0.12 s | 0.459, 0.525, 0.538 / 0.762, 0.789, 0.837 | all binary wheels (numpy, OpenCV abi3, Pillow) exist for cp315 |
| **3.14.10** | ✅ (compile + install + import) | ~501 s summed per step (apt 107.2 + dlib 328.4 + wheels 25.2 + face_recognition 38.0 + check 2.7) | 1.54 GB (437 MB content) | **0/6 (0 %)**; glyph split 6/6 | 0.15 s | 0.459, 0.525, 0.538 / 0.762, 0.789, 0.837 | identical results |

```text
$ cd backend/packages/worker/spike
$ docker build -t cp-cv-315 -f Dockerfile.py315 . 2>&1 | tail -20
#15 naming to docker.io/library/cp-cv-315:latest done   ... #15 DONE 0.1s   (rc=0; layers cached from the timed build)
  timed uncached build: EXIT=0 SECONDS=442; import check printed:
  PY 3.15.2 | PKG dlib 20.0.1 | face_recognition 1.3.0 | face_recognition_models 0.3.0 |
  opencv-python-headless 5.1.0.95 | numpy 2.5.5 | pillow 13.0.0 | pytesseract 0.3.13 |
  setuptools 81.0.0 | CV2 5.1.0 | TESSERACT 5.5.0 | TESS_LANGS ['ara','eng','osd'] | PIL_RAQM True
  DLIB: Invoking CMake build: 'cmake --build . --config Release -- -j2'
$ docker build -t cp-cv-314 -f Dockerfile.py314 . 2>&1 | tail -20
#13 naming to docker.io/library/cp-cv-314:latest done   ... #13 DONE 0.1s   (rc=0)
  same versions with PY 3.14.10; DLIB: ... -- -j2
$ docker images | grep cp-cv
cp-cv-314:latest   05df04a3e6a5   1.54GB   437MB
cp-cv-315:latest   87293273a476   1.54GB   438MB

$ bash run_spike.sh cp-cv-315
OCR python=3.15.2 tesseract=5.5.0
OCR card=front_1 number_exact=no digits_read=3/14 glyphs_found=14/14 name_char_acc=0.273 time_s=0.16
OCR card=back_1  number_exact=no digits_read=3/14 glyphs_found=14/14 name_char_acc=n/a   time_s=0.05
OCR card=front_2 number_exact=no digits_read=1/14 glyphs_found=14/14 name_char_acc=0.100 time_s=0.16
OCR card=back_2  number_exact=no digits_read=0/14 glyphs_found=14/14 name_char_acc=n/a   time_s=0.05
OCR card=front_3 number_exact=no digits_read=1/14 glyphs_found=14/14 name_char_acc=0.905 time_s=0.19
OCR card=back_3  number_exact=no digits_read=1/14 glyphs_found=14/14 name_char_acc=n/a   time_s=0.10
OCR_SUMMARY number_exact=0/6 (0%) glyph_split_ok=6/6 mean_time_s=0.12 mean_name_char_acc=0.426
FACE pair=same_1~same_2  person=same      distance=0.459 face_match_score=0.541
FACE pair=same_1~id_crop person=same      distance=0.525 face_match_score=0.475
FACE pair=same_1~other_1 person=different distance=0.762 face_match_score=0.238
FACE pair=same_2~id_crop person=same      distance=0.538 face_match_score=0.462
FACE pair=same_2~other_1 person=different distance=0.837 face_match_score=0.163
FACE pair=id_crop~other_1 person=different distance=0.789 face_match_score=0.211
FACE_SUMMARY same_max=0.538 diff_min=0.762 default_0.6_separates=yes recommended_threshold=0.600 (score >= 0.400)
VERSIONS python 3.15.2 cv2 5.1.0 dlib 20.0.1 numpy 2.5.5 tesseract 5.5.0
$ bash run_spike.sh cp-cv-314
  identical OCR rows and summary (times: mean 0.15 s); identical face rows and FACE_SUMMARY;
  VERSIONS python 3.14.10 cv2 5.1.0 dlib 20.0.1 numpy 2.5.5 tesseract 5.5.0

$ cd ../../../.. && git fetch origin && git rebase origin/dev
  origin/dev = f86b7f4 = merge-base (P0-01 and P0-02 already merged): nothing to rebase
$ docker build -t cp-worker -f backend/packages/worker/Dockerfile backend
EXIT=0 SECONDS=452   ("Built dlib==20.0.1" at 330.8 s; "Installed 102 packages"); image 1.3GB
$ docker run --rm cp-worker python -c "import cv2, face_recognition, pytesseract; print(cv2.__version__, pytesseract.get_tesseract_version())"
5.1.0 5.5.0          (+ setuptools' pkg_resources DeprecationWarning on stderr)
$ docker run --rm cp-worker python -m worker.healthcheck && echo HEALTH_OK
HEALTH_OK
$ cd backend && uv run lint-imports && uv run pytest packages/worker -q
Contracts: 9 kept, 0 broken.
2 passed in 1.61s
$ git ls-files | grep -iE "faces|\.npy|encod" || echo "NO_FACE_DATA_COMMITTED"
NO_FACE_DATA_COMMITTED
```

Extra checks:
```text
# AC5 start/stop (docker run -d → docker stop -t 10)
exit_code=0 oom=false, stop took <1 s
{"msg": "worker started", "modules": ["civic","identity","emergency"], "version": "0.1.0", ...}
{"msg": "stop signal received", "signal": "SIGTERM", ...}
{"msg": "worker stopped", ...}

# Member-requested image search — exact command, image default user (app, uid 10001):
$ docker run --rm cp-worker sh -c 'find / \( -path /proc -o -path /sys \) -prune -o \( -iname "*.jpg" -o -iname "*.jpeg" -o -iname "*.png" -o -path "*spike*" \) -print'
find: '/root': Permission denied
find: '/etc/ssl/private': Permission denied
/usr/local/lib/python3.15/profiling/sampling/_assets/python-logo-only.png
/usr/local/lib/python3.15/profiling/sampling/_assets/tachyon-logo.png
/usr/local/lib/python3.15/idlelib/Icons/idle_{16,32,48,256}.png
/usr/share/pixmaps/debian-logo.png
find: '/var/cache/apt/archives/partial': Permission denied
find: '/var/cache/ldconfig': Permission denied
(rc=1 only because of the Permission-denied directories)
# Same command with --user 0 (searches /root etc. too): the same 7 files, rc=0.
→ only CPython / Debian assets; nothing from our repo (no cards, no faces, no spike/).
  (A wider search for *.npy found only numpy's own tests/data files.)

# Same exact command on the spike images (runs as root there):
cp-cv-314: CPython idle icons, debian-logo.png, /usr/share/cmake-3.31/Templates/Windows/*.png; rc=0; /work entries: 0
cp-cv-315: same + CPython profiling assets;                                                   rc=0; /work entries: 0
→ spike images contain no repo data: cards and faces are only bind-mounted at run time.
  (An extra -ipath "*face*" search matched only "interface"/"surface"/"facets" headers and the
  installed face_recognition / face_recognition_models packages.)

# AC6 literal command
$ git ls-files | grep -i face
backend/packages/worker/spike/face_probe.py          (code only)

# Image user / OCR languages
uid=10001(app) gid=10001(app);  tesseract --list-langs → ara, eng, osd

# Every backend.yml step except the service-image build loop (identity/civic/emergency, unchanged):
# uv sync --all-packages --frozen → cv extra NOT installed ("dlib installed on host: False | cv2: False")
ruff check . → All checks passed!   ruff format --check . → 56 files already formatted
mypy packages scripts → Success: no issues found in 49 source files
mypy --strict -p citypulse_common -p identity.domain -p civic.domain -p emergency.domain → Success: no issues found in 13 source files
lint-imports → Contracts: 9 kept, 0 broken
pytest -q → 92 passed
python scripts/export_openapi.py --check → OpenAPI files up to date: identity, civic, emergency
# repo.yml only checks AGENTS.md == CLAUDE.md (neither touched).

# dlib -j cap (member item 4): dlib 20.0.1 setup.py num_available_cpu_cores(2), run alone in python:3.15-slim
CMAKE_BUILD_PARALLEL_LEVEL = None -> make -j2   (RAM rule on this 3.69 GiB VM also gives 2)
CMAKE_BUILD_PARALLEL_LEVEL = 1    -> make -j1
CMAKE_BUILD_PARALLEL_LEVEL = 2    -> make -j2
CMAKE_BUILD_PARALLEL_LEVEL = 8    -> make -j8
→ the variable takes priority; spike builds printed 'cmake --build . --config Release -- -j2'.
  In the final image uv hides build output, so -j2 there is inferred (same variable + setup.py).
```

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | Builds failed at the apt step (DNS failures, `403 Forbidden`, BuildKit `DeadlineExceeded`) | Member's mobile data ran out | Member switched network; added apt retries, `PIP_DEFAULT_TIMEOUT=120`, `PIP_RETRIES=5`, `ARG DEBIAN_MIRROR` (fallback never needed). Not counted as R-04 evidence |
| 2 | Docker Desktop crashed mid-build (`rpc error ... EOF`) | Host disk C: had 0 bytes free | Member freed space (7.9 GB); builds run one at a time with a low-disk watchdog |
| 3 | Import check "passed" but printed *Please install `face_recognition_models`* | setuptools 84.2.1 has no `pkg_resources` (removed in 82.0.0); `face_recognition` catches the error and calls `quit()` → exit 0 | Pinned `setuptools==81.0.0` (spike) / `>=81.0.0,<82` (`cv` extra); import `face_recognition_models` first so a broken install fails loudly |
| 4 | OCR read 0/6 numbers | Tesseract `ara` models cannot read Arabic-Indic digits (ruled out preprocessing, model choice, scale, binarisation, per-glyph mode) | Not fixable inside R3's scope → reported as R-07 gap with a next step |
| 5 | Back-card number crop found only 5–8 glyphs | Generator bug: number overlapped the header | Moved the back number and `BACK_NUMBER_BOX` below the header → 14/14 |
| 6 | Address hyphen and date slash rendered as empty boxes | Noto Naskh Arabic has no `-` or `/` glyph | Arabic comma U+060C and Arabic date separator U+060D |
| 7 | Windows `uv lock` could not run (network + dlib is source-only) | — | Locked inside a Linux container (member's instruction) |
| 8 | `Dockerfile.py31x` would be checked out as CRLF (not covered by `.gitattributes`' `Dockerfile eol=lf`); a heredoc breaks under CRLF | — | Replaced the heredoc with a single `python -c` line (no `.gitattributes` edit) |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | Tesseract reads **0/6** National ID numbers (Arabic-Indic digits); clean cards included. Strictly, R6's "pass R3" fails on **both** Pythons, so R6 does not cover this case; the 3.15 decision rests on "compile + install + import + identical probe results" | FR-02 cannot extract the ID number with `pytesseract` alone; QA 5.4 first-try rate at risk (R-07) | Architect decision on the digit recognizer (§9). P2-02 must not rely on Tesseract for the number |
| 2 | Name OCR is uneven: 0.905 / 0.273 / 0.100 (mean 0.426). The 22 px glyph-height setting was tuned on these same 3 cards | Name fields may need manual review | Measure on more (consented) cards in P2-02; keep manual-review fallback |
| 3 | Face margin selfie↔ID is thin: 0.525 / 0.538 vs threshold 0.6, **one person** measured | False rejects possible | Log distances (not images) on test sign-ups in P2-02 and re-tune |
| 4 | Spike `Dockerfile.py31x` files are not covered by the `Dockerfile eol=lf` rule in `.gitattributes` (CRLF on Windows checkouts) | Low (no heredoc any more) | Optional: architect adds `Dockerfile.* text eol=lf` to `.gitattributes` |
| 5 | 3.14 total build time is a per-step sum from two runs (a disk-full crash interrupted the first) | Table precision only | none (dlib compile time is the comparable figure) |

## 7. Manual human steps needed
- [ ] Keep the 4 face photos only in `backend/packages/worker/spike/faces/` (gitignored); delete them when the spike is no longer needed.
- [ ] When building the worker image on a low-RAM machine, keep `CMAKE_BUILD_PARALLEL_LEVEL=2` (already in the Dockerfile); the first build compiles dlib (~5–6 min).
- [ ] Optional cleanup: `docker rmi cp-cv-314 cp-cv-315` (1.54 GB each) after review.

## 8. Contract & architecture checks
- [x] Endpoints / fields / error codes match SAD Section 4 exactly — no API changes; `face_match_score` mapped to NUMERIC(4,3) (`max(0, 1 - distance)`, 3 decimals)
- [x] `uv run lint-imports` passes (9 kept, 0 broken)
- [x] No secrets or PII in code, logs, fixtures, or commits — synthetic cards only; probes print flags/distances, never OCR text, file names or encodings; `infra/secrets/`, `.env`, `google-services.json`, service-account files not read
- [x] OpenAPI export — not affected (no routes changed)
- [x] Design System tokens — not applicable (no UI)

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| National ID number OCR: keep OpenCV deskew + glyph segmentation (works 6/6) and classify the 14 glyphs with a small 10-class Arabic-Indic digit recognizer (OpenCV kNN/SVM or tiny model) trained on fonts other than the test font / consented samples, validated against the ID structure; keep manual review | Tesseract `ara` (fast / standard / best) reads 0/6 numbers | SAD §3.4.3, R-07, architecture.md §2.2 row 4 / §3.D (CV stack names only `pytesseract`) |
| CV packages live in the optional extra `citypulse-worker[cv]`; CI does not install it → **in P2-02 any worker test/module that imports `cv2`, `face_recognition`, `pytesseract` or `dlib` must import lazily or skip when missing** | dlib is source-only (5–6 min compile, needs a toolchain) | P2-02 task prompt, CI notes |
| `setuptools>=81.0.0,<82` in the `cv` extra (upper bound beyond "≥ tested") | `face_recognition_models 0.3.0` needs `pkg_resources`, removed in setuptools 82.0.0 | P2-02 notes |
| `kyc.verify` consumer must `import face_recognition_models` before `face_recognition` | `face_recognition` exits 0 via `quit()` if models fail → silent restart loop under `restart: unless-stopped` | P2-02 notes |
| Face threshold: distance 0.6 (score ≥ 0.400) for M3 | Separates all measured pairs; margin thin for selfie↔ID | P2-02 config |
| No ADR-014 | Python 3.15 works for the worker (R-04 did not occur); identity image stays 3.15 too | architecture.md §2.1 fallback note can be closed (D-M3-8 → 3.15) |

## 10. Notes for the next task / reviewer
- Reproduce: see `backend/packages/worker/spike/RESULTS.md` → "Reproduce". `bash run_spike.sh <image> --generate` redraws the cards from the fixed seed.
- The worker Dockerfile copies only `packages/*/src` + pyprojects (never `spike/` or `tests/`); `backend/.dockerignore` (P0-02) also excludes `packages/worker/spike`.
- `face_recognition_models` prints a `pkg_resources` deprecation `UserWarning` on import (stderr); harmless with setuptools 81.
- dlib's `setup.py` maps `CMAKE_BUILD_PARALLEL_LEVEL` → `make -jN` (lines 219–225 of dlib 20.0.1); the spike logs show `-- -j2` for both Pythons, and the function test in §4 proves the variable overrides dlib's RAM-based default (which would also be 2 on this VM).
- Synthetic National ID numbers: digit 14 is an **unofficial placeholder** check digit (weighted sum mod 11); the real algorithm is not public. Do not reuse it for validation.
- The noisy variant-3 cards are ~1.5 MB each (noise does not compress); the other four are 27–113 KB. No repo size check applies (`repo.yml` only compares `AGENTS.md` with `CLAUDE.md`).
