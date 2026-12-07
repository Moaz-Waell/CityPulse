# P2-02 — Completion Report

| Field | Value |
|---|---|
| Task | P2-02 — Presigned URLs + e-KYC API + `kyc.verify` worker (ADR-014 digit classifier, face match, vault) |
| Member | Moaz Wael |
| Agent / model | Claude Code — Opus 5.5 |
| Branch | `feat/P2-02-kyc-verify` @ see `git log -1` (after the architect-review changes) |
| PR | [#27](https://github.com/Moaz-Waell/CityPulse/pull/27) |
| Rebased on `origin/dev` at | `8f87a42` (P2-01 and P2-03 merged) |
| Overall status | ✅ Complete (live e-KYC verified; PR CI green, §4) |

## 1. Summary
- `citypulse_common.presign`: local SigV4 `presign_put` / `presign_get` (path-style, `us-east-1`, public endpoint, ≤ 15 min), `key_belongs_to`, and `storage_client()` on the internal `STORAGE_ENDPOINT`. Verified live: MinIO accepts the signed PUTs.
- Identity e-KYC API (tag **Onboarding**): `POST /kyc/upload-urls` (no row), `POST /kyc` (conditional `UPDATE users` → insert PENDING record → audit → `Jobs.submit_kyc` → **commit**; publish failure = rollback + `503 SERVICE_UNAVAILABLE retryable`), `GET /kyc/status`. The job goes out through P2-01's `RedisJobPublisher` (`IdentityServices.jobs`), shared with the OTP flow; `KycService` depends only on the one-method `KycJobs` port.
- Worker `kyc.verify` consumer (`concurrency=1`, `batch=1`): checks in the §15 order, with a selfie-copy guard in the liveness step (face distance to the ID photo < `KYC_SELFIE_COPY_DISTANCE`, default 0.2 → `LIVENESS_FAILED`), AES-256-GCM vault + HMAC, duplicate detection by HMAC pre-check **and** by the partial unique index, verdict in one transaction, `notify.push` after commit, dead-letter hook.
- ADR-014 digit reader: OpenCV-core card/glyph pipeline + **pixels + HOG + size features → PCA → k-NN in numpy**, trained at image build from 18 non-test fonts. **6/6 synthetic sides exact** (confidence 1.00 on every side); 0 wrong numbers accepted on a held-out font.
- Demo card tool (`worker/tools/make_demo_card.py`) for live demos, writing only into `local/`.

## 2. Files created / edited
| Path | Action | What changed |
|---|---|---|
| `backend/packages/common/src/citypulse_common/presign.py` | edited (was a stub) | R1 signer, key check, internal client |
| `backend/packages/common/src/citypulse_common/settings.py` | edited | `storage_endpoint`, storage secret names, `kyc_bucket`, `media_bucket` |
| `backend/packages/common/pyproject.toml` | edited | `boto3` dependency |
| `backend/packages/common/tests/test_presign.py` | created | host, path-style, expiry, signature, no network, key rules, log masking |
| `backend/packages/identity/src/identity/domain/kyc.py` | created | record statuses, rejection codes, key layout, liveness window, `KycService`, `KycVerdict` |
| `backend/packages/identity/src/identity/domain/kyc_ports.py` | created | `KycRepository`, `UploadSigner`, `KycJobs` (the `submit_kyc` of P2-01's `Jobs`, with its `KycKeys`/`Liveness` types) |
| `backend/packages/identity/src/identity/adapters/kyc_repository.py` | created | submit transaction, status, owner lookup |
| `backend/packages/identity/src/identity/adapters/kyc_verdicts.py` | created | worker-side verdict writes (identity_db) |
| `backend/packages/identity/src/identity/adapters/kyc_signer.py` | created | `UploadSigner` on `presign` |
| `backend/packages/identity/src/identity/adapters/kyc_jobs.py` | created, then **deleted** after the rebase | was an interim publisher; P2-01's `RedisJobPublisher` replaces it (it had no tests of its own) |
| `backend/packages/identity/src/identity/api/kyc.py`, `api/schemas/kyc.py` | created | the three routes + DTOs |
| `backend/packages/identity/src/identity/main.py` | edited (own lines; merge with P2-01 kept both) | `KycService(repository, PresignUploadSigner, jobs=<P2-01 RedisJobPublisher>, clock)`; `IdentityServices.kyc` defaults to `None`; `kyc` router |
| `backend/packages/identity/tests/test_kyc_api.py`, `test_kyc_repository_pg.py`, `test_kyc_verdicts_pg.py` | created | R12 + R10 |
| `backend/packages/worker/src/worker/identity/__init__.py` | edited | registers `kyc.verify` |
| `backend/packages/worker/src/worker/identity/kyc/{__init__,handler,pipeline,card,digits,train_digits,text_fields,face,liveness,vault,storage,national_id}.py` | created | R5–R9 |
| `backend/packages/worker/tools/make_demo_card.py` | created | R11 |
| `backend/packages/worker/Dockerfile` | edited | fonts + training in the builder stage, model copied to runtime, `cv-test` stage |
| `backend/packages/worker/tests/test_kyc_{handler,vault,national_id,storage,cv_regression}.py` | created | R12 |
| `compose.yaml` | edited | `STORAGE_ENDPOINT` in `x-service-env`; worker `build.target: runtime` |
| `docs/api/openapi-identity.json` | regenerated after the rebase (dev's version taken, then `make openapi`) | three `/kyc` routes |
| `frontend/web/src/shared/api/generated/openapi-identity.ts` | regenerated (`npm ci && npm run gen:api`) | web types for the `/kyc` routes |

`config.py` needed no change (all settings live in `BaseServiceSettings`). `backend/packages/worker/pyproject.toml` needed no change (`boto3`, `cryptography` were already base deps; numpy/Pillow already in `cv`).

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| `backend/pyproject.toml` | `cv` pytest marker; mypy `ignore_missing_imports` for `cv2`, `numpy`, `face_recognition`, `pytesseract` (approved) **plus `PIL`** (Pillow: `cv` extra only, imported lazily in `face.py`/`card.py`/`train_digits.py`; **approved in the architect review**). `face_recognition_models` needs no entry (loaded with `importlib.import_module`). Dev dependency `types-boto3[s3]` (boto3 stays type-checked: the stubs work on 3.15, so no fallback ignore was needed) |
| `backend/uv.lock` | `boto3` in common, `types-boto3[s3]` |
| `backend/packages/common/pyproject.toml` | `boto3` for `presign` |
| `backend/packages/worker/tests/test_registry.py`, `test_worker_lifecycle.py` | asserted "no consumers" (P1-04 §10 said they change with the first consumer); now assert the KYC consumer and give the test the secret files it needs |
| `frontend/web/src/shared/api/generated/openapi-identity.ts` | approved in the architect review: web CI fails on stale generated types |
| `backend/packages/worker/Dockerfile` (`cv-test` stage `CMD`) | approved: after the P2-03 rebase the stage runs only `tests/test_kyc_cv_regression.py`, because P2-03's `test_notify_sms.py` imports `respx` (dev-only, not in the image) and broke collection |
| `backend/packages/identity/src/identity/adapters/kyc_signer.py`, `kyc_verdicts.py` | inside the owned `adapters/kyc_*.py` pattern but not in the §3.1 table: the domain must not import `presign` (boto3, contract 4); worker SQL belongs in an identity adapter (§4.1) |

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ | after the rebase on `8f87a42`: ruff/format/mypy clean, `lint-imports` **9 kept**, common + identity + worker **644 passed + 1 skipped** (the cv regression), integration **21** pass without the `cv` extra (§4a) |
| AC2 | ✅ | `cv-test` image: **6/6 exact**, per-side confidence min **1.00** / max **1.00** (§4) |
| AC3 | ✅ | Live (`citypulse-p202`, member's photos `me.jpeg`/`selfie.jpeg` in gitignored `local/kyc-demo/`): **1.** Ali, silhouette card + selfie → `REJECTED/FACE_MISMATCH`, `liveness_passed=true`, number read (ciphertext 42 B, digit confidence 1.00), `face_distance` null (no face on the silhouette) — `539b5565`. **2.** Ali, demo card + selfie → `VERIFIED`, `face_distance` **0.474** (score 0.526) — `05747e18`. **3.** Sara (reset to `UNVERIFIED`), same demo card + selfie → `REJECTED/DUPLICATE_IDENTITY` — `37eedfe5`. **Extra (selfie-copy guard):** fresh citizen from OTP sign-up (201 `UNVERIFIED`), demo card + `me.jpeg` as the selfie → `REJECTED/LIVENESS_FAILED`, `liveness_passed=false`, `face_distance` **0.046**, stopped before the number (no ciphertext) — `de71a614`. Earlier: `UPLOAD_MISSING` (`e084dadf`, `0017d1ed`), `LIVENESS_FAILED` no-face selfie (`35525faa`). `GET /kyc/status` matched every verdict |
| AC4 | ✅ | `UPLOAD_MISSING` live (above). Worker SIGKILLed right after submit, restarted: record `b31b2606-…` finished once after 67 s (XAUTOCLAIM after `min_idle`), exactly **1** `notify.outbound` entry with `kyc:<id>:REJECTED`, audit `KYC_SUBMITTED 1 · KYC_REJECTED 1` |
| AC5 | ✅ | `psql` (§7 step 4): `05747e18` VERIFIED → `enc_len` 42, `ocr_len` 102, `hmac_len` **32**; `37eedfe5` DUPLICATE_IDENTITY → 42 / 102 / no HMAC; `539b5565` FACE_MISMATCH → 42 / 122 / no HMAC. 42 B = 12 nonce + 14 + 16 tag (ciphertext only). `audit_log` has `KYC_SUBMITTED` + one `KYC_VERIFIED`/`KYC_REJECTED` per record. Logs (`worker` + `identity`) after all runs: 0 × `X-Amz`, `kyc-private`, `.jpg`, `.jpeg`, `eyJ`, citizen name; 0 × 14-digit runs outside `trace_id`s |
| AC6 | ✅ | Live: after `05747e18` became `VERIFIED`, `POST /auth/refresh` returned an access token whose claims are `aud, exp, iat, iss, jti, kyc_status, phone, role, sub` with **`kyc_status = VERIFIED`** (claim names only). Unit test `test_refresh_after_verified_carries_the_new_claim` ✅ |
| AC7 | ✅ | Worker runtime image **1.31 GB** (spike image 1.54 GB); `cv-test` 1.38 GB. Build 136 s with the dependency/dlib layers cached; digit training **15.5 s** in the build. Cold build not re-measured (P0-03: 442 s). PR #27 CI (head `71810c7`): `backend` ✅ (2m36s) · `web` ✅ (41s) · `agent-docs` ✅ · `protected-docs` ✅ · `no-ai-attribution` ✅; report written |

## 4. Verification commands — real results
### 4a. Rerun after the rebase on `8f87a42` (P2-03) and the §6 #9 fix
```text
$ cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy packages && uv run lint-imports
All checks passed!
197 files already formatted
Success: no issues found in 184 source files
Contracts: 9 kept, 0 broken.
$ uv run pytest packages/common/tests packages/identity/tests packages/worker/tests -q
644 passed, 1 skipped                 # incl. P2-03's notify tests; skip = cv regression
$ uv run pytest tests/integration -q
21 passed
$ uv run python scripts/export_openapi.py --check
OpenAPI files up to date: identity, civic, emergency
$ docker build --target cv-test … && docker run … citypulse-worker-cv-test
card 1 front: exact=True conf min=1.00 max=1.00   (… all 6 sides exact, min/max 1.00)
12 passed                             # cv-test now runs only test_kyc_cv_regression.py (P2-03's
                                      # tests import respx, a dev-only package)
$ docker compose -p citypulse-p202 up -d --build && SMOKE_STRICT=1 make smoke
all services healthy; worker "worker started" … "consumers": 2, "timers": ["dlq-trim"]; smoke: done
$ fresh OTP sign-up (code read from the console SMS log line, never printed) + demo card + selfie
signup 201 UNVERIFIED → upload-urls 200 → POST /kyc 202 → GET /kyc/status after 7 s: REJECTED DUPLICATE_IDENTITY (ad713464)
$ XINFO GROUPS kyc.verify / notify.outbound
kyc-workers · notify-workers
$ worker log: "kyc verdict" ad713464 … "duration_ms": 6789  →  "push sent (log)" template KYC_REJECTED
$ logs grep (worker + identity): X-Amz 0 · kyc-private 0 · .jpeg 0 · eyJ 0 · citizen name 0 · 14-digit runs outside trace_ids 0
```

### 4a'. Rerun after the rebase on `27c98e8` (P2-01) and the architect-review changes
```text
$ cd backend && uv sync --all-packages --frozen
$ uv run ruff check . && uv run ruff format --check . && uv run mypy packages && uv run lint-imports
All checks passed!
178 files already formatted
Success: no issues found in 166 source files
Contracts: 9 kept, 0 broken.

$ uv run pytest packages/common/tests packages/identity/tests -q
450 passed
$ uv run pytest packages/worker/tests -q
98 passed, 1 skipped            # skip = cv regression outside the image
$ uv run pytest tests/integration -q
19 passed
$ uv run python scripts/export_openapi.py --check
OpenAPI files up to date: identity, civic, emergency

$ make openapi            # after taking dev's openapi-identity.json on the rebase conflict
docs/api/openapi-identity.json | 408 +++  (committed)
$ cd frontend/web && npm ci && npm run gen:api && npm run typecheck && npm run lint
gen:api: wrote src/shared/api/generated/openapi-identity.ts (+350, committed); tsc and eslint clean

$ docker build --target cv-test … && docker run … citypulse-worker-cv-test     # 98 s, layers cached
card 1 front: exact=True conf min=1.00 max=1.00
card 2 front: exact=True conf min=1.00 max=1.00
card 3 front: exact=True conf min=1.00 max=1.00
card 1 back:  exact=True conf min=1.00 max=1.00
card 2 back:  exact=True conf min=1.00 max=1.00
card 3 back:  exact=True conf min=1.00 max=1.00
12 passed, 98 deselected

$ COMPOSE_PROJECT_NAME=citypulse-p202 docker compose up -d --build && SMOKE_STRICT=1 make smoke
all 8 services healthy; worker "consumers": 1; all 200/404 as expected; smoke: done
$ live submit through P2-01's RedisJobPublisher (kyc_live.py, Ali)
upload-urls 200 → POST /kyc 202 PENDING → GET /kyc/status REJECTED UPLOAD_MISSING (0017d1ed-…)
$ XINFO GROUPS kyc.verify → kyc-workers ; notify.outbound → no group (P2-03 not merged)
$ logs grep (worker + identity): X-Amz 0 · kyc-private 0 · id_front.jpg 0 · selfie.jpg 0 · eyJ 0 · 14-digit runs only inside trace_ids
```

### Earlier run (before the rebase, base `7a5f512`)
```text
$ cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy packages && uv run lint-imports
All checks passed!
154 files already formatted
Success: no issues found in 142 source files
Contracts: 9 kept, 0 broken.

$ uv run pytest packages/common/tests packages/identity/tests packages/worker/tests -q
414 passed, 1 skipped            # the skip = cv regression (no cv2 outside the image)

$ uv run pytest tests/integration -q
19 passed

$ make openapi && git diff --stat docs/api
wrote docs/api/openapi-identity.json …  docs/api/openapi-identity.json | 408 ++++  (committed)

$ docker compose build worker && docker compose up -d        # project citypulse-p202, see §5 #6
all services healthy; worker: "consumers": 1, "timers": ["dlq-trim"]

$ docker build --target cv-test -t citypulse-worker-cv-test -f backend/packages/worker/Dockerfile backend
$ docker run --rm --network none -v "$PWD/backend/packages/worker:/src/worker:ro" \
    -v "$PWD/infra/seed/sample-images:/samples:ro" citypulse-worker-cv-test
card 1 front: exact=True conf min=1.00 max=1.00
card 2 front: exact=True conf min=1.00 max=1.00
card 3 front: exact=True conf min=1.00 max=1.00
card 1 back:  exact=True conf min=1.00 max=1.00
card 2 back:  exact=True conf min=1.00 max=1.00
card 3 back:  exact=True conf min=1.00 max=1.00
12 passed, 94 deselected     # + structure check ×3, silhouette has no face, Tesseract never raises, bomb guard

$ SMOKE_STRICT=1 make smoke
… all 200/404 as expected … smoke: done

$ for s in kyc.verify notify.outbound; do … XINFO GROUPS $s | head -4; done
== kyc.verify      name kyc-workers consumers 2   (2 = the killed + the restarted worker name)
== notify.outbound (no group: its consumer is P2-03, not merged)
```
The task's `docker compose run --rm --no-deps worker python -m pytest -m cv …` cannot work as written: the runtime image has no pytest (by design). The `cv-test` Dockerfile stage replaces it (commands above).

**PR CI** ([#27](https://github.com/Moaz-Waell/CityPulse/pull/27), head `71810c7` after the rebase on `8f87a42`): `backend` ✅ (2m36s) · `web` ✅ (41s) · `agent-docs` ✅ · `protected-docs` ✅ · `no-ai-attribution` ✅. `mobile` and `tokens` did not run (no files of theirs changed).

### 4b. Live verification by proxy
Not needed (Moaz runs the stack on his own laptop). Open live rows are in §3 (AC3/AC5/AC6 face steps) and §7.

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | `cv2.ml` and `cv2.HOGDescriptor` missing | OpenCV 5 moved both to contrib; the pinned `opencv-python-headless==5.1.0.95` lacks them (checked) | Option A (member's choice): HOG from `Sobel` + `cartToPolar` + numpy, PCA + k-NN in numpy |
| 2 | HOG-only classifier misread ٣ as ٢ on a held-out font (2–4 % glyph error, many wrong numbers above the confidence gate) | HOG cells blur the small "teeth" of ٢/٣; PCA/LDA variants did not help (measured) | Ablation: normalised **pixels** + HOG (weight 0.5) + size ratios → glyph error 0.00 % on clean and ≤ 0.06 % on augmented held-out Noto Naskh; threshold 0.85 (6/7 neighbours) → 0 wrong numbers accepted of 249 |
| 3 | First model 33 MB | 56 fonts incl. decorative `ae_*` faces | Curated 18 text fonts, 60 numbers/font → 3.6 MB, 15 s |
| 4 | Ruff isort reordered `face_recognition_models` after `face_recognition` | `# isort: split` is ignored inside functions | `importlib.import_module("face_recognition_models")` before `import face_recognition` |
| 5 | Multi-stage Dockerfile: compose would build the last (`cv-test`) stage | Docker builds the final stage by default | `build.target: runtime` for the worker in `compose.yaml` (CI builds no worker image) |
| 6 | `docker compose up` failed on this laptop | old `citypulse` project: `minio`/`gateway` created from a deleted checkout (`CityPulse-g2`), and its `pgdata` volume was initialised with older passwords than `infra/secrets` | recreated only the two orphaned containers; **stopped** (not removed) the old project; ran all live checks in a fresh project `COMPOSE_PROJECT_NAME=citypulse-p202`. No volume deleted (§7) |
| 7 | Security review: decompression bomb (small PNG → huge bitmap) | size cap was on compressed bytes only | header-only size check (≤ 4096×4096) before any decode, faces downscaled to ≤ 1920 px; `cv` test with a 5000×5000 PNG |
| 8 | PK clash not detected | constraint is `pk_kyc_records` (naming convention), not `kyc_records_pkey` | fixed name; PG test covers it |
| 9 | Rebase on P2-01: conflict in `identity/main.py` and `docs/api/openapi-identity.json` | both tasks wire into the composition root | kept both wirings (P2-01 services + `kyc`), took dev's OpenAPI and regenerated; `KycJobs` retyped with P2-01's `KycKeys`/`Liveness` TypedDicts so `RedisJobPublisher` satisfies it under mypy |
| 10 | Local `uv sync` removed the workspace packages | the root project is virtual | `uv sync --all-packages --frozen` (as CI does) |
| 11 | `cv-test` run failed after the P2-03 rebase (`ModuleNotFoundError: respx` while collecting `test_notify_sms.py`) | the stage collected every worker test; P2-03's tests need dev-only packages | approved out-of-scope edit: the stage's `CMD` runs only `test_kyc_cv_regression.py` → 12 passed, 6/6 exact |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | ✅ resolved: P2-01's `Jobs` is wired | `KycService` gets `IdentityServices.jobs` (`RedisJobPublisher`); `adapters/kyc_jobs.py` deleted; `KycJobs` port kept (now typed with P2-01's `KycKeys`/`Liveness`); live submit verified | none |
| 2 | Presigned PUT has no size limit | a user can upload up to MinIO's limit into their own prefix; the worker refuses > 10 MB with a HEAD before downloading | presigned POST with `content-length-range` would need a new client contract (ADR) |
| 3 | The owner can overwrite their own objects for the rest of the 15 min after `POST /kyc` | the worker reads all three objects together in one job, so it judges one consistent set, but stored evidence could differ from what was judged | pin ETags (needs a column) or copy-on-submit — architect decision |
| 4 | Worker crash between the verdict commit and the push publish | no push for that attempt (redelivery sees a final record and does not publish again, by AC4's "one push") | the app also polls `GET /kyc/status`; acceptable for M3 |
| 5 | ✅ approved: `SERVICE_UNAVAILABLE` (503, retryable) on `POST /kyc` publish failure | approved in the architect review; the architect adds it to the shared codes | none here |
| 6 | Digit accuracy on real, worn cards is unknown | as ADR-014 says; synthetic layout boxes are the spike's | P7-03 first-try measurement; card layout boxes need real-card tuning |
| 7 | ✅ resolved: P2-03 merged | `notify-workers` group exists; the KYC push is logged by the notify consumer (`push sent (log)`, template `KYC_REJECTED`/`KYC_VERIFIED`) | none |
| 8 | **Partly mitigated.** Liveness trusts the app: `BLINK` + timestamp + one face in one still selfie (SAD Table 4.3 / architecture §15), so a printed photo can still pass | a printed photo of the person can still pass; a selfie that is a copy of the ID photo is now caught | done: face distance ID photo ↔ selfie < `KYC_SELFIE_COPY_DISTANCE` (default 0.2) → `LIVENESS_FAILED`, checked in the liveness step before the number (tests: distance 0.1 → `LIVENESS_FAILED`, 0.45 → continues). A server-issued multi-frame challenge / anti-spoofing check is **out of M3 scope** |
| 9 | ✅ **fixed.** Publish-before-commit race seen live: in 2 of 4 submits the worker read the job before the API's commit → `RecordNotReadyError` → redelivery after `min_idle` 60 s (86 s / 76 s to a verdict) | — | The handler now re-reads a missing record up to `KYC_RECORD_WAIT_ATTEMPTS` (5) times, `KYC_RECORD_WAIT_INTERVAL_S` (0.5 s) apart, before raising `RecordNotReadyError`. Tests: found on the 2nd re-read → normal verdict, no raise; never found → raises after 1 + 5 reads, spaced 0.5 s. Live after the fix (fresh OTP sign-up + demo card, `ad713464`): **verdict in 7 s** (`duration_ms` 6789; `DUPLICATE_IDENTITY`, correct because Ali already verified with this card) |

## 7. Manual human steps needed
- [x] **AC3/AC5/AC6 live — done** (results in §3; re-run the same way if needed): put two photos of yourself in the gitignored `local/kyc-demo/`: `me.jpeg` for the card and `selfie.jpeg`, a different shot with exactly one face. Make the demo card (§10). The live script `local/kyc-demo/kyc_live.py` (gitignored) prints ids, statuses and codes only. From the repo root in Git Bash:
  ```bash
  export COMPOSE_PROJECT_NAME=citypulse-p202
  S=infra/seed/sample-images; D=local/kyc-demo; L="uv run --no-project python $D/kyc_live.py"
  # 1. silhouette card + real selfie → REJECTED FACE_MISMATCH (liveness ok, number read)
  $L 01000000010 $S/synthetic_id_front_1.png $S/synthetic_id_back_1.png $D/selfie.jpeg
  # 2. demo card + selfie, same citizen (Ali) → VERIFIED; the script's refresh shows kyc_status VERIFIED
  $L 01000000010 $D/demo_front.png $D/demo_back.png $D/selfie.jpeg
  # 3. second account: seed user Sara (+201000000009) is VERIFIED without a KYC record; make her
  #    UNVERIFIED (the next `up` re-seeds her), then submit the SAME demo card → DUPLICATE_IDENTITY
  docker compose exec -T postgres psql -U postgres -d identity_db -c \
    "UPDATE users SET kyc_status='UNVERIFIED' WHERE phone_number='+201000000009'"
  $L 01000000009 $D/demo_front.png $D/demo_back.png $D/selfie.jpeg
  # 4. AC5: ciphertext only, 32-byte HMAC on the VERIFIED row, no plaintext
  docker compose exec -T postgres psql -U postgres -d identity_db -c \
    "SELECT id, status, rejection_reason, liveness_passed, face_match_score,
            length(national_id_encrypted) enc_len, length(national_id_hmac) hmac_len,
            length(ocr_fields_encrypted) ocr_len FROM kyc_records ORDER BY submitted_at DESC LIMIT 3"
  docker compose logs worker | grep '"kyc verdict"'   # face_distance per record → §10
  ```
  Paste the ids, statuses and distances (never numbers or names) into §3 and §10. Extra check: `local/kyc-demo/signup_citizen.py` creates a fresh UNVERIFIED citizen through OTP sign-up (the code comes from the worker's console SMS log line `OTP for +20…NN`, since P2-03 deletes OTP entries after sending; it is never printed) and prints the phone for `kyc_live.py`.
- [x] Old citypulse project removed; live checks ran in citypulse-p202 (`docker compose -p citypulse-p202 down -v` when done).

## 8. Contract & architecture checks
- [x] Endpoints / fields / codes match SAD Table 4.3/4.11 + architecture §15. Routes: `POST /kyc/upload-urls` → 200 · 401 `AUTH_REQUIRED`/`TOKEN_*` · 403 `AUTH_ROLE_FORBIDDEN` · 409 `KYC_ALREADY_VERIFIED`, `KYC_IN_PROGRESS`. `POST /kyc` → 202 · 403 `KYC_KEY_NOT_OWNED` · 409 `KYC_IN_PROGRESS`, `KYC_ALREADY_VERIFIED` · 422 `VALIDATION_FAILED` (bad challenge/timestamp, extra fields such as client keys, or `errors:[{field:"kyc_record_id", code:"ALREADY_USED"}]` for the caller's own used id) · 503 `SERVICE_UNAVAILABLE` (retryable). `GET /kyc/status` → 200 · 401/403. Differences: the 503 (§6 #5) and the `ALREADY_USED` field code, both decided by the member.
- [x] `lint-imports` 9 kept (the domain never imports `presign`/boto3; the worker uses only `identity.domain`/`identity.adapters`).
- [x] No secrets/PII in code, logs, fixtures or commits; test numbers are invented; no model file, real ID image or `local/` content committed.
- [x] OpenAPI export updated.
- [x] n/a (no UI).
- [x] No AI attribution in any commit.
- [x] Commits authored by Moaz Wael.

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| ADR-014 amendment: classifier = HOG + k-NN on OpenCV core + numpy, because cv2.ml/HOGDescriptor are not in the OpenCV 5 main wheel. | Measured: the pinned 5.1 wheel has neither. Implementation note: the feature vector also contains the normalised glyph pixels and three size ratios, projected with PCA, because HOG alone misread ٣/٢ on a held-out font (§5 #2). | ADR-014 §1/§7, architecture §3.D, CLAUDE.md §2 CV row |
| Add `SERVICE_UNAVAILABLE` (503, retryable) to the shared problem codes (**approved; the architect adds it**) | used twice in identity now | SAD Table 4.10, CLAUDE.md §5 |

## 10. Notes for the next task / reviewer
**`citypulse_common.presign` (for P3-01, P4-01)**
```python
presign_put(bucket, key, *, content_type="image/jpeg", expires_s=900, settings=None) -> PresignedUpload
#   PresignedUpload(url, key, method="PUT", headers={"Content-Type": ...}, expires_at)
presign_get(bucket, key, *, expires_s=900, settings=None) -> str
key_belongs_to(key, owner_id, *, prefix="") -> bool   # first segment after `prefix` == owner_id
storage_client(settings=None) -> S3Client           # internal STORAGE_ENDPOINT, server-side reads

upload = presign_put(settings.media_bucket, f"civic-media/uploads/{sub}/{uuid4()}.jpg", settings=settings)
assert key_belongs_to(upload.key, sub, prefix="civic-media/uploads/")
```
Signing is local (no network), path-style, region `us-east-1`, host = `STORAGE_PUBLIC_ENDPOINT`, `expires_s` 1–900. Credentials come from the `minio_root_user` / `minio_root_password` secret files. Never log `url`; it is hidden from `repr`.

**`/kyc/*` JSON for P2-05**
```jsonc
// POST /api/identity/kyc/upload-urls   body {}
{ "kyc_record_id": "uuid",
  "uploads": { "id_front": { "url": "…", "key": "{sub}/{id}/id_front.jpg", "method": "PUT",
                             "headers": { "Content-Type": "image/jpeg" }, "expires_at": "…Z" },
               "id_back": { … }, "selfie": { … } } }
// PUT each file to `url` with exactly `headers` and NO Authorization header (CLAUDE.md §12).
// POST /api/identity/kyc   → 202
{ "kyc_record_id": "uuid", "liveness": { "challenge": "BLINK", "completed_at": "2026-12-06T11:59:55Z" } }
{ "kyc_record_id": "uuid", "status": "PENDING" }
// GET /api/identity/kyc/status → 200   (rejection_code only when REJECTED)
{ "status": "UNVERIFIED|PENDING|VERIFIED|REJECTED", "rejection_code": "FACE_MISMATCH", "updated_at": "…Z" }
```
`completed_at` must be within 10 min before and 30 s after the submit. On 503 from `POST /kyc`, retry with the same id. On 422 `VALIDATION_FAILED` with `errors[0] = {field: "kyc_record_id", code: "ALREADY_USED"}` (bare field path, as `citypulse_common.problems.field_path` since P2-01), call upload-urls again. After `VERIFIED`, refresh the tokens (D7-2). The push deep link is `citypulse://onboarding/kyc`.

**Measured face distances (live, `face_recognition` HOG, threshold 0.6):** member's live selfie ↔ demo-card photo **0.474** (score 0.526; P0-03 same-person range 0.459–0.538). The same photo used as card photo and selfie: **0.046** (caught by the selfie-copy guard, < 0.2). Silhouette card: no face → `null` → `FACE_MISMATCH`. P0-03 different-person ≥ 0.762. Distances are logged per verdict (`kyc verdict` lines, `face_distance`).

**Digit classifier numbers (training in the image build):** 18 fonts (Amiri, Lateef, Scheherazade, DejaVu Sans, FreeSerif, Noto Sans/Kufi Arabic in regular + bold, `ae_AlArabiya`, `ae_Arab`, `ae_Furat`, `ae_Salem`); Noto Naskh is excluded. 822 numbers / 11,508 glyphs, seed `20261206`, 15.5 s, model 3.6 MB at `/opt/citypulse/models/digits.yml`. Held-out Noto Naskh (regular + bold, augmented): glyph error 0.0000 at threshold 0.85 (99.5 % of glyphs kept). Override with `KYC_DIGIT_MODEL` / `KYC_DIGIT_THRESHOLD`.

**Demo card (R11):** live demos only. The output stays in `local/` (the tool refuses any other path) and is never committed, used in tests or shared.
```bash
docker build -t cp-cv-315 -f backend/packages/worker/spike/Dockerfile.py315 backend/packages/worker/spike
MSYS_NO_PATHCONV=1 docker run --rm --network none \
  -v "$(pwd -W)/backend/packages/worker:/work/worker:ro" -v "$(pwd -W)/local:/work/local" \
  cp-cv-315 python /work/worker/tools/make_demo_card.py --face /work/local/kyc-demo/me.jpeg --out /work/local/kyc-demo
# → local/kyc-demo/demo_front.png, demo_back.png; upload them as id_front / id_back, plus a selfie.
```
Checked on this laptop: the spike image built (654 s), the tool wrote both sides from a no-face placeholder photo (centre-crop path), and it refuses `--out` outside `local/`. The worker's `CvVision` read both sides at confidence 1.00 and `national_id.accept` passed. The throwaway output was deleted.

**Worker settings:** `aes_key` and `hmac_key` (base64 of 32 bytes, from `make keys`) and the storage secrets are read at start; a missing one stops the worker with a message that names the file. The digit model and the CV packages load on the first job. `KYC_SELFIE_COPY_DISTANCE` (default 0.2, must be in [0, 0.6)) sets the selfie-copy guard.
