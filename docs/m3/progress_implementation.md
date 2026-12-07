# CityPulse — Milestone 3 Implementation Tracker

> **Repo path:** `docs/m3/progress_implementation.md` · Separate from `docs/project/progress.md` (which tracks M1/M2/M4 documents).
> **Updated only by the orchestrator** (Moaz, after the architect verifies a report) on `dev` — never by coding agents, never on feature branches (prevents merge conflicts).
> **Deadline:** M3 + M4 due **Wed 9 Dec 2026**. Target: code freeze **Tue 8 Dec 18:00**.
> Last update: 2026-12-07 (05:00) — **Gate G3 passed.** All Phase 2 tasks merged to `dev` (P2-01 #26, P2-03 #28, P2-02 #27, P2-04 #29, P2-05 #30); release PR `dev` → `main` + tag `m3-phase-2` being finished (see blocker #16: the tag must point at the release merge commit). Phase 2 as-built recorded (architecture §16, D-M3-26; ADR-014 amendment 1). **Phase 3 prompts P3-01..P3-05 issued** with the kickoff PR (`docs/P3-kickoff`); civic contract in architecture §17 (D-M3-27). Merge order P3-01 A → (P3-01 B ∥ P3-02) → P3-04 → P3-03 → P3-05. Live check of David's P3-03 by Shahd or Moaz (D-M3-22).
> Previous: 2026-12-06 (09:30) — Gate G2 passed; Phase 2 prompts issued.

## Status legend
`⬜ Not started` · `🟦 Prompt issued` · `🟨 In progress` · `🟪 Report submitted / awaiting re-check` · `🟥 Changes requested` · `✅ Verified & merged to dev` · `⛔ Blocked`

## Team, reviewers & M3 contribution model (D-M3-1, confirmed 2026-11-29)
- **PR review & merge:** **Moaz and Shahd** review and merge every PR into `dev` and `main` (CODEOWNERS = `@Moaz-Waell @shahd-soud` for `*`), after the architect has verified the task's `<TASK_ID>_REPORT.md`. A PR authored by Moaz is approved by Shahd and vice versa.
- **M3 Contribution Table is independent of M1/M2.** Every member works across backend, frontend and tests; Moaz and Shahd also carry the heavier infrastructure. The M3 PDF contribution table is generated from this tracker.

| Member | Role in M3 | GitHub user | Git email verified? | Hardware |
|---|---|---|---|---|
| Moaz Wael | Full-stack + infra lead (compose, gateway, CI, demo laptop, accounts) · PR reviewer/merger | `Moaz-Waell` | ✅ `moazwael.dev@gmail.com` | Windows 11, 32 GB, Docker 8 GB/4 CPU, WHPX ✓ · **demo laptop** · optional iOS check on brother's Mac |
| Shahd Osama | Full-stack + infra (common, migrations, worker runtime, archive/call) · PR reviewer/merger | `shahd-soud` | ✅ `shahdosama197@gmail.com` | Windows 11, 32 GB, Docker 8 GB/4 CPU, WHPX ✓, `citypulse_pixel` emulator · **backup demo laptop** |
| Youstina Mamdouh | Full-stack (backend, worker, mobile, web, tests) | `YoustinaM` | ✅ (confirmed by Moaz) | 16 GB+ |
| Zeyad Mohamed | Full-stack (backend, web, mobile, tests) | `zeyadx911` | ✅ (confirmed by Moaz) | 16 GB+ |
| David Atif | Full-stack (mobile, web, backend, tests) | `david-atef26` (replaces `davidatif10-creator`) | ✅ (confirmed by Moaz) | **8 GB RAM** — cannot run the Docker stack and the Android Emulator at the same time (machine freezes). His agents verify with unit/widget tests + fakes, `flutter analyze`, `dart format`, `check_layers.sh`; **Shahd runs the live stack + emulator check** on his mobile PRs (D-M3-22, Blocker #3) |

## Phase gates
| Gate | Condition to pass | Status |
|---|---|---|
| **G0** | Team confirms kickoff plan + open decisions D-M3-1..8 | ✅ 2026-11-29 |
| **GH** | Human setup H-01..H-05 done and check outputs verified by architect; zero-cost ADR PR merged | ✅ 2026-12-02 |
| **G1** | Phase 0 merged; on a **clean clone of `dev`**: `make keys && docker compose up -d --build` → all containers healthy, `make smoke` green (3 services 200 via gateway); web `/_kit` + mobile `/dev/kit` run; confirmed on ≥ 2 laptops (Moaz + one other) | ✅ 2026-12-05 — clean clone on Moaz + Shahd laptops: 8 containers healthy, strict smoke 3×200, worker CV libs + Tesseract ara/eng, web build, mobile 123 tests + `/dev/kit` on API 37 emulator; backend CI fixed (#13, first real run: 92 tests, 9 contracts) |
| **G2** | Phase 1 merged; login works mobile + web against local stack; worker consumes a test stream | ✅ 2026-12-06 — clean clone of `dev` on Moaz + Shahd laptops (`docs/m3/G2_CHECKLIST.md`): stack healthy, web console login + role routing, mobile login on the emulator (all 4 seeded roles), session restore/logout, worker runtime up |
| **G3** | Phase 2 merged; on a clean clone of `dev`, on 2 laptops: sign-up with OTP (console provider) → address pin (fake + Nominatim) → ID front/back + blink selfie → `VERIFIED` on the demo card and `REJECTED`/`ID_UNREADABLE` on a blank card → token refresh shows the VERIFIED home; `kyc.verify` 6/6 synthetic numbers in the worker image; one live OTP SMS through the gateway phone and one FCM push (FR-01, FR-02) | ✅ 2026-12-07 — team-confirmed G3 run; all five Phase 2 PRs (#26–#30) on `dev`; release `dev` → `main` + tag `m3-phase-2` (blocker #16) |
| **G4** | Phase 3 merged; on a clean clone of `dev`, on 2 laptops: Sara reports with 2 photos from the app → receipt `ACCEPTED` → ticket in My reports **and** on the web civic map with photos (no CSP error); second report 10 m away → nearby sheet → upvote → `MERGED`; report 31 m away → new ticket; `make load-qa52 ARGS="--rate 300 --duration 2m"` with worker kill + DB pause → `PASS`, `lost=0`, `dup_tickets=0`; edge suite (29 m/31 m, parallel, cell border) green (FR-03, FR-04, FR-05, QA 5.2) | ⬜ |
| **G5** | Phase 4 merged; SOS + live tracking + dispatcher console + in-app call (FR-06..08, FR-13) | ⬜ |
| **G6** | Phase 5 merged; repair → proof → confirm/dispute loop (FR-09..12) | ⬜ |
| **G7** | Phase 6 merged; analytics + admin config (FR-14, QA 5.5 ready); contract & security tests green | ⬜ |
| **G8** | Phase 7: QA evidence for ≥ 2 scenarios (target 5), README, conformance table, ADRs, tag `m3-submission` | ⬜ |

---

## Human setup tasks (no AI agent)
| ID | Task | Owner | Due | Status | Evidence / what is still missing |
|---|---|---|---|---|---|
| H-01 | GitHub: public repo `Moaz-Waell/CityPulse`, `main` + `dev`, rulesets `protect-dev` + `protect-main` (active), CODEOWNERS (Moaz + Shahd), PR template, merge settings, collaborators | Moaz | 29 Nov | ✅ | ✅ heads, 2 active rulesets, merge settings, push to `dev` rejected (GH013), **5 collaborators** incl. `zeyadx911`, `david-atef26` |
| H-02 | **Zero-cost accounts (ADR-011/012/013):** Firebase project + Android app + service account (done); place files at agreed paths after P0-05/P0-01; SMS Gateway for Android on one team phone + 1 test SMS; team secrets `.txt` shared offline. *No Twilio, Mapbox, Bitwarden or VM.* | Moaz | 2 Dec | ✅ | ✅ Firebase files; SMS gateway test delivered (`state: Pending` → received); `git check-ignore` covers both Firebase paths + `citypulse-secrets.txt`. ⚠ SMS gateway password and the FCM service-account private key were exposed in chat → **regenerate both** (blocker #10) |
| H-03 | Docs into repo via PR (`e354428`, squash by Shahd) | Shahd | 29 Nov | ✅ | ✅ docs merged (`e354428`); `docs/adr/` added by PR #3 |
| H-04 | Each member: `check_env` + emulator smoke screenshot + "email verified" | All | 1 Dec | ✅ | ✅ Moaz + Shahd outputs reviewed (PostGIS 18.6, Redis 8.10.3, WHPX); Youstina, Zeyad, David confirmed by Moaz |
| H-05 | Project-scope skills + MCP config committed (`.agents/skills`, `.claude/skills`, `.mcp.json`, `.cursor/mcp.json`, `.claude/settings.json`, `skills-lock.json`) | Zeyad (+ all verify) | 30 Nov | ✅ | ✅ merged `860d014` (PR #2); project MCP `context7`, `dart`, `playwright` connected |
| H-06 | **Docs PR `docs/H-02-zero-cost-stack`:** updated `CLAUDE.md` + `AGENTS.md`, this tracker, ADR-010 (superseded), ADR-011..013, Kickoff Plan + Setup Guide patches, `architecture.md` + `progress.md` patches, `.gitignore` additions | Shahd (Moaz approves) | 2 Dec | ✅ | ✅ PR #3 squash-merged `3396359` (Shahd), `AGENTS.md` = `CLAUDE.md` |

---

## Phase 0 — Foundations & Environment (2–4 Dec) · Gate G1 · **All 5 tasks ✅ merged 2026-12-04** · merge order P0-02 → P0-01 → P0-03 → P0-04 → P0-05
| ID | Task | Member | Layer | Branch | Depends on | Status | Report |
|---|---|---|---|---|---|---|---|
| P0-01 | Compose stack + infra init (Postgres roles/DBs/extensions/schemas, Redis conf, MinIO init, Nginx skeleton + problem+json errors + WS upgrade), `compose.demo.yaml` + optional `tunnel` profile (cloudflared), secrets mount for `fcm_service_account`, Makefile (`keys`, `demo`, `tunnel`, `db-dump`, `db-restore`, `android-ports`), key scripts, `.env.example`, dev override | Moaz | infra | `feat/P0-01-compose-infra` | GH ✅ | ✅ | [`P0-01_REPORT.md`](reports/P0-01_REPORT.md) · PR #6 `f86b7f4` · worker image arrived with P0-03; `.env.example` + `infra/secrets/README.md` in place |
| P0-02 | uv workspace, `citypulse_common`, 4 service skeletons (layers, `/healthz`, OpenAPI path, problem handlers), Dockerfiles, `.importlinter`, ruff/mypy/pytest, backend CI | Shahd | backend | `feat/P0-02-backend-skeleton` | GH ✅ | ✅ | [`P0-02_REPORT.md`](reports/P0-02_REPORT.md) · PR #5 `9a1aef0` · 9 import-linter contracts = 6 rules; `VALIDATION_FAILED` |
| P0-03 | Python 3.15 CV spike (tesseract eng+ara, OpenCV, dlib/face_recognition) → decision 3.15 vs 3.14; final worker Dockerfile; OCR + face-match proof script | Youstina | worker | `feat/P0-03-cv-spike` | GH ✅ | ✅ | [`P0-03_REPORT.md`](reports/P0-03_REPORT.md) · PR #7 `e9b5b6e` · Python **3.15** confirmed; Tesseract read 0/6 ID numbers → ADR-014 |
| P0-04 | React app scaffold (structure, Tailwind v4 + tokens.css, fonts, base `Cp*` components, theme switch, ESLint boundaries, Vitest, web CI) + `MapContainer` on MapLibre/OpenFreeMap | Zeyad | web | `feat/P0-04-web-scaffold` | GH ✅ | ✅ | [`P0-04_REPORT.md`](reports/P0-04_REPORT.md) · PR #8 `225c92e` · receipt dark tokens + doc conflicts → wrap-up PR |
| P0-05 | Flutter app scaffold (structure, flavors/env incl. `MAP_STYLE_URL`, theme from `tokens.g.dart`, base `Cp*` widgets, go_router shell, l10n, layer check, mobile CI); MapLibre package choice; Firebase wiring that builds **with or without** `google-services.json` | David | mobile | `feat/P0-05-mobile-scaffold` | GH ✅ | ✅ | [`P0-05_REPORT.md`](reports/P0-05_REPORT.md) · PR #9 `2beef6a` · `phosphoricons_flutter`, `maplibre_gl` 0.28.1, `material_ui` |

## Phase 1 — Platform Core (5 Dec) · Gate G2 ✅ · **All 6 tasks ✅ merged 2026-12-06** · merge order P1-01 → P1-02 → P1-04 → P1-03 → P1-05 → P1-06
| ID | Task | Member | Layer | Branch | Depends on | Status | Report |
|---|---|---|---|---|---|---|---|
| P1-01 | Alembic + full migrations: `identity_db` (SAD Table 3.15, architecture.md §4.1) and `emergency` schema (Table 3.17, §4.3); `migrate-identity`/`migrate-emergency` jobs in the default profile; `make migrate`; CI "Alembic single head" | Shahd | db | `feat/P1-01-migrations-identity-emergency` | G1 ✅ | ✅ | [`P1-01_REPORT.md`](reports/P1-01_REPORT.md) · PR #15 `e657bf9` · ERD refresh + `audit_log` REVOKE → follow-ups (P7-05, P6-04) |
| P1-02 | Alembic + full migrations: `civic` schema (Table 3.16, §4.2: GiST, partial uniques, 2 MVs owned by `civic_svc`); deterministic seed manifest (departments, 5 categories, 4 Cairo zones, crews, user ids) + `civic.seed`; `migrate-civic` + `seed` jobs | Youstina | db | `feat/P1-02-migrations-civic-seed` | G1 ✅ | ✅ | [`P1-02_REPORT.md`](reports/P1-02_REPORT.md) · PR #17 `6cf9f59` + #18 · seed insert-missing-only (D-M3-21); `severity DEFAULT 'MEDIUM'`; heatmap filter rule (D-M3-24) |
| P1-03 | Identity **Session** (login, refresh rotation, logout, JWKS, RS256) + `GET /me`; `citypulse_common.auth` (JWKS cache, `require_roles`, D-M3-18 codes); `identity.cli seed-users/create-staff` + `seed-identity` job; web login + session refresh + `RequireRole` + console shell | Zeyad | backend + web | `feat/P1-03-session-auth` | P1-01, P1-02 (start with fakes) | ✅ | [`P1-03_REPORT.md`](reports/P1-03_REPORT.md) · PR #20 `5417a3c` · web refresh token in `sessionStorage` (architecture §13); `JWT_PUBLIC_PREVIOUS_SECRET` |
| P1-04 | Worker runtime (consumer groups, XACK after commit, `XAUTOCLAIM`, DLQ after 5, timers, per-module pools, graceful stop) + `citypulse_common.streams` envelope + testcontainers integration harness + gateway finish (SPA fallback, security headers, no Twilio path) + console built into the gateway image + `make smoke/test-integration/openapi` | Moaz | worker + gateway + tests | `feat/P1-04-gateway-worker-runtime` | P1-01, P1-02 (harness) | ✅ | [`P1-04_REPORT.md`](reports/P1-04_REPORT.md) · PR #16 `8ab6c8e` + #19 · group start id `0`, worker `stop_grace_period: 30s` (D-M3-24) |
| P1-05 | Mobile core: Dio client + single-flight refresh, problem+json mapping, secure session store + restore, real login screen, real role guard, location service (mock detection), WS client base (first-frame auth, back-off) | David | mobile | `feat/P1-05-mobile-core` | P1-03 (live test) | ✅ | [`P1-05_REPORT.md`](reports/P1-05_REPORT.md) · PR #21 `8c42d70` · live check run by Shahd (David's laptop 8 GB → D-M3-22) |
| P1-06 | Phase 1 wrap-up hardening from the P1-03/P1-05 reviews: `.gitattributes` LF, console-only CSP (`csp.conf`), `gen-keys` secret-directory guard + `make preflight`, redis `tmpfs /tmp`, ASCII-only phone digits; CLAUDE.md §11 + architecture §13 notes | Moaz | infra + identity + docs | `chore/P1-06-phase1-wrapup` · `docs/P1-06-notes` | P1-01..05 | ✅ | [`P1-06_REPORT.md`](reports/P1-06_REPORT.md) · PR #22 `ed49e8d` + #23 `3e3190f` |

## Phase 2 — Identity & One-Time e-KYC (Sun 6 Dec) · FR-01, FR-02 · Gate G3 ✅ · **All 5 tasks ✅ merged 2026-12-07** · merge order P2-01 → P2-03 → P2-02 → P2-04 → P2-05
| ID | Task | Member | Layer | Branch | Depends on | Live check by | Status | Report |
|---|---|---|---|---|---|---|---|---|
| P2-01 | Identity **Onboarding** (`/otp/request`, `/signup`), **Session** `/auth/password-reset`, **Address** (`/address/lookup` on Nominatim: 1 req/s Redis bucket, 7-day cache, 2 s timeout, 1 retry, breaker, `fake`; `PUT /me/address`), **Profile** (`GET /me` + address, `PUT/DELETE /me/devices`, `GET/POST/PATCH /staff`), Job Publisher (`notify.outbound`, `kyc.verify` producer API), device-token repository | Shahd | backend | `feat/P2-01-onboarding-api` | G2 ✅ | Shahd | ✅ | [`P2-01_REPORT.md`](reports/P2-01_REPORT.md) · PR #26 `27c98e8` · `RESET` unknown phone stores a never-sent row; tries counted before verify; bare `errors[].field` (D-M3-26) |
| P2-02 | `citypulse_common.presign` (local SigV4 PUT/GET, 15 min); KYC `/kyc/upload-urls`, `/kyc`, `/kyc/status`; `worker.identity` `kyc.verify`: OpenCV card pipeline + Arabic-Indic **digit classifier trained in the image build (ADR-014; 6/6 synthetic numbers)**, Tesseract name/address best effort, liveness rule, face match 0.6, HMAC duplicate check, AES-256-GCM vault, `UPLOAD_MISSING`, push via `notify.outbound`; demo-card tool (`--face`, gitignored output) | Moaz | common + backend + worker | `feat/P2-02-kyc-verify` | P2-01 (publisher; fakes first) | Moaz | ✅ | [`P2-02_REPORT.md`](reports/P2-02_REPORT.md) · PR #27 `406b558` · presign done (blocker #14 closed); HOG + k-NN without `cv2.ml` (ADR-014 amendment 1); record re-read 5 × 0.5 s; selfie-copy guard; `SERVICE_UNAVAILABLE` |
| P2-03 | `worker.identity` `notify.outbound`: templates, SMS `console` / `android_gateway`, push `log` / `fcm` (dead tokens deleted), 5 s timeout + 3 back-off retries + breaker, dedupe, OTP `XDEL` + no OTP code in the DLQ; gateway contract test with `respx` | Youstina | worker | `feat/P2-03-notify-outbound` | P2-01 (device repo; fakes first) | Youstina (+ gateway phone) | ✅ | [`P2-03_REPORT.md`](reports/P2-03_REPORT.md) · PR #28 `8f87a42` · `PermanentError` / `scrub` hooks; template registry; live SMS moved to G3 |
| P2-04 | Mobile onboarding A: sign-up (phone → OTP → name + password), forgot-password flow, onboarding hub (steps), **`CpAddressPinPicker`** (MapLibre, centre pin, 600 ms reverse-geocode, manual fallback) + address form, session adoption after sign-up | David | mobile | `feat/P2-04-onboarding-account-address` | P2-01 (live) | **Shahd** (D-M3-22) | ✅ | [`P2-04_REPORT.md`](reports/P2-04_REPORT.md) · PR #29 `e6f9428` · live check by Shahd (§4b); address-field reset fix `8dfc0ce`; uvicorn query-string logging → P3-01 |
| P2-05 | Mobile onboarding B: KYC intro, **`CpGuidedCameraOverlay`** ID front/back (quality checks, auto-capture), selfie + ML Kit blink liveness, compression, presigned uploads (no auth header), submit, status polling + push, token refresh on VERIFIED (D7-2), rejection retry; FCM device registration (`PUT/DELETE /me/devices`) | Zeyad | mobile | `feat/P2-05-onboarding-kyc-capture` | P2-02 (live), P2-04 (router placeholder) | Zeyad | ✅ | [`P2-05_REPORT.md`](reports/P2-05_REPORT.md) · PR #30 `8c281e1` · camera ownership fixes (`6651b40`, `f2f8575`) live-rechecked; `PresignedUploader`, push registration; `TraceInterceptor` redaction → P3-03 |

**Phase 2 parallel rules.** Shared files are split so five branches can run at once: identity `main.py` (each task adds only its own wiring lines), `docs/api/openapi-identity.json` (regenerate with `make openapi` **after** rebasing; take `dev`'s copy on conflict and re-export), mobile `app_en.arb`/`app_ar.arb` (P2-04 keys prefixed `signup`/`otp`/`address`/`onboarding`/`reset`, P2-05 keys prefixed `kyc`/`push`; append at the end; keep both on conflict) and `lib/app/router/*` (P2-04 owns it; P2-05 changes only the `/onboarding/kyc` route builder after P2-04 is merged).

## Phase 3 — Civic Reporting & 30 m Dedup (Mon 7 Dec) · FR-03, FR-04, FR-05 · QA 5.2 · Gate G4 · **Prompts issued 2026-12-07** · merge order P3-01 A → (P3-01 B ∥ P3-02) → P3-04 → P3-03 → P3-05
| ID | Task | Member | Layer | Branch | Depends on | Live check by | Status | Report |
|---|---|---|---|---|---|---|---|---|
| P3-01 | **Part A (small PR, first):** civic kernel `civic.domain.{tickets,receipts,geo,media,intake,ports}` + `civic.adapters.{geo_queries,receipt_store}` (shared 30 m query, geohash-7 3 × 3 lock cells, `IntakeMessage`, `RedisReceiptStore`). **Part B:** `GET /categories` (60 s cache), `GET /zones` (read-only), `POST /media/upload-urls` (INITIAL/DISPUTE/COMPLETION rules), `GET /tickets/nearby` (30 m + photo URL), `POST /tickets` 202 + `Idempotency-Key` (one Lua step: claim + QUEUED receipt + `XADD`; `503 INTAKE_UNAVAILABLE`), `GET /receipts/{id}`, `GET /tickets/mine`, `GET /tickets/{id}`, `GET /tickets` (staff list, read-only); `citypulse_common.idempotency`; path-only uvicorn access logs | Youstina | backend + common | `feat/P3-01-civic-kernel` · `feat/P3-01-civic-intake-api` | G3 ✅ | Youstina | 🟦 | — |
| P3-02 | `worker.civic` `civic.intake` consumer: media `HEAD` (`MEDIA_MISSING`), category check, READ COMMITTED transaction with sorted geohash advisory locks, 30 m recheck, new ticket / merge (subscriber, `upvote_count`, `INITIAL` photos, history, zone), receipt after commit, `REPORT_*` push templates, `on_dead` → `FAILED INTAKE_FAILED`; MinIO test fixture; cross-boundary + concurrency integration tests; `CIVIC_INTAKE_CONCURRENCY` | Shahd | worker + civic + tests | `feat/P3-02-civic-intake-worker` | P3-01 A | Shahd | 🟦 | — |
| P3-03 | Mobile civic report: category picker, 1–3 photos (in-app camera + gallery for initial photos), compression ≤ 1 MiB (~400 KB), presigned upload, map centre pin + landmark, 30 m nearby sheet → upvote, submit with one `Idempotency-Key` across retries, receipt polling (`CpReceiptTracker`), My reports + ticket detail, `REPORT_*` push routes, `TraceInterceptor` redaction | David | mobile | `feat/P3-03-mobile-civic-report` | P3-01 B + P3-02 (live only; fakes first) | **Shahd or Moaz** (D-M3-22) | 🟦 | — |
| P3-04 | Web civic console: MapLibre clustered pins by status group, `CpDataTable`, detail drawer (presigned photos, history), filters (status groups, category, zone for MANAGER, map-view bbox) in the URL; storage origin added to the console CSP at gateway start | Moaz | web + gateway | `feat/P3-04-web-civic-map` | P3-01 B (types) | Moaz | 🟦 | — |
| P3-05 | QA 5.2 harness: k6 `qa-5-2-civic-spike.js` (300/min, idempotent replays, thresholds), `run-qa52.sh` (worker `SIGKILL` + restart, PostgreSQL pause), `verify_qa52.py` (0 lost, 0 queued, 0 duplicate open tickets ≤ 30 m), `make load-qa52`; edge suite (29/31 m, 29.9/30.1 m, statuses, 20 parallel duplicates, geohash cell edge + corner, chain, upvotes, redelivery) | Zeyad | tests | `feat/P3-05-civic-qa52-tests` | P3-01 A; P3-02 (edge suite); P3-01 B + P3-02 (dry run) | Zeyad | 🟦 | — |

**Phase 3 parallel rules.** P3-01 Part A is a small PR merged first; nobody else edits its kernel files (ask Youstina). Civic `main.py`/`config.py` and `citypulse_common` belong to P3-01 B; `worker/civic/**`, `worker/identity/notify/templates.py`, `backend/tests/integration/conftest.py` and the worker line in `compose.yaml` to P3-02; `infra/nginx/**` and the gateway env in `compose.yaml` to P3-04; `tests/load/**`, `test_civic_dedup_edges.py` and the `load-qa52` Makefile target to P3-05. `docs/api/openapi-civic.json`: regenerate after rebasing (take `dev`'s copy on conflict, re-export). Mobile ARB keys from P3-03 use the prefixes `report`/`receipt`/`tickets`; web i18n keys from P3-04 use `civic.*`.

## Phase 4 — Emergency SOS, Live Tracking, Call (6 Dec) · FR-06, FR-07, FR-08, FR-13 · Gate G5
| ID | Task | Member | Layer | Branch | Depends on | Status | Report |
|---|---|---|---|---|---|---|---|
| P4-01 | SOS intake (one `MULTI/EXEC`, idempotency, < 10 KB), lifecycle endpoints + state machine, active/history reads, panic-audio URL + attach, Realtime Gateway | Moaz | backend | `feat/P4-01-sos-lifecycle` | P1 | ⬜ | — |
| P4-02 | WebSockets: `/track` (3 s, `gps_batch`, acks, status frames, `4000` close) and `/console` Feed Hub (`alert.new/updated` + `seq`, `position`, `signal.lost` 5 s sweep, `call.updated`), first-frame auth, **`call.*` signalling relay with sender checks** (ADR-011) | Zeyad | backend | `feat/P4-02-emergency-websockets` | P1 | ⬜ | — |
| P4-03 | `worker.emergency` archive consumer (snapshot upsert + `seq`, history, calls, tracks LineString) + 90-day purge; **Call** controller (`POST /{id}/call`, call state machine, 30 s no-answer timer, `CALL_REQUESTED`/`CALL_STATUS`), `VOICE_PROVIDER=fake|webrtc` | Shahd | worker + backend | `feat/P4-03-archive-call` | P1 | ⬜ | — |
| P4-04 | Web dispatcher live console (dark): live map, alert queue, detail drawer, lifecycle actions, **call button + in-browser WebRTC audio (`shared/call`)**, signal-lost, new-alert sound | David | web | `feat/P4-04-dispatcher-console` | P1 | ⬜ | — |
| P4-05 | Mobile SOS: panic hold, branches + sub-options, foreground GPS 3 s over WS, reconnect + `gps_batch`, status screen, cancel, 10 s audio, `503` direct-dial (122/123/180), **incoming-call sheet + `flutter_webrtc` answer/hang-up** | Youstina | mobile | `feat/P4-05-mobile-sos` | P1 | ⬜ | — |

## Phase 5 — Repair, Proof & Feedback Loop (7 Dec) · FR-09..FR-12 · Gate G6
| ID | Task | Member | Layer | Branch | Depends on | Status | Report |
|---|---|---|---|---|---|---|---|
| P5-01 | Civic **Workflow**: triage, reject, assignments, `work-orders/mine` (proximity), status transitions, history, 409 rules | Zeyad | backend | `feat/P5-01-civic-workflow` | P3 | ⬜ | — |
| P5-02 | Civic **Feedback**: completion (50 m, < 10 min), confirmation + 2-axis rating, disputes + manager decision; worker timers `CLOSED_AUTO` 72 h + MV refresh 5 min; notifications | Youstina | backend + worker | `feat/P5-02-civic-feedback` | P3 | ⬜ | — |
| P5-03 | Mobile crew: work orders by proximity, status actions, in-app completion camera (no gallery, mock-location guard), geofence error UX | Moaz | mobile | `feat/P5-03-mobile-crew` | P3 | ⬜ | — |
| P5-04 | Mobile citizen feedback: push deep link, before/after, confirm + rating, dispute with fresh photo | Shahd | mobile | `feat/P5-04-mobile-feedback` | P3 | ⬜ | — |
| P5-05 | Web triage & assignment UI + disputes review UI | David | web | `feat/P5-05-web-triage-disputes` | P3 | ⬜ | — |

## Phase 6 — Admin, Analytics & Hardening (8 Dec, morning) · FR-14, QA 5.3, QA 5.5 · Gate G7
| ID | Task | Member | Layer | Branch | Depends on | Status | Report |
|---|---|---|---|---|---|---|---|
| P6-01 | Admin config CRUD (departments, categories, zones, crews, members) + analytics endpoints (heatmap GeoJSON, response-times, crew-ratings) | David | backend | `feat/P6-01-admin-analytics-api` | P5 | ⬜ | — |
| P6-02 | Web manager analytics: MapLibre heatmap layer, response-time charts, crew ratings, KPI tiles, filters | Zeyad | web | `feat/P6-02-web-analytics` | P5 | ⬜ | — |
| P6-03 | Web admin configuration shell + Departments, Categories, Zones (polygon drawing) screens | Youstina | web | `feat/P6-03-web-admin-config` | P5 | ⬜ | — |
| P6-04 | OpenAPI export + contract tests vs SAD Tables 4.3–4.5 (+ ADR-011 changes); QA 5.3 security tests (401/403, bucket 403, no PII in logs/dumps, call-frame sender checks); problem+json conformance incl. Nginx | Moaz | tests | `feat/P6-04-contract-security-tests` | P5 | ⬜ | — |
| P6-05 | Cross-service integration suite (≥ 3 flows), DLQ inspect/replay CLI, worker kill/restart recovery test | Shahd | tests + worker | `feat/P6-05-integration-resilience` | P5 | ⬜ | — |
| P6-06 | Small web task: admin **Crews & Crew members** screens (list, create, activate/deactivate, add/remove members) + **Staff accounts** screen on `GET/POST/PATCH /api/identity/staff` (built in P2-01) and a console "Set / forgot password" page on the OTP `RESET` flow | Shahd | web | `feat/P6-06-web-crews-admin` | P5, P6-03 shell | ⬜ | — |

## Phase 7 — QA Evidence, Release & Docs (8 Dec afternoon–night; 9 Dec morning buffer + submit) · Gate G8
| ID | Task | Member | Layer | Branch | Depends on | Status | Report |
|---|---|---|---|---|---|---|---|
| P7-01 | k6 QA 5.1 (SOS receipt < 500 ms; console alert < 1 s via WS timing) + **demo-laptop runbook** (`compose.demo.yaml`, live SMS gateway, FCM, WebRTC call on same Wi-Fi, optional tunnel) + clean-clone `docker compose up` test on a second laptop | Moaz | tests + infra | `feat/P7-01-qa51-demo` | P6 | ⬜ | — |
| P7-02 | Run QA 5.2 spike + fault injection; collect results, graphs, interpretation | Shahd | tests | `feat/P7-02-qa52-evidence` | P6 | ⬜ | — |
| P7-03 | QA 5.5 timed modifiability (add "Park Maintenance" department under load, 0 restarts) + QA 5.4 usability timing protocol | Youstina | tests | `feat/P7-03-qa55-qa54` | P6 | ⬜ | — |
| P7-04 | Playwright web E2E smoke + demo script | Zeyad | tests + web | `feat/P7-04-web-e2e` | P6 | ⬜ | — |
| P7-05 | Flutter `integration_test` flows (onboarding, civic, SOS) + README (architect-drafted) + conformance table + ADR files check + diagram updates (`deployment.mmd`, C4 L1/L2 external labels for ADR-011..013) | David | tests + docs | `feat/P7-05-mobile-e2e-docs` | P6 | ⬜ | — |
| P7-06 | Optional iOS build check on the Mac: `flutter build ios --simulator` + run on iOS Simulator; screenshot for Constraint 4 evidence (no APNs push on iOS — needs paid Apple account) | Moaz | mobile | `chore/P7-06-ios-check` | P6 | ⬜ | — |

## Layer coverage check (every member touches backend, frontend and tests)
| Member | Backend / worker / DB | Frontend | Tests / QA | Infra |
|---|---|---|---|---|
| Moaz | P1-04, P2-02, P4-01 | P3-04 (web), P5-03 (mobile), P7-06 (iOS, optional) | P1-04, P6-04, P7-01 | P0-01, P7-01 |
| Shahd | P0-02, P1-01, P2-01, P3-02, P4-03 | P5-04 (mobile), P6-06 (web) | P3-02, P6-05, P7-02 | — |
| Youstina | P0-03, P1-02, P2-03, P3-01, P5-02 | P4-05 (mobile), P6-03 (web) | P7-03 | — |
| Zeyad | P1-03, P4-02, P5-01 | P0-04, P1-03, P6-02 (web), P2-05 (mobile) | P3-05, P7-04 | — |
| David | P6-01 | P0-05, P1-05, P2-04, P3-03 (mobile), P4-04, P5-05 (web) | P7-05 | — |

---

## Decisions (G0 2026-11-29, amended 2026-12-01)
| ID | Decision | Status |
|---|---|---|
| D-M3-1 | **Moaz + Shahd review and merge all PRs** (CODEOWNERS), after architect verification of the report. Everyone works across all layers; Moaz + Shahd also carry heavier infra. Shahd gets a small web task (P6-06) | ✅ Confirmed (amended) |
| D-M3-2 | ~~Local stack + shared dev VM~~ → **Local stack on every laptop; demo on the presenter's laptop with `compose.demo.yaml`; optional Cloudflare Quick Tunnel; no VM (ADR-013)** | ✅ Amended 2026-12-01 |
| D-M3-3 | Staff accounts (DISPATCHER, MANAGER, WORKER) via seed + identity admin CLI; no staff sign-up endpoint | ✅ Confirmed |
| D-M3-4 | ~~FR-13 = Twilio Conference (ADR-010)~~ → **FR-13 = in-app WebRTC voice call, signalling over existing WebSockets (ADR-011; ADR-010 superseded)** | ✅ Amended 2026-12-01 |
| D-M3-5 | ~~Mapbox~~ → **OpenFreeMap tiles + MapLibre (web `react-map-gl/maplibre`, mobile MapLibre package) + Nominatim reverse geocoding; OTP SMS via SMS Gateway for Android (ADR-012)** | ✅ Amended 2026-12-01 |
| D-M3-6 | Squash-merge feature → `dev`; merge-commit `dev` → `main` per gate, tag `m3-phase-N` | ✅ Confirmed |
| D-M3-7 | Web: Vite + React Router + TanStack Query + Zustand + Tailwind v4 + Radix | ✅ Confirmed |
| D-M3-8 | Python 3.15 vs 3.14 for identity + worker decided by P0-03 spike → **3.15 for every image** (identical results on both; no Python ADR) | ✅ Decided 2026-12-04 |
| D-M3-9 | ~~Release Phase 2 and Phase 3 together~~ → **Rejected 2026-12-01: strictly one phase at a time** (P0 → P1 → … → P7); every task verified and merged before the next phase's prompts are issued | ✅ Decided (rejected) |
| D-M3-11 | Zero-cost stack (ADR-011/012/013) confirmed by the team; Supabase Storage dropped | ✅ Confirmed 2026-12-01 |
| D-M3-10 | Secrets shared as one private `.txt` file, offline among the 5 members, kept outside the repo folder (no password manager) | ✅ Recorded 2026-12-01 |
| D-M3-12 | Android `applicationId` / iOS bundle id = **`com.citypulse`** (matches the Firebase Android app in project `citypulse-18e16`; replaces the planned `com.group7se2.citypulse`) | ✅ Recorded 2026-12-02 |
| D-M3-13 | MinIO images = `pgsty/minio` + `pgsty/mc` with pinned RELEASE tags + digests (`minio/minio` is no longer pullable) | ✅ Recorded 2026-12-04 |
| D-M3-14 | Shared problem codes: `VALIDATION_FAILED` + `INTERNAL_ERROR` (SAD), plus `NOT_FOUND`, `METHOD_NOT_ALLOWED`, `HTTP_ERROR`; `type` URI `https://citypulse.local/problems/<kebab>`; "6 rules = 9 import-linter contracts" accepted | ✅ Recorded 2026-12-04 |
| D-M3-15 | Client packages: `phosphoricons_flutter` (replaces `phosphor_flutter`, which fails on Flutter 3.50), `maplibre_gl` 0.28.1, `material_ui`; web fonts via `@fontsource`; receipt icons hourglass-medium / check-circle / arrow-fat-up / warning-circle on both clients | ✅ Recorded 2026-12-04 |
| D-M3-16 | **Docs single-writer rule:** protected docs change only in one architect `docs/*` PR per gate (see "Doc sync protocol"); CI job `protected-docs` fails any other branch that touches them | ✅ Recorded 2026-12-04 |
| D-M3-17 | **No AI attribution** in commits or PR text (no AI `Co-Authored-By`, no "Generated with …", no session links); `.claude/settings.json` `attribution` off; CLAUDE.md §10 + rule 11; Cursor rule; CI job `no-ai-attribution` (script `.github/scripts/check-ai-attribution.sh`) | ✅ Recorded 2026-12-05 |
| D-M3-18 | Shared auth guard codes: 401 `AUTH_REQUIRED` / `TOKEN_INVALID` / `TOKEN_EXPIRED` / `TOKEN_REVOKED`, 403 `AUTH_ROLE_FORBIDDEN` / `KYC_REQUIRED` (SAD Table 4.10 AUTH*/TOKEN* families); JWT `iss=citypulse-identity`, `aud=citypulse` | ✅ Recorded 2026-12-05 |
| D-M3-19 | Migrations and seeds run on every `docker compose up`: `migrate-*`, `seed` (civic config) and `seed-identity` (staff/demo users from `infra/seed/seed_manifest.json`) are default-profile one-shot jobs; services `depends_on` them (`service_completed_successfully`); seed password from `SEED_USER_PASSWORD` (local default only) | ✅ Recorded 2026-12-05 |
| D-M3-20 | Release PRs `dev` → `main` pass `protected-docs`; `backend`/`web`/`mobile`/`tokens` stay informational (path-filtered) but **must be green before any merge** (team rule) | ✅ Recorded 2026-12-05 |
| D-M3-21 | Civic seed is **insert-missing-only** (`ON CONFLICT DO NOTHING`, sequences reset to `max(id)`), so a manager's runtime config edits survive every `docker compose up` (amends P1-02 R5) | ✅ Recorded 2026-12-06 |
| D-M3-22 | **8 GB laptop rule (David):** his agents never run the Docker stack and the emulator together. They verify with unit/widget tests on fakes, `dart format`, `flutter analyze`, `check_layers.sh`. **Shahd** checks out the PR branch and runs the live stack + emulator check, and pastes it into the report's §4b before the PR is merged. Same rule for any future member on ≤ 8 GB | ✅ Recorded 2026-12-06 |
| D-M3-23 | **No refresh-token grace window and no per-IP `/auth/refresh` limit** in M3 (P1-05 §9, P1-06 §9). Clients keep single-flight refresh; `/auth/refresh` stays on the general `api_ip` limit (carrier-grade NAT) | ✅ Recorded 2026-12-06 |
| D-M3-24 | Phase 1 as-built: consumer groups start at id `0`; worker `stop_grace_period: 30s`; previous JWT key named by `JWT_PUBLIC_PREVIOUS_SECRET`; web refresh token in `sessionStorage` (architecture §13); `tickets.severity DEFAULT 'MEDIUM'`; `mv_defect_heatmap` = current open state, P6-01 aggregates live on `civic.tickets` when `from`/`to` are given (≤ 90 days) | ✅ Recorded 2026-12-06 |
| D-M3-25 | Phase 2 contract clarifications (no new endpoint, field, state or code — architecture §15): KYC row created at `POST /kyc`; OTP code hashed with Argon2id; `RESET` for an unknown phone returns 202 and sends nothing; staff created by `POST /staff` set their password through the OTP `RESET` flow; dead-lettered `kyc.verify` → `REJECTED` + `ID_UNREADABLE`; liveness challenge `BLINK`; notify templates; Redis keys `identity:geo:*`, `identity:notify:*` | ✅ Recorded 2026-12-06 |
| D-M3-26 | Phase 2 as-built (architecture §16): `RESET` for an unknown phone stores a never-sent OTP row and applies the same limits; OTP tries counted before verification; bare `errors[].field` path + field-level `errors[].code`; shared `SERVICE_UNAVAILABLE` (503, retryable); staff `{user}` = staff item; `kyc.verify` record re-read 5 × 0.5 s; selfie-copy guard → `LIVENESS_FAILED`; ADR-014 amendment 1 (HOG + k-NN, no `cv2.ml`); runtime hooks `PermanentError` / `on_dead` / `scrub`; client rules (`Problem.retryAfter`, ASCII digits, one camera per flow) | ✅ Recorded 2026-12-07 |
| D-M3-27 | Phase 3 civic contract clarifications (architecture §17, no new endpoint, field, state or code): client media key `uploads/{sub}/{uuid}.jpg` (object `civic-media/` + key), worker `HEAD` → `MEDIA_MISSING` for missing / > 1 MiB / non-JPEG; idempotency claim + receipt + `XADD` in one Lua step, `503 INTAKE_UNAVAILABLE`; worker order of checks, geohash-7 3 × 3 advisory locks at READ COMMITTED, merge/new rules (reporter is not an upvote), `REPORT_*` push templates; read shapes for categories, zones, nearby, mine, detail, staff list; P3-01 builds `GET /zones` and `GET /tickets` read-only (P6-01 / P5-01 add the writes); P3-01 delivered as two PRs (kernel first) | ✅ Recorded 2026-12-07 |
| HW | Android = primary daily/demo target; Moaz runs optional iOS check on a Mac (H-04, P7-06); Moaz + Shahd 32 GB, Youstina + Zeyad 16 GB+, **David 8 GB (D-M3-22; live checks of his mobile PRs by Shahd or Moaz)** | ✅ Amended 2026-12-07 |

## M3 design-change log (feeds the M3 "Design changes" section)
| Date | Change | Reason | ADR | Status |
|---|---|---|---|---|
| 2026-11-29 | FR-13 bridge as two outbound Twilio legs joined in a Conference | Twilio trial blocks `<Dial><Number>` | ADR-010 | **Superseded 2026-12-01** |
| 2026-12-01 | FR-13 as in-app WebRTC voice call; signalling over existing Emergency WebSockets; Twilio webhook removed | Twilio needs a card; unreliable in Egypt; zero-cost rule | ADR-011 | Accepted |
| 2026-12-01 | OTP SMS via SMS Gateway for Android; tiles OpenFreeMap + MapLibre; reverse geocoding public Nominatim | Mapbox/Twilio need a card; Firebase Phone Auth is Blaze-only | ADR-012 | Accepted |
| 2026-12-01 | No cloud VM or shared dev server; demo on a laptop; MinIO everywhere; optional Quick Tunnel | Azure for Students failed; all free VMs need a card; rubric only needs one command | ADR-013 | Accepted |
| 2026-12-04 | National ID number read by an OpenCV glyph pipeline + Arabic-Indic digit classifier; Tesseract kept only for name/address | P0-03 spike: Tesseract `ara` read 0/6 numbers while segmentation worked 6/6 | ADR-014 | Accepted |
| 2026-12-07 | Digit classifier built as HOG + pixels → PCA → k-NN on OpenCV core + numpy (no `cv2.ml`); selfie-copy guard added | OpenCV 5.1 wheel has no `cv2.ml` / `HOGDescriptor`; HOG alone misread ٣/٢ | ADR-014 amendment 1 | Accepted |

## Blockers & risks (live)
| # | Blocker / risk | Owner | Mitigation | Status |
|---|---|---|---|---|
| 1 | ~~Twilio SMS filtering in Egypt~~ | Moaz | Twilio dropped (ADR-011/012) | Closed 2026-12-01 |
| 2 | ~~CV wheels on Python 3.15 (R-04)~~ | Youstina | P0-03: builds and runs on 3.15 | Closed 2026-12-04 |
| 13 | ~~Backend CI never ran (`astral-sh/setup-uv@v10` unresolvable) since P0-02~~ | Moaz | Pinned `v10.4.2` (#13); first run green (92 tests, 9 contracts, 3 images) | Closed 2026-12-05 |
| 3 | Laptop RAM (full stack + emulator) — **re-opened 2026-12-06:** David's laptop has 8 GB, and the stack + emulator together freeze it | David / Shahd | D-M3-22: David's agents verify offline (tests on fakes, analyze, format, layer check); Shahd runs the live check on his mobile PRs (P2-04, P3-03, …) and on his web PRs if needed (P4-04, P5-05); David reviews the result with her | **Open (managed)** |
| 4 | M4 (ATAM) due same day | Architect | M4 drafted in Claude Project 5–8 Dec in parallel | Open |
| 5 | ~~Private-repo rulesets need GitHub Pro~~ | Moaz | Repo made public; rulesets active | Closed 2026-12-01 |
| 6 | Live OTP depends on one Android phone with SMS credit (R-M3-6) | Moaz | `console` provider everywhere else; phone charged and on Wi-Fi for the demo; screenshot evidence | Open |
| 7 | WebRTC through strict mobile NAT (R-M3-7) | Shahd / David / Youstina | Demo devices on same Wi-Fi/hotspot; optional TURN via `WEBRTC_ICE_SERVERS`; `fake` provider in CI | Open |
| 8 | Single demo laptop (R-M3-8) | Moaz | Second member (Shahd) rehearses full demo on her laptop by 8 Dec | Open |
| 10 | Exposed credentials: SMS gateway password (pasted log) and FCM private key `a127adca…` (uploaded file) | Moaz | Delete key `a127adca…` in Google Cloud IAM → Service accounts → Keys; generate a new one in Firebase; regenerate SMS gateway password; re-share offline | Open — confirm rotation (needed for the P3-03 AC8 live push and the demo) |
| 9 | **Schedule:** G1 closed 5 Dec ~02:00; 7 phases (P1–P7) for 5–9 Dec, strictly sequential | All | Proposed calendar below — team decides at the start of Phase 1 | Open — decision needed |
| 11 | National ID OCR accuracy on real cards (R-07, ADR-014) | Moaz (P2-02) | Digit classifier + structure check; reject as `ID_UNREADABLE` rather than store a wrong number; retake flow; first-try rate measured in P7-03 | Open |
| 14 | ~~`citypulse_common.presign` was still a stub after Phase 1~~ | Moaz (P2-02) | Implemented in P2-02 (#27); P3-01 and P4-01 reuse it | Closed 2026-12-07 |
| 16 | Tag `m3-phase-2` was created on `main` at `182bf65` (the Phase 1 release merge) before the Phase 2 release PR was merged | Moaz | Merge the release PR, then move the tag to the new merge commit (`git tag -f` + `git push -f origin m3-phase-2`, commands in the kickoff chat); check with `git log -1 m3-phase-2` | Open — fix before P3 merges start |
| 17 | `citypulse_common.idempotency` was still a stub after Phase 2 | Youstina (P3-01) | P3-01 fills it (body hash + record codec); P4-01 reuses it | Open — in P3-01 |
| 15 | Follow-ups from Phase 1 reports: `audit_log` / `emergency_status_history` `REVOKE UPDATE, DELETE` and no `alembic_version` writes for runtime logins; per-service MinIO users; SSE for `kyc-private` → **P6-04**. ERD refresh (P1-01 §8) + `severity` default → **P7-05**. Storage origin in the console CSP → **P3-04** (in its prompt, R9). From Phase 2 reports: `DEAD_TOKEN_ERRORS` narrowing + problem `instance` path masking → **P6-04**; `TraceInterceptor` path redaction → **P3-03**; uvicorn query-string logging → **P3-01**; OTP resend absolute time → **P7-05** | Architect | Listed in the receiving task prompts | Open — scheduled |
| 12 | Path-filtered required checks (`backend`, `web`, `mobile`, `tokens`) never report on PRs outside their paths → merge blocked if marked required | Moaz | Required checks on `dev`/`main` = `agent-docs` + `protected-docs` only; path-filtered jobs stay informational | Open — set in GitHub at G1 |

## Proposed calendar from G1 (team to approve)
| Phase | Work window | Gate | Notes |
|---|---|---|---|
| P1 Platform core | Sat 5 Dec 10:00 → Sun 6 Dec 02:00 | G2 ✅ Sun 6 Dec | merge order P1-01 → P1-02 → P1-04 → P1-03 → P1-05 → P1-06 |
| P2 e-KYC | Sun 6 Dec 10:00 → 22:00 | G3 Sun night | prompts issued 09:30; live checks for David's PR by Shahd (D-M3-22) |
| P3 Civic report + dedup | Mon 7 Dec 06:00 → 16:00 | G4 Mon ~17:00 | **re-planned 7 Dec** (G3 closed 04:49): P3-01 A by ~08:00, P3-01 B + P3-02 by ~13:00, P3-04/P3-03/P3-05 by ~16:00 |
| P4 SOS + tracking + call | Mon 7 Dec 17:00 → Tue 8 Dec 05:00 | G5 Tue ~06:00 | largest phase; architect pre-writes prompts during P3 (proposed shift, team to confirm) |
| P5 Repair + feedback | Tue 8 Dec 08:00 → 14:00 | G6 | proposed shift |
| P6 Admin + analytics + hardening | Tue 8 Dec 14:00 → 21:00 | G7 | |
| P7 QA evidence + release | Tue 8 Dec 21:00 → Wed 9 Dec 10:00 | G8 | code freeze Tue 21:00; M4 (ATAM) drafted in parallel by the architect from 6 Dec |

Rule to keep this: the architect writes phase N+1 prompts while phase N is coding; the wrap-up docs PR + next prompts land together, minutes after a gate passes.

## Doc sync protocol (D-M3-16) — how the protected docs stay current without merge conflicts
1. **Coding agents never edit** `CLAUDE.md`, `AGENTS.md`, `docs/project/*`, `docs/adr/*`, `docs/m3/progress_implementation.md`, `docs/m3/M3_*.md`, `docs/m3/tasks/*`, `docs/design/*`, `frontend/design-tokens/design-tokens.json` (CLAUDE.md rule 3). They write proposals in their report §9; the report file itself lives in `docs/m3/reports/` and is allowed. The `protected-docs` CI job fails any non-`docs/*` branch that touches a protected path.
2. **One writer per gate.** After the last task PR of a phase is merged, the architect prepares **one** `docs/PN-wrapup-…` PR (this tracker, `architecture.md`, `CLAUDE.md` + `AGENTS.md`, Design System/tokens, ADRs). Moaz or Shahd opens it, the other approves, squash-merge.
3. **Order at every boundary:** last task PR merged → wrap-up docs PR merged → gate check on `dev` (2 laptops) → tag `m3-phase-N` on the merge to `main` → next phase prompts (`docs/m3/tasks/P(N+1)-0X.md`, added in the same wrap-up PR or a second `docs/` PR) → agents branch from the **updated** `dev`. Nobody branches for the next phase before the wrap-up PR is merged, so no feature branch ever carries an old copy of a protected doc.
4. **Inside a phase,** status moves (🟦 → 🟪 → ✅) are kept in chat by the architect and written in the wrap-up PR, not one commit per task — that is what keeps `dev` free of doc conflicts while five branches are open.
5. The Claude Project knowledge copies (`architecture.md`, `claude/progress_implementation.md`, `CLAUDE.md`, `claude/DESIGN_SYSTEM.md`, `claude/design-tokens.json`, ADRs) are refreshed by the architect from the same wrap-up PR, so chat and repo never drift.
