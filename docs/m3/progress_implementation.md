# CityPulse — Milestone 3 Implementation Tracker

> **Repo path:** `docs/m3/progress_implementation.md` · Separate from `docs/project/progress.md` (which tracks M1/M2/M4 documents).
> **Updated only by the orchestrator** (Moaz, after the architect verifies a report) on `dev` — never by coding agents, never on feature branches (prevents merge conflicts).
> **Deadline:** M3 + M4 due **Wed 9 Dec 2026**. Target: code freeze **Tue 8 Dec 18:00**.
> Last update: 2026-11-29 (11:34) — **Gate G0 passed.** D-M3-1..8 confirmed. Now on **Human Setup H-01..H-05** (guide: `docs/m3/M3_Human_Setup_Guide.md`). Phase 0 prompts are issued only after the team posts H-01..H-05 check outputs.

## Status legend
`⬜ Not started` · `🟦 Prompt issued` · `🟨 In progress` · `🟪 Report submitted (awaiting architect review)` · `🟥 Changes requested` · `✅ Verified & merged to dev` · `⛔ Blocked`

## Team, reviewers & M3 contribution model (D-M3-1, confirmed 2026-11-29)
- **PR review & merge:** **Moaz and Shahd** review and merge every PR into `dev` and `main` (CODEOWNERS = `@moaz @shahd` for `*`), after the architect has verified the task's `<TASK_ID>_REPORT.md`. A PR authored by Moaz is approved by Shahd and vice versa.
- **M3 Contribution Table is independent of M1/M2.** In M3 every member works across backend, frontend and tests; Moaz and Shahd additionally carry the heavier infrastructure setup. The M3 PDF contribution table is generated from this tracker (task IDs per member).

| Member | Role in M3 | GitHub user | Git email verified? | Hardware |
|---|---|---|---|---|
| Moaz Wael | Full-stack + infra lead (compose, gateway, CI, shared VM, accounts) · PR reviewer/merger | `@TBD` | ⬜ | 16 GB+ · **Mac access (brother's) → optional iOS build check** |
| Shahd Osama | Full-stack + infra (common, migrations, worker runtime, archive/Twilio) · PR reviewer/merger | `@TBD` | ⬜ | 16 GB+ |
| Youstina Mamdouh | Full-stack (backend, worker, mobile, web, tests) | `@TBD` | ⬜ | 16 GB+ |
| Zeyad Mohamed | Full-stack (backend, web, mobile, tests) | `@TBD` | ⬜ | 16 GB+ |
| David Atif | Full-stack (mobile, web, backend, tests) | `@TBD` | ⬜ | 16 GB+ |

## Phase gates
| Gate | Condition to pass | Status |
|---|---|---|
| **G0** | Team confirms kickoff plan + open decisions D-M3-1..8 | ✅ 2026-11-29 |
| **GH** | Human setup H-01..H-05 done and check outputs verified by architect | ⬜ |
| **G1** | Phase 0 merged; `docker compose up` brings all containers healthy on 5 laptops; emulator runs app shell | ⬜ |
| **G2** | Phase 1 merged; login works mobile + web against local stack; worker consumes a test stream | ⬜ |
| **G3** | Phase 2 merged; full e-KYC onboarding demo (FR-01, FR-02) | ⬜ |
| **G4** | Phase 3 merged; civic report + 30 m dedup demo (FR-03..05) | ⬜ |
| **G5** | Phase 4 merged; SOS + live tracking + dispatcher console + call (FR-06..08, FR-13) | ⬜ |
| **G6** | Phase 5 merged; repair → proof → confirm/dispute loop (FR-09..12) | ⬜ |
| **G7** | Phase 6 merged; analytics + admin config (FR-14, QA 5.5 ready); contract & security tests green | ⬜ |
| **G8** | Phase 7: QA evidence for ≥ 2 scenarios (target 5), README, conformance table, ADRs, tag `m3-submission` | ⬜ |

---

## Human setup tasks (no AI agent)
| ID | Task | Owner | Due | Status |
|---|---|---|---|---|
| H-01 | GitHub: initial commit, `dev` branch, rulesets on `main`+`dev`, CODEOWNERS (Moaz + Shahd), PR template, merge settings, labels, Actions on, 4 collaborators | Moaz | 29 Nov | ⬜ |
| H-02 | Accounts: Twilio trial (Egyptian sign-up, verify all 5 phones, geo permissions), Mapbox (client token + server geocoding token), Firebase project + Android app + service account, Azure VM for shared dev (Docker, 5 SSH keys); secrets shared via expiring encrypted links | Moaz | 30 Nov | ⬜ |
| H-03 | Copy docs into repo via PR `docs/H-03-project-docs`: `docs/project/*`, `SAD.md` (7 refined M2 files concatenated), `docs/diagrams/*`, ADR-010, templates, design system, tokens + generated files, `CLAUDE.md` + `AGENTS.md`, `.cursor/rules` | Shahd | 29 Nov | ⬜ |
| H-04 | Each member: run `check_env` script + Flutter/emulator checklist; post output. **Moaz also: optional iOS simulator check on the Mac** | All | 30 Nov | ⬜ |
| H-05 | Install agent skills + MCP servers (project scope, committed) via PR `chore/H-05-agent-skills`; each member verifies in their own agent | Zeyad (+ all verify) | 30 Nov | ⬜ |

---

## Phase 0 — Foundations & Environment (29–30 Nov) · Gate G1
| ID | Task | Member | Layer | Branch | Depends on | Status | Report |
|---|---|---|---|---|---|---|---|
| P0-01 | Compose stack + infra init (Postgres roles/DBs/extensions/schemas, Redis conf, MinIO init, Nginx skeleton + problem+json errors + WS upgrade), Makefile, key scripts, `.env.example`, `.gitattributes`, dev override | Moaz | infra | `feat/P0-01-compose-infra` | H-01 | ⬜ | — |
| P0-02 | uv workspace, `citypulse_common`, 4 service skeletons (layers, `/healthz`, OpenAPI path, problem handlers), Dockerfiles, `.importlinter`, ruff/mypy/pytest, backend CI | Shahd | backend | `feat/P0-02-backend-skeleton` | H-01 | ⬜ | — |
| P0-03 | Python 3.15 CV spike (tesseract eng+ara, OpenCV, dlib/face_recognition) → decision 3.15 vs 3.14; final worker Dockerfile; OCR + face-match proof script | Youstina | worker | `feat/P0-03-cv-spike` | H-01 | ⬜ | — |
| P0-04 | React app scaffold (structure, Tailwind v4 + tokens.css, fonts, base `Cp*` components, theme switch, ESLint boundaries, Vitest, web CI) | Zeyad | web | `feat/P0-04-web-scaffold` | H-03 | ⬜ | — |
| P0-05 | Flutter app scaffold (structure, flavors/env, theme from `tokens.g.dart`, base `Cp*` widgets, go_router shell, l10n, layer check, mobile CI) | David | mobile | `feat/P0-05-mobile-scaffold` | H-03 | ⬜ | — |

## Phase 1 — Platform Core (1 Dec) · Gate G2
| ID | Task | Member | Layer | Branch | Depends on | Status | Report |
|---|---|---|---|---|---|---|---|
| P1-01 | Alembic setup + full migrations: `identity_db` (Table 3.13) and `emergency` schema (Table 3.15); `migrate-*` compose jobs | Shahd | db | `feat/P1-01-migrations-identity-emergency` | P0-01, P0-02 | ⬜ | — |
| P1-02 | Alembic + full migrations: `civic` schema (Table 3.14, GiST, partial uniques, MVs); deterministic seed (departments, 5 categories, zones, crews) from `infra/seed/seed_manifest.json` | Youstina | db | `feat/P1-02-migrations-civic-seed` | P0-01, P0-02 | ⬜ | — |
| P1-03 | Identity **Session** controller (login, refresh rotation, logout, JWKS, RS256 token issuer), staff/demo user CLI from seed manifest; web login + session + `RequireRole` + console shell | Zeyad | backend + web | `feat/P1-03-session-auth` | P1-01 (start coding with fakes, integrate after merge) | ⬜ | — |
| P1-04 | Nginx final routing & limits (SAD Table 4.2), worker runtime (groups, retries, `XAUTOCLAIM`, DLQ after 5, timers, per-module pools, graceful stop), testcontainers integration harness, `make smoke` | Moaz | gateway + worker + tests | `feat/P1-04-gateway-worker-runtime` | P0-01, P0-02 | ⬜ | — |
| P1-05 | Mobile core: dio client + refresh interceptor, problem+json mapping, secure session store, login screen, JWT claims, real role guard, location service, WS client base (first-frame auth, reconnect) | David | mobile | `feat/P1-05-mobile-core` | P0-05 | ⬜ | — |

## Phase 2 — Identity & One-Time e-KYC (2 Dec) · FR-01, FR-02 · Gate G3
| ID | Task | Member | Layer | Branch | Depends on | Status | Report |
|---|---|---|---|---|---|---|---|
| P2-01 | Onboarding (OTP request/verify, sign-up), Address (Mapbox reverse geocode, 2 s timeout, 1 retry, breaker, fake), Profile, device tokens, Job Publisher | Shahd | backend | `feat/P2-01-onboarding-api` | P1 | ⬜ | — |
| P2-02 | KYC upload-URLs + submit + status; `worker.identity` `kyc.verify`: OCR, face match, HMAC duplicate check, AES-256-GCM vault, `UPLOAD_MISSING`, status + push | Moaz | backend + worker | `feat/P2-02-kyc-verify` | P1 | ⬜ | — |
| P2-03 | `worker.identity` `notify.outbound`: SMS providers (console/twilio), push (log/fcm), retry + breaker, OTP `XDEL`; Twilio test-credential contract test | Youstina | worker | `feat/P2-03-notify-outbound` | P1 | ⬜ | — |
| P2-04 | Mobile onboarding A: sign-up, OTP, Uber-style address pin (`CpAddressPinPicker`), manual fields | David | mobile | `feat/P2-04-onboarding-account-address` | P1 | ⬜ | — |
| P2-05 | Mobile onboarding B: guided ID scan overlay, selfie + blink liveness, presigned uploads, KYC progress/polling, token refresh on VERIFIED | Zeyad | mobile | `feat/P2-05-onboarding-kyc-capture` | P1 | ⬜ | — |

## Phase 3 — Civic Reporting & 30 m Dedup (3 Dec) · FR-03, FR-04, FR-05 · Gate G4
| ID | Task | Member | Layer | Branch | Depends on | Status | Report |
|---|---|---|---|---|---|---|---|
| P3-01 | Civic Intake + Media controllers: categories (60 s cache), nearby, `POST /tickets` 202 + idempotency, receipts, upload-URLs, citizen ticket queries | Youstina | backend | `feat/P3-01-civic-intake-api` | P1 | ⬜ | — |
| P3-02 | `worker.civic` `civic.intake`: advisory lock, 30 m recheck, insert/merge, media link, `MEDIA_MISSING`, receipt update, notify; cross-boundary integration test | Shahd | worker + tests | `feat/P3-02-civic-intake-worker` | P1 | ⬜ | — |
| P3-03 | Mobile civic report: category, 1–3 photos, compression, presigned upload, pin + landmark, nearby → upvote prompt, submit + receipt, My tickets | David | mobile | `feat/P3-03-mobile-civic-report` | P1 | ⬜ | — |
| P3-04 | Web civic map + ticket table + detail (presigned photo GET), filters | Moaz | web | `feat/P3-04-web-civic-map` | P1 | ⬜ | — |
| P3-05 | k6 QA 5.2 spike script (300/min + kill worker, 0 lost check) + dedup edge-case & concurrency tests (29 m/31 m, parallel duplicates) | Zeyad | tests | `feat/P3-05-civic-qa52-tests` | P1 | ⬜ | — |

## Phase 4 — Emergency SOS, Live Tracking, Call (4–5 Dec) · FR-06, FR-07, FR-08, FR-13 · Gate G5
| ID | Task | Member | Layer | Branch | Depends on | Status | Report |
|---|---|---|---|---|---|---|---|
| P4-01 | SOS intake (one `MULTI/EXEC`, idempotency, < 10 KB), lifecycle endpoints + state machine, active/history reads, panic-audio URL + attach, Realtime Gateway | Moaz | backend | `feat/P4-01-sos-lifecycle` | P1 | ⬜ | — |
| P4-02 | WebSockets: `/track` (3 s, `gps_batch`, acks, status frames, `4000` close) and `/console` Feed Hub (`alert.new/updated` + `seq`, `position`, `signal.lost` 5 s sweep, `call.updated`), first-frame auth | Zeyad | backend | `feat/P4-02-emergency-websockets` | P1 | ⬜ | — |
| P4-03 | `worker.emergency` archive consumer (snapshot upsert + `seq`, history, calls, tracks LineString) + 90-day purge; **Call** controller with Twilio conference bridge + fake provider + signed status callback | Shahd | worker + backend | `feat/P4-03-archive-call` | P1 | ⬜ | — |
| P4-04 | Web dispatcher live console (dark): live map, alert queue, detail drawer, lifecycle actions, call button, signal-lost, new-alert sound | David | web | `feat/P4-04-dispatcher-console` | P1 | ⬜ | — |
| P4-05 | Mobile SOS: panic hold, branches + sub-options, foreground GPS 3 s over WS, reconnect + `gps_batch`, status screen, cancel, 10 s audio, `503` direct-dial (122/123/180) | Youstina | mobile | `feat/P4-05-mobile-sos` | P1 | ⬜ | — |

## Phase 5 — Repair, Proof & Feedback Loop (5–6 Dec) · FR-09..FR-12 · Gate G6
| ID | Task | Member | Layer | Branch | Depends on | Status | Report |
|---|---|---|---|---|---|---|---|
| P5-01 | Civic **Workflow**: triage, reject, assignments, `work-orders/mine` (proximity), status transitions, history, 409 rules | Zeyad | backend | `feat/P5-01-civic-workflow` | P3 | ⬜ | — |
| P5-02 | Civic **Feedback**: completion (50 m, < 10 min), confirmation + 2-axis rating, disputes + manager decision; worker timers `CLOSED_AUTO` 72 h + MV refresh 5 min; notifications | Youstina | backend + worker | `feat/P5-02-civic-feedback` | P3 | ⬜ | — |
| P5-03 | Mobile crew: work orders by proximity, status actions, in-app completion camera (no gallery, mock-location guard), geofence error UX | Moaz | mobile | `feat/P5-03-mobile-crew` | P3 | ⬜ | — |
| P5-04 | Mobile citizen feedback: push deep link, before/after, confirm + rating, dispute with fresh photo | Shahd | mobile | `feat/P5-04-mobile-feedback` | P3 | ⬜ | — |
| P5-05 | Web triage & assignment UI + disputes review UI | David | web | `feat/P5-05-web-triage-disputes` | P3 | ⬜ | — |

## Phase 6 — Admin, Analytics & Hardening (7 Dec) · FR-14, QA 5.3, QA 5.5 · Gate G7
| ID | Task | Member | Layer | Branch | Depends on | Status | Report |
|---|---|---|---|---|---|---|---|
| P6-01 | Admin config CRUD (departments, categories, zones, crews, members) + analytics endpoints (heatmap GeoJSON, response-times, crew-ratings) | David | backend | `feat/P6-01-admin-analytics-api` | P5 | ⬜ | — |
| P6-02 | Web manager analytics: heatmap layer, response-time charts, crew ratings, KPI tiles, filters | Zeyad | web | `feat/P6-02-web-analytics` | P5 | ⬜ | — |
| P6-03 | Web admin configuration shell + Departments, Categories, Zones (polygon drawing) screens | Youstina | web | `feat/P6-03-web-admin-config` | P5 | ⬜ | — |
| P6-04 | OpenAPI export + contract tests vs SAD Tables 4.3–4.5; QA 5.3 security tests (401/403, bucket 403, no PII in logs/dumps); problem+json conformance incl. Nginx | Moaz | tests | `feat/P6-04-contract-security-tests` | P5 | ⬜ | — |
| P6-05 | Cross-service integration suite (≥ 3 flows), DLQ inspect/replay CLI, worker kill/restart recovery test | Shahd | tests + worker | `feat/P6-05-integration-resilience` | P5 | ⬜ | — |
| P6-06 | Small web task: admin **Crews & Crew members** screens (list, create, activate/deactivate, add/remove members) — split from P6-03 so Shahd touches Web | Shahd | web | `feat/P6-06-web-crews-admin` | P5, P6-03 shell | ⬜ | — |

## Phase 7 — QA Evidence, Release & Docs (8 Dec; 9 Dec buffer + submit) · Gate G8
| ID | Task | Member | Layer | Branch | Depends on | Status | Report |
|---|---|---|---|---|---|---|---|
| P7-01 | k6 QA 5.1 (SOS receipt < 500 ms; console alert < 1 s via WS timing) + demo VM deploy (HTTPS, Supabase Storage, live Twilio trial) + clean-clone `docker compose up` test | Moaz | tests + infra | `feat/P7-01-qa51-deploy` | P6 | ⬜ | — |
| P7-02 | Run QA 5.2 spike + fault injection; collect results, graphs, interpretation | Shahd | tests | `feat/P7-02-qa52-evidence` | P6 | ⬜ | — |
| P7-03 | QA 5.5 timed modifiability (add "Park Maintenance" department under load, 0 restarts) + QA 5.4 usability timing protocol | Youstina | tests | `feat/P7-03-qa55-qa54` | P6 | ⬜ | — |
| P7-04 | Playwright web E2E smoke + demo script | Zeyad | tests + web | `feat/P7-04-web-e2e` | P6 | ⬜ | — |
| P7-05 | Flutter `integration_test` flows (onboarding, civic, SOS) + README (architect-drafted) + conformance table + ADR-010+ files | David | tests + docs | `feat/P7-05-mobile-e2e-docs` | P6 | ⬜ | — |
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

## Decisions confirmed at G0 (2026-11-29)
| ID | Decision | Status |
|---|---|---|
| D-M3-1 | **Moaz + Shahd review and merge all PRs** (CODEOWNERS), after architect verification of the report. M3 contribution table is independent of M1/M2; everyone works across all layers; Moaz + Shahd also carry heavier infra. Shahd gets a small web task (P6-06) | ✅ Confirmed (amended) |
| D-M3-2 | Local stack by default + one shared dev VM deployed from `dev`; no laptop connects its services to shared DB/Redis | ✅ Confirmed |
| D-M3-3 | Staff accounts (DISPATCHER, MANAGER, WORKER) via seed + identity admin CLI; no staff sign-up endpoint | ✅ Confirmed |
| D-M3-4 | FR-13 = two-leg Twilio Conference bridge → **ADR-010 Accepted** | ✅ Confirmed |
| D-M3-5 | Mapbox for tiles (mobile `flutter_map`, web `react-map-gl`) + reverse geocoding (server uses its own unrestricted public token, kept server-side) | ✅ Confirmed |
| D-M3-6 | Squash-merge feature → `dev`; merge-commit `dev` → `main` per gate, tag `m3-phase-N` | ✅ Confirmed |
| D-M3-7 | Web: Vite + React Router + TanStack Query + Zustand + Tailwind v4 + Radix | ✅ Confirmed |
| D-M3-8 | Python 3.15 vs 3.14 for identity + worker decided by P0-03 spike | ✅ Confirmed (decided in P0-03) |
| HW | Android = primary daily/demo target; Moaz runs optional iOS check on a Mac (H-04, P7-06); all laptops 16 GB+ | ✅ Recorded |

## M3 design-change log (feeds ADR-010+ and the M3 "Design changes" section)
| Date | Change | Reason | ADR | Status |
|---|---|---|---|---|
| 2026-11-29 | FR-13 bridge implemented as two outbound call legs joined in a Twilio Conference | Twilio trial blocks `<Dial><Number>`; conference also works after upgrade | ADR-010 | **Accepted 2026-11-29** |

## Blockers & risks (live)
| # | Blocker / risk | Owner | Mitigation | Status |
|---|---|---|---|---|
| 1 | Egyptian carriers filter SMS from unregistered sender IDs; trial = 100 SMS, 5 verified numbers | Moaz | `SMS_PROVIDER=console` for all dev; live SMS only in demo; demo fallback documented | Open |
| 2 | CV wheels on Python 3.15 (R-04) | Youstina | P0-03 spike, 3.14 fallback | Open |
| 3 | Laptop RAM (full stack + emulator) | All | All laptops 16 GB+; give Docker 8 GB | Resolved |
| 5 | Private-repo rulesets need GitHub Pro/Team (Free = public repos only) | Moaz | Student Developer Pack (free Pro) or GitHub Education org, or public repo | Open (H-01) |
| 4 | M4 (ATAM) due same day | Architect | M4 drafted in Claude Project 5–8 Dec in parallel | Open |
