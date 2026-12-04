# CityPulse — Milestone 3 Implementation Tracker

> **Repo path:** `docs/m3/progress_implementation.md` · Separate from `docs/project/progress.md` (which tracks M1/M2/M4 documents).
> **Updated only by the orchestrator** (Moaz, after the architect verifies a report) on `dev` — never by coding agents, never on feature branches (prevents merge conflicts).
> **Deadline:** M3 + M4 due **Wed 9 Dec 2026**. Target: code freeze **Tue 8 Dec 18:00**.
> Last update: 2026-12-04 (21:00) — **Phase 0 complete: P0-01..P0-05 verified and squash-merged to `dev`** (#5 `9a1aef0`, #6 `f86b7f4`, #7 `e9b5b6e`, #8 `225c92e`, #9 `2beef6a`). Architect wrap-up PR (`docs/P0-wrapup-architect-fixes`: tokens v1.1, ADR-014, doc sync) → then **Gate G1** on 2 laptops. Phase 1 prompts are issued only after G1 passes. Phases stay strictly sequential (D-M3-9 rejected).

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
| David Atif | Full-stack (mobile, web, backend, tests) | `david-atef26` (replaces `davidatif10-creator`) | ✅ (confirmed by Moaz) | 16 GB+ |

## Phase gates
| Gate | Condition to pass | Status |
|---|---|---|
| **G0** | Team confirms kickoff plan + open decisions D-M3-1..8 | ✅ 2026-11-29 |
| **GH** | Human setup H-01..H-05 done and check outputs verified by architect; zero-cost ADR PR merged | ✅ 2026-12-02 |
| **G1** | Phase 0 merged; on a **clean clone of `dev`**: `make keys && docker compose up -d --build` → all containers healthy, `make smoke` green (3 services 200 via gateway); web `/_kit` + mobile `/dev/kit` run; confirmed on ≥ 2 laptops (Moaz + one other) | 🟨 Phase 0 merged 2026-12-04; wrap-up PR + 2-laptop check pending (steps: `docs/m3/G1_CHECKLIST.md`) |
| **G2** | Phase 1 merged; login works mobile + web against local stack; worker consumes a test stream | ⬜ |
| **G3** | Phase 2 merged; full e-KYC onboarding demo (FR-01, FR-02) | ⬜ |
| **G4** | Phase 3 merged; civic report + 30 m dedup demo (FR-03..05) | ⬜ |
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

## Phase 1 — Platform Core (3 Dec) · Gate G2
| ID | Task | Member | Layer | Branch | Depends on | Status | Report |
|---|---|---|---|---|---|---|---|
| P1-01 | Alembic setup + full migrations: `identity_db` (Table 3.13) and `emergency` schema (Table 3.15); `migrate-*` compose jobs | Shahd | db | `feat/P1-01-migrations-identity-emergency` | P0-01, P0-02 | ⬜ | — |
| P1-02 | Alembic + full migrations: `civic` schema (Table 3.14, GiST, partial uniques, MVs); deterministic seed (departments, 5 categories, zones, crews) from `infra/seed/seed_manifest.json` | Youstina | db | `feat/P1-02-migrations-civic-seed` | P0-01, P0-02 | ⬜ | — |
| P1-03 | Identity **Session** controller (login, refresh rotation, logout, JWKS, RS256 token issuer), staff/demo user CLI from seed manifest; web login + session + `RequireRole` + console shell | Zeyad | backend + web | `feat/P1-03-session-auth` | P1-01 (start with fakes) | ⬜ | — |
| P1-04 | Nginx final routing & limits (SAD Table 4.2), worker runtime (groups, retries, `XAUTOCLAIM`, DLQ after 5, timers, per-module pools, graceful stop), testcontainers integration harness, `make smoke` | Moaz | gateway + worker + tests | `feat/P1-04-gateway-worker-runtime` | P0-01, P0-02 | ⬜ | — |
| P1-05 | Mobile core: dio client + refresh interceptor, problem+json mapping, secure session store, login screen, JWT claims, real role guard, location service, WS client base (first-frame auth, reconnect) | David | mobile | `feat/P1-05-mobile-core` | P0-05 | ⬜ | — |

## Phase 2 — Identity & One-Time e-KYC (4 Dec) · FR-01, FR-02 · Gate G3
| ID | Task | Member | Layer | Branch | Depends on | Status | Report |
|---|---|---|---|---|---|---|---|
| P2-01 | Onboarding (OTP request/verify, sign-up), Address (**Nominatim** reverse geocode: 1 req/s bucket, Redis cache, 2 s timeout, 1 retry, breaker, fake), Profile, device tokens, Job Publisher | Shahd | backend | `feat/P2-01-onboarding-api` | P1 | ⬜ | — |
| P2-02 | KYC upload-URLs + submit + status; `worker.identity` `kyc.verify`: National ID number via OpenCV glyph pipeline + Arabic-Indic **digit classifier (ADR-014; 6/6 synthetic cards = acceptance)**, Tesseract only for name/address (best effort), face match (0.6), lazy `cv2` imports, HMAC duplicate check, AES-256-GCM vault, `UPLOAD_MISSING`, status + push | Moaz | backend + worker | `feat/P2-02-kyc-verify` | P1 | ⬜ | — |
| P2-03 | `worker.identity` `notify.outbound`: SMS providers (`console` / `android_gateway`), push (`log` / `fcm`), retry + breaker, OTP `XDEL`; SMS gateway contract test with `respx` mock | Youstina | worker | `feat/P2-03-notify-outbound` | P1 | ⬜ | — |
| P2-04 | Mobile onboarding A: sign-up, OTP, Uber-style address pin (`CpAddressPinPicker` on MapLibre), manual fields | David | mobile | `feat/P2-04-onboarding-account-address` | P1 | ⬜ | — |
| P2-05 | Mobile onboarding B: guided ID scan overlay, selfie + blink liveness, presigned uploads, KYC progress/polling, token refresh on VERIFIED | Zeyad | mobile | `feat/P2-05-onboarding-kyc-capture` | P1 | ⬜ | — |

## Phase 3 — Civic Reporting & 30 m Dedup (5 Dec) · FR-03, FR-04, FR-05 · Gate G4
| ID | Task | Member | Layer | Branch | Depends on | Status | Report |
|---|---|---|---|---|---|---|---|
| P3-01 | Civic Intake + Media controllers: categories (60 s cache), nearby, `POST /tickets` 202 + idempotency, receipts, upload-URLs, citizen ticket queries | Youstina | backend | `feat/P3-01-civic-intake-api` | P1 | ⬜ | — |
| P3-02 | `worker.civic` `civic.intake`: advisory lock, 30 m recheck, insert/merge, media link, `MEDIA_MISSING`, receipt update, notify; cross-boundary integration test | Shahd | worker + tests | `feat/P3-02-civic-intake-worker` | P1 | ⬜ | — |
| P3-03 | Mobile civic report: category, 1–3 photos, compression, presigned upload, pin + landmark, nearby → upvote prompt, submit + receipt, My tickets | David | mobile | `feat/P3-03-mobile-civic-report` | P1 | ⬜ | — |
| P3-04 | Web civic map (MapLibre) + ticket table + detail (presigned photo GET), filters | Moaz | web | `feat/P3-04-web-civic-map` | P1 | ⬜ | — |
| P3-05 | k6 QA 5.2 spike script (300/min + kill worker, 0 lost check) + dedup edge-case & concurrency tests (29 m/31 m, parallel duplicates) | Zeyad | tests | `feat/P3-05-civic-qa52-tests` | P1 | ⬜ | — |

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
| P6-06 | Small web task: admin **Crews & Crew members** screens (list, create, activate/deactivate, add/remove members) | Shahd | web | `feat/P6-06-web-crews-admin` | P5, P6-03 shell | ⬜ | — |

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
| HW | Android = primary daily/demo target; Moaz runs optional iOS check on a Mac (H-04, P7-06); all laptops 16 GB+ | ✅ Recorded |

## M3 design-change log (feeds the M3 "Design changes" section)
| Date | Change | Reason | ADR | Status |
|---|---|---|---|---|
| 2026-11-29 | FR-13 bridge as two outbound Twilio legs joined in a Conference | Twilio trial blocks `<Dial><Number>` | ADR-010 | **Superseded 2026-12-01** |
| 2026-12-01 | FR-13 as in-app WebRTC voice call; signalling over existing Emergency WebSockets; Twilio webhook removed | Twilio needs a card; unreliable in Egypt; zero-cost rule | ADR-011 | Accepted |
| 2026-12-01 | OTP SMS via SMS Gateway for Android; tiles OpenFreeMap + MapLibre; reverse geocoding public Nominatim | Mapbox/Twilio need a card; Firebase Phone Auth is Blaze-only | ADR-012 | Accepted |
| 2026-12-01 | No cloud VM or shared dev server; demo on a laptop; MinIO everywhere; optional Quick Tunnel | Azure for Students failed; all free VMs need a card; rubric only needs one command | ADR-013 | Accepted |
| 2026-12-04 | National ID number read by an OpenCV glyph pipeline + Arabic-Indic digit classifier; Tesseract kept only for name/address | P0-03 spike: Tesseract `ara` read 0/6 numbers while segmentation worked 6/6 | ADR-014 | Accepted |

## Blockers & risks (live)
| # | Blocker / risk | Owner | Mitigation | Status |
|---|---|---|---|---|
| 1 | ~~Twilio SMS filtering in Egypt~~ | Moaz | Twilio dropped (ADR-011/012) | Closed 2026-12-01 |
| 2 | ~~CV wheels on Python 3.15 (R-04)~~ | Youstina | P0-03: builds and runs on 3.15 | Closed 2026-12-04 |
| 3 | Laptop RAM (full stack + emulator) | All | All laptops 16 GB+; give Docker 8 GB | Resolved |
| 4 | M4 (ATAM) due same day | Architect | M4 drafted in Claude Project 5–8 Dec in parallel | Open |
| 5 | ~~Private-repo rulesets need GitHub Pro~~ | Moaz | Repo made public; rulesets active | Closed 2026-12-01 |
| 6 | Live OTP depends on one Android phone with SMS credit (R-M3-6) | Moaz | `console` provider everywhere else; phone charged and on Wi-Fi for the demo; screenshot evidence | Open |
| 7 | WebRTC through strict mobile NAT (R-M3-7) | Shahd / David / Youstina | Demo devices on same Wi-Fi/hotspot; optional TURN via `WEBRTC_ICE_SERVERS`; `fake` provider in CI | Open |
| 8 | Single demo laptop (R-M3-8) | Moaz | Second member (Shahd) rehearses full demo on her laptop by 8 Dec | Open |
| 10 | Exposed credentials: SMS gateway password (pasted log) and FCM private key `a127adca…` (uploaded file) | Moaz | Delete key `a127adca…` in Google Cloud IAM → Service accounts → Keys; generate a new one in Firebase; regenerate SMS gateway password; re-share offline | Open |
| 9 | **Schedule:** Phase 0 closed 4 Dec evening; 7 phases (P1–P7) remain for 5–9 Dec with phases strictly sequential → needs **≈ 1.5 phases per day**, not 1 | All | Issue each phase's prompts the moment its gate passes; short reports, fast verification; architect proposes a compressed calendar with the Phase 1 prompts (team decides) | Open — decision needed at G1 |
| 11 | National ID OCR accuracy on real cards (R-07, ADR-014) | Moaz (P2-02) | Digit classifier + structure check; reject as `ID_UNREADABLE` rather than store a wrong number; retake flow; first-try rate measured in P7-03 | Open |
| 12 | Path-filtered required checks (`backend`, `web`, `mobile`, `tokens`) never report on PRs outside their paths → merge blocked if marked required | Moaz | Required checks on `dev`/`main` = `agent-docs` + `protected-docs` only; path-filtered jobs stay informational | Open — set in GitHub at G1 |

## Doc sync protocol (D-M3-16) — how the protected docs stay current without merge conflicts
1. **Coding agents never edit** `CLAUDE.md`, `AGENTS.md`, `docs/project/*`, `docs/adr/*`, `docs/m3/progress_implementation.md`, `docs/m3/M3_*.md`, `docs/m3/tasks/*`, `docs/design/*`, `frontend/design-tokens/design-tokens.json` (CLAUDE.md rule 3). They write proposals in their report §9; the report file itself lives in `docs/m3/reports/` and is allowed. The `protected-docs` CI job fails any non-`docs/*` branch that touches a protected path.
2. **One writer per gate.** After the last task PR of a phase is merged, the architect prepares **one** `docs/PN-wrapup-…` PR (this tracker, `architecture.md`, `CLAUDE.md` + `AGENTS.md`, Design System/tokens, ADRs). Moaz or Shahd opens it, the other approves, squash-merge.
3. **Order at every boundary:** last task PR merged → wrap-up docs PR merged → gate check on `dev` (2 laptops) → tag `m3-phase-N` on the merge to `main` → next phase prompts (`docs/m3/tasks/P(N+1)-0X.md`, added in the same wrap-up PR or a second `docs/` PR) → agents branch from the **updated** `dev`. Nobody branches for the next phase before the wrap-up PR is merged, so no feature branch ever carries an old copy of a protected doc.
4. **Inside a phase,** status moves (🟦 → 🟪 → ✅) are kept in chat by the architect and written in the wrap-up PR, not one commit per task — that is what keeps `dev` free of doc conflicts while five branches are open.
5. The Claude Project knowledge copies (`architecture.md`, `claude/progress_implementation.md`, `CLAUDE.md`, `claude/DESIGN_SYSTEM.md`, `claude/design-tokens.json`, ADRs) are refreshed by the architect from the same wrap-up PR, so chat and repo never drift.
