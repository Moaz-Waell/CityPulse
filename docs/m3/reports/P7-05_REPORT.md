# P7-05 — Completion Report

| Field | Value |
|---|---|
| Task | P7-05 — Flutter integration tests, README, conformance table, diagram refresh, clean clone |
| Member | Shahd Osama (`shahd-soud`) |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `feat/P7-05-mobile-e2e-docs` @ `e7eba14` (CI below; the commit adding this line changes only this report) |
| PR | https://github.com/Moaz-Waell/CityPulse/pull/79 |
| Rebased on `origin/dev` at | `4a5dc3f` (contains P7-01..P7-04, P7-07, P7-08) |
| Overall status | ⚠️ Complete with open issues (§6); PR CI green |

## 1. Summary
- **Mobile:**
  - Three Flutter `integration_test` flows run the real app on `citypulse_pixel`. Civic report (Sara, live stack) passed 3/3 (submit → `ACCEPTED` median 1.30 s). SOS (Ali, live stack) passed 3/3 (`POST /sos` → `201` median 311 ms). Onboarding (in-process fakes) passed 3/3 at `d6ebcc7`, after one failed run at `6e47466` caused by a timing bug in the test; it is reported, not hidden.
  - Two polish fixes: the KYC toast now reacts to KYC pushes only (R4), and the OTP screen shows "You can resend at 14:32" in `en` and `ar` (R5, Arabic-Indic digits as in the rest of the app).
- **Diagrams:** L1, L2, L3 emergency, L3 identity, deployment and the e-KYC and SOS sequences now match ADR-011..014 and the laptop host. The three ERDs match the 6 Alembic revisions. Every PNG was re-rendered under its existing name and looked at: 0 crossing arrows, 0 overlapping labels.
- **Docs:**
  - Root `README.md` (13 sections), `docs/m3/CONFORMANCE.md` and `tests/conformance/check_conformance.py`. The check covers 137 paths, all 9 contracts, and every element of SAD Tables 3.2 and 3.4–3.6.
  - Evidence index `docs/m3/qa/README.md`. The QA 5.4 and QA 5.5 labels are copied exactly ("NOT MEASURED WITH USERS", "automated API walkthrough, n = 8 (not a usability study)", "automated console run (Playwright)", "Human operator time NOT MEASURED").
- **Clean clone (R11):**
  - From the README alone: clone → healthy in 0:57 (cached build), smoke green; Dina and Mona signed in on the console, Sara on the app; `make e2e` 4/4; `make security` 13 passed, 2 skipped (no demo card).
  - The rehearsal found three README errors, all fixed in this branch.
  - A first attempt ran on the main stack's volumes because `compose.yaml` pins the project name. It was stopped at once and nothing was lost (§5 #6).
- **ADR check (R12):** table in §9. All ADR files exist with the right status. Five register or doc updates are proposed for the wrap-up; `docs/adr/` was not edited.

## 2. Files created / edited
| Path | Action | What changed |
|---|---|---|
| `frontend/mobile/lib/features/onboarding/kyc/presentation/screens/kyc_status_screen.dart` | edited | R4: toast only when `event.isKyc` (was: everything except `isReport`, so a `TICKET_*` push showed "Your identity check needs attention") |
| `frontend/mobile/lib/features/auth/presentation/widgets/otp_step_view.dart` | edited | R5: "You can resend at HH:mm" under the resend button while the countdown runs; time fixed when the countdown starts; `DateFormat.Hm(<locale>)` as the SOS timeline; optional `now` clock |
| `frontend/mobile/lib/core/l10n/app_en.arb`, `app_ar.arb` | edited | R5: `otpResendAt` appended at the end |
| `frontend/mobile/test/features/onboarding/kyc/presentation/kyc_status_push_toast_test.dart` | created | R4: 9 non-KYC templates → no toast; `KYC_VERIFIED` / `KYC_REJECTED` → toast; opened push → no toast |
| `frontend/mobile/test/features/onboarding/kyc/kyc_test_app.dart` | edited | `extraOverrides` (test helper) |
| `frontend/mobile/test/features/auth/presentation/otp_resend_time_test.dart` | created | R5: en `14:32`, ar `١٤:٣٢` + RTL, fixed during the countdown, gone at 0, `Retry-After` restart, no cooldown |
| `frontend/mobile/pubspec.yaml`, `pubspec.lock` | edited | `integration_test: {sdk: flutter}` in `dev_dependencies` only |
| `frontend/mobile/integration_test/civic_report_flow_test.dart`, `sos_flow_test.dart`, `onboarding_flow_test.dart` | created | R1, R2, R3 |
| `frontend/mobile/integration_test/support/live_stack.dart` | created | App start with overrides, `pumpUntil` (prints the texts on screen on timeout), `LiveApi` (free point, `clear_active_alert`), `FixedLocationService`, `FixturePhotoCamera`, screenshot via the log |
| `frontend/mobile/integration_test/support/report_photo_fixture.dart`, `make_fixture.py` | created | Synthetic road picture (drawn, seeded; no person, card or place) and its generator |
| `frontend/mobile/integration_test/support/grant_permissions.sh`, `run_flows.sh`, `collect_run.py`, `extract_screenshots.py` | created | Permission grant after install, counted runs, evidence JSON, PNG from the log |
| `frontend/mobile/README.md` | edited | "Integration tests" section incl. both helpers |
| `docs/m3/qa/mobile-e2e/**` | created | `results.md`, 12 run JSONs (every run), `runs.csv`, `plot_mobile_e2e.py`, `graphs/mobile-e2e-timings.png`, 3 screenshots |
| `docs/diagrams/c4-level1-context.mmd`, `c4-level2-container.mmd`, `c4-level3-emergency.mmd`, `c4-level3-identity.mmd`, `deployment.mmd` | edited | R8 |
| `docs/diagrams/seq-ekyc-onboarding.puml`, `seq-sos-live-tracking.puml` | edited | R8 (+ removed `skinparam ParticipantPadding`, which PlantUML 1.2026.10 now prints as a warning box) |
| `docs/diagrams/data-erd-identity.puml`, `data-erd-civic.puml`, `data-erd-emergency.puml` | edited | R9 (differences in §2.1) |
| `docs/diagrams/png/*.png` (10 files, existing names) | re-rendered | §2.2 |
| `README.md` | created | R6, plus the clean-clone fixes |
| `docs/m3/CONFORMANCE.md`, `tests/conformance/check_conformance.py` | created | R7 |
| `docs/m3/qa/README.md` | created | R10 |
| `docs/m3/qa/clean-clone/results.md` | edited | My row, the M4 line, a P7-05 section (Moaz's row and text unchanged) |
| `docs/m3/reports/P7-05_REPORT.md` | created | This report |

### 2.1 ERD differences fixed (R9; compared column by column with `0001_*` and `0002_*` of each service)
| ERD | Was | Now (as in the migration) |
|---|---|---|
| identity | `users.phone_number`, `otp_attempts.phone_number` `VARCHAR(20)` | `TEXT` |
| identity | `kyc_records.national_id_hmac` `<<UK>>` | partial unique among `VERIFIED` rows (`UKV`); `kyc_records.user_id` has the same partial unique index, not shown before |
| identity, civic, emergency | `audit_log` (and `ticket_status_history`, `emergency_status_history`) plain | marked insert-only (revision `0002`: runtime login cannot `UPDATE`/`DELETE`) |
| civic | `tickets.severity` no default | `= 'MEDIUM'` (architecture §14) |
| civic | `work_orders.ticket_id` FK only | + partial unique among `ACTIVE` rows (`UKA`, one active work order per ticket) |
| civic | `ratings.speed_rating`, `quality_rating` | `CHECK 1–5` shown |
| emergency | `reporter_phone VARCHAR(20) NOT NULL` | `TEXT`, nullable (set to NULL 90 days after closure) |
| emergency | no `reporter_kyc_status` | `reporter_kyc_status : kyc_status NOT NULL` (D6-3, architecture §5.3) |
| emergency | `priority SMALLINT` | `emergency_priority` enum (P1–P3) |
| emergency | no `last_event_seq` | `emergencies.last_event_seq`, `emergency_calls.last_event_seq` `INT NOT NULL` |
| emergency | `emergency_status_history` without `source_event_id` | `source_event_id TEXT UNIQUE` |
| emergency | `initial_location` without index mark | `<<GiST>>` |
| emergency | `twilio_call_sid VARCHAR(40) UK` | `TEXT UK`, noted "NULL since ADR-011" (the column keeps its migration name; `adapters/models.py`: "stays NULL in M3") |

No Phase 6 table or column exists (both later revisions are the `0002_*_insert_only` grants).

### 2.2 Diagrams: before / after and layout check (rendered with mermaid-cli 12.2.0 `-s 3 -b white` and PlantUML 1.2026.10 in Docker; each PNG opened at full size)
| PNG (existing name) | Before (M2) | After | Crossings / overlaps |
|---|---|---|---|
| `System context view (C4 Level 1).png` | Maps & Geocoding (Mapbox or Google), Twilio (SMS + voice), FCM | OpenFreeMap, Nominatim, SMS Gateway for Android, FCM; dispatcher calls citizens in-app | 0 / 0 |
| `Container view (C4 Level 2).png` | Web "Mapbox GL JS"; Twilio, Maps; emergency → Twilio | Web "MapLibre GL"; OpenFreeMap (clients), Nominatim (identity), SMS gateway (worker), FCM; in-app call console → app `[WebRTC; signalling over the emergency WSS]` | 0 / 0 (M2 had 1 hop). Clients now stacked, call arrow upward |
| `C4 level3 emergency.png` | Twilio system; Call Controller "Twilio SDK" | No external system; Call Controller "POST /{id}/call, call state, relays call.* frames"; both WebSocket hubs pass `call.*` frames to it; it publishes relayed frames via the Realtime Gateway | 0 / 0; two lines enter the Realtime Gateway 18 px apart, nested |
| `C4 level3 identity.png` | Maps & Geocoding (Mapbox or Google) | Nominatim; Geocoding Client with fake provider note; worker: ID number by digit classifier (ADR-014), Tesseract for name/address | 0 / 0 |
| `deployment.png` | "one Linux VM", Supabase Storage, Twilio, Mapbox/Google | Presenter laptop (Windows 11, Docker Desktop), all compose services, one-shot jobs as a group, MinIO, optional `cloudflared` tunnel, phones on Wi-Fi / adb reverse, WebRTC peer to peer, externals per ADR-012 + STUN | 0 / 0 |
| `seq-ekyc-onboarding.png` | Twilio SMS / FCM; Maps API; "OCR" | SMS Gateway for Android and FCM lifelines; Nominatim; step 46 digit classifier (ADR-014), step 47 Tesseract name/address | 0 overlaps |
| `seq-sos-live-tracking.png` | FR-13 via Twilio Voice + signed webhook | FR-13 in-app: `POST /call` → `202 {call_id, status, ice_servers}`, `call.incoming`, offer/answer/ICE relayed via hubs + Call Controller + Pub/Sub, peer-to-peer audio, `call.connected`/`call.hangup`, `CALL_REQUESTED`/`CALL_STATUS` | 0 overlaps |
| `Data erd identity.png`, `Data erd civic.png`, `Data erd emergency.png` | §2.1 | §2.1 | 0 / 0 |

`grep -nE 'Twilio|Mapbox|Google Maps|Azure|Linux VM' docs/diagrams/*.mmd docs/diagrams/*.puml` → nothing. The lowercase column name `twilio_call_sid` remains in the emergency ERD because it is the migration's name.

### Out-of-scope edits
| Path | Why it was necessary |
|---|---|
| none committed | Three files outside the fence were changed **temporarily** to capture real violation messages for CONFORMANCE.md §4 (`civic/api/media.py` + `import sqlalchemy`; `frontend/web/src/features/admin-config/index.ts` + a feature import; `frontend/mobile/lib/features/auth/domain/digits.dart` + `import dio`). Each was reverted at once; `git status` was clean after each |

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ | §4: format 0 changed, build_runner OK, analyze "No issues found!", 1056 tests passed, `check_layers: OK (35 domain files)` |
| AC2 | ✅ | `docs/m3/qa/mobile-e2e/results.md`: civic 3/3 and SOS 3/3 at `6e47466`, onboarding 3/3 at `d6ebcc7` (1 earlier failed run kept and explained); 3 screenshots |
| AC3 | ✅ | `conformance: OK (137 paths, 9 import-linter contracts, SAD Tables 3.2/3.4-3.6 covered)`; negative test: a wrong path and a wrong contract each give one line and exit 1 |
| AC4 | ✅ | 7 diagrams + 3 ERDs re-rendered into existing names; grep returns nothing; per-file check in §2.2 |
| AC5 | ✅ | 13 sections; link check: 36 + 19 + 6 links OK (only `http://localhost:8080` fails while the stack is down); command runs in §4 |
| AC6 | ✅ | §4b + `docs/m3/qa/clean-clone/results.md` (0:57 cached, smoke, Dina, Mona, Sara, `make e2e` 4/4) |
| AC7 | ✅ | §9 |
| AC8 | ✅ | `CLEAN` |
| AC9 | ✅ | PR #79: `mobile` ✅ · `agent-docs` ✅ · `protected-docs` ✅ · `no-ai-attribution` ✅ (§4); report written |

## 4. Verification commands — real results
```text
# AC1 (frontend/mobile, branch head ce38d30; dart format on tracked + new files = what CI sees before codegen)
dart format --set-exit-if-changed <tracked + new .dart>       exit 0, 0 changed
dart run build_runner build --delete-conflicting-outputs      Built with build_runner/aot; OK
flutter analyze                                               No issues found!
flutter test --exclude-tags golden                            01:16 +1056: All tests passed!
bash tool/check_layers.sh                                     check_layers: OK (35 domain files checked)

# AC2 (emulator citypulse_pixel, Android 17 / API 37; stack: docker compose up defaults)
bash integration_test/support/run_flows.sh civic_report_flow 3   3/3 passed (1.303, 1.459, 1.147 s)          @6e47466
bash integration_test/support/run_flows.sh sos_flow 3            3/3 passed (screen 895/990/852 ms; 201 308/319/311 ms)  @6e47466
bash integration_test/support/run_flows.sh onboarding_flow 3     2/3 (run 20261215T124558Z failed, §5 #4)    @6e47466
bash integration_test/support/run_flows.sh onboarding_flow 3     3/3 passed                                  @d6ebcc7

uv run python tests/conformance/check_conformance.py
conformance: OK (137 paths, 9 import-linter contracts, SAD Tables 3.2/3.4-3.6 covered)

grep -nE 'Twilio|Mapbox|Google Maps|Azure|Linux VM' docs/diagrams/*.mmd docs/diagrams/*.puml || echo "diagrams clean"
diagrams clean
grep -rnE '\+20[0-9]{9,}|eyJ[A-Za-z0-9_-]{10,}|X-Amz-' README.md docs/m3/CONFORMANCE.md docs/m3/qa/README.md docs/m3/qa/mobile-e2e docs/m3/qa/clean-clone || echo CLEAN
CLEAN

# README commands, each run once (main checkout unless noted)
cd backend && uv run pytest -q -m "not integration"            2806 passed, 6 skipped, 87 deselected
uv run ruff check . / ruff format --check . / mypy packages     All checks passed! / 380 files already formatted / no issues in 345 files
uv run lint-imports                                            Contracts: 9 kept, 0 broken.
make test-integration                                          87 passed
make contract                                                  606 passed, 1 skipped
npm ci && npm run lint && npm run typecheck && npm test -- --run && npm run build    70 files / 936 tests passed; build OK
make e2e-web                                                   16 passed (evidence files restored afterwards)
make security (main stack, old volume)                         1 failed, 12 passed, 2 skipped -> §5 #5
make security (clean clone, fresh data)                        13 passed, 2 skipped (demo card not on this laptop)
make e2e (clean clone)                                         4 passed
make load-qa51 ARGS="--mode normal" (QA51_EVIDENCE_DIR=tests/load/out/p705-qa51)
  QA 5.1: PASS — sos=361 created=361 receipt_p95=12.0ms alert_p95=12.8ms missing=0 non201=0
make load-qa52 ARGS="--rate 300 --duration 1m --no-faults"    QA 5.2: PASS — sent=301 final=301 lost=0 availability=100%
make qa54-stats ARGS="--since 2026-12-15T13:00:00Z"            "no sign-up from the session list in this window (nothing written)", exit 1 (by design)
make resilience, make qa55, full load evidence runs            not re-run: "see results" in the README (20 min + data wipe; operator at the console; multi-run evidence)
git shortlog -sne origin/main                                  5 authors listed
markdown-link-check README.md docs/m3/qa/README.md docs/m3/CONFORMANCE.md frontend/mobile/README.md docs/m3/qa/mobile-e2e/results.md docs/m3/qa/clean-clone/results.md
  all links OK except http://localhost:8080 (stack stopped at that moment)
```
**README commands not run, and why:** `make demo`, `make tunnel` (need a private `SEED_USER_PASSWORD` in `.env`, which this task does not read; the demo path is Moaz's, P7-01/P7-08) · `docker compose down -v`, `make reset` (delete the main local data, which was kept on purpose) · `flutter run` (interactive; the same build path ran in the clone through `flutter test integration_test/civic_report_flow_test.dart`) · `npx playwright install chromium` (already installed on this laptop) · QA 5.2 was run as a 1-minute no-fault variant, not the 5-minute command with faults in the README.

No evidence file of another task was changed: the outputs of `make security`, `make e2e-web` (main checkout) were restored with `git checkout`; the clean-clone runs wrote only into the clone.

**PR CI (mandatory, D-M3-17):** PR #79 at `e7eba14`: `mobile` ✅ (9 min 22 s) · `agent-docs` ✅ · `protected-docs` ✅ · `no-ai-attribution` ✅. `backend`, `web` and `tokens` did not run (no files under their path filters). The external Graphify app reported "skipping". The commit that adds this line changes only this report; its own CI run is on the PR.

### 4b. Clean clone on Shahd's laptop (R11)
| Step | Run by | Result | Evidence |
|---|---|---|---|
| New empty folder, `git clone -b feat/P7-05-mobile-e2e-docs`, only the README (`COMPOSE_PROJECT_NAME=citypulse-cc`, see §5 #6) | Shahd's laptop (agent) | ✅ clone → healthy 57.4 s (cached build), every job exit 0 | `docs/m3/qa/clean-clone/results.md` |
| `make smoke` | same | ✅ `smoke: done` 6.4 s later | same |
| Console sign-in as Dina and as Mona (Chromium) | same | ✅ live SOS console / manager civic map | same |
| App sign-in as Sara on `citypulse_pixel` (README mobile steps) | same | ✅ report → `ACCEPTED` in 4.6 s | same |
| `make e2e` | same | ✅ 4/4 (after the README's new `uv sync` step) | same |

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | Receipt `QUEUED` sometimes not seen | The first poll can already answer `ACCEPTED`; `QUEUED` lasted < 100 ms | The test checks the order of states on every frame |
| 2 | SOS needs the real location permission | `flutter test` installs a fresh app every run; a test cannot answer Android's dialog | `grant_permissions.sh` grants after install; the test fails clearly without it |
| 3 | Screenshots could not be pulled | `flutter test` uninstalls the app after the run | Base64 chunks in the log + `extract_screenshots.py`; one screenshot per test (Android surface conversion) |
| 4 | Onboarding run 20261215T124558Z failed | Test tapped `hub.next` while the hub was loading `/me` (button disabled). An earlier dev failure was first blamed on the lazy address form; that was wrong | Test waits for the enabled button and no progress bar (`d6ebcc7`); 3 new runs green; failed run kept and reported (approved) |
| 5 | `make security` failed on the main stack (`seeded_elsewhere=22`) | 22 `RESET` OTP rows for seeded numbers, created 14 Dec 22:42–15 Dec 00:05. `frontend/web/e2e/password.spec.ts` asks for a reset code for one seeded staff number on every run, and P7-04 made 22 runs in that window on this volume. The check needs fresh data | Not wiped (main data kept as asked); same suite passed on the clean clone's fresh data; README says "best right after `make reset`"; §9 |
| 6 | First clean clone ran on the main volumes | `compose.yaml` pins `name: citypulse`; a different folder name changes nothing | Stopped at once; main stack checked (all healthy, smoke green, MinIO readable with its own secrets; `identity_db` holds 0 KYC records, so the empty `kyc-private` bucket is expected; `minio-init` deletes nothing). Second clone with `COMPOSE_PROJECT_NAME=citypulse-cc` (approved); README warns about older checkouts |
| 7 | `docker compose up --wait` fails on a fresh start | The one-shot `seed-identity` exits and no service depends on it | README: start, wait loop until healthy, smoke; §9 |
| 8 | Backend suites in a fresh clone: `ModuleNotFoundError` | `uv run` syncs only the workspace root | README: `cd backend && uv sync --all-packages --frozen` once (as CI) |
| 9 | PlantUML printed a yellow warning box | `skinparam ParticipantPadding` is ignored by PlantUML 1.2026.10 | Line removed in the two sequence files I re-rendered |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | The clean-clone time is a **cached** build (0:57); no first-build number | M4 #10 has no first-time value | Team decision (15 Dec): cached. Run once on a machine without the images if M4 needs it |
| 2 | `kyc_status_controller.dart` still pokes the status watcher on any push except `REPORT_*` (`!isReport`, line 91) | An extra status poll only; no wrong UI | Same `isKyc` filter in a later task (the file was outside R4's scope) |
| 3 | R1's photo comes from a fake camera; the camera plug-in is not exercised on device in these tests | The camera plug-in path is not proven by these runs | A live camera check on the device if needed |
| 4 | Two `seq-*` diagrams not in scope (`seq-civic-report-dedup`, `seq-repair-feedback-loop`) still carry `skinparam ParticipantPadding`; their PNGs were not re-rendered | A re-render with PlantUML ≥ 1.2026.10 would show a warning box | Remove the line when they are next edited |
| 5 | SAD text still describes Twilio / Mapbox (Tables 3.2, 3.3, 3.5) | The PDF text differs from the new figures | §9 |
| 6 | The clean clone rehearsed the **local** README path only. Not done here: the demo path (`make demo` with a private password), the `.env` step from scratch, the final runbook text, a first-build time (all named in Moaz's P7-01 note) | Nobody should assume the backup laptop's demo path was rehearsed | Rehearse `make demo` on the backup laptop with the private password (DEMO_RUNBOOK §7) |

## 7. Manual human steps needed
- [ ] Moaz: review and merge.
- [ ] Before `make security` on the backup laptop: `printf 'reset\n' | make reset` (old test data, §5 #5).
- [ ] **Before any `make demo` on this backup laptop: `docker compose down -v`.** Today's `make load-qa51` added load-test citizens with the public default password to the main volumes (P7-08 §9).
- [ ] The main stack is stopped (`docker compose down`, data kept); start it again with `docker compose up -d --build` when needed.

## 8. Contract & architecture checks
- [x] Endpoints / fields / error codes: none added or changed
- [x] `lint-imports` 9 kept; mobile layer check OK; ESLint boundaries pass
- [x] No secrets or PII: the seeded placeholder numbers appear only in test code, never in evidence; screenshots show seed names and a receipt id only
- [x] OpenAPI: no route changed
- [x] Design System: R5 uses existing tokens (`CpType.caption`, `textMuted`, `CpSpace.s2`); no raw colour in the integration tests
- [x] No AI attribution in any commit or the PR text
- [x] Commits authored by `shahd-soud`

## 9. Proposed design changes (for the architect → ADR)

### 9.1 ADR files check (R12)
| ADR | File in `docs/adr/` | Status line in the file | Register (architecture §6) | Design-change log | Result / fix for the wrap-up |
|---|---|---|---|---|---|
| ADR-001..009 | none (recorded in SAD Section 5, D9-1) | — | Accepted | — (M2) | OK as decided. ADR-001 note still says "Refined 25 Nov: single-VM Compose deployment": add "deployment host refined by ADR-013" |
| ADR-010 | ✅ | "Superseded by ADR-011 (was Accepted 29 Nov 2026)" | "Superseded by ADR-011 (1 Dec 2026)" | row 29 Nov, "Superseded 2026-12-01" | ✅ consistent |
| ADR-011 | ✅ | Accepted, 1 Dec 2026 | Accepted (1 Dec 2026, M3) | row 1 Dec | ✅ |
| ADR-012 | ✅ | Accepted, 1 Dec 2026 | Accepted (1 Dec 2026, M3) | row 1 Dec | ✅ |
| ADR-013 | ✅ | Accepted, 1 Dec 2026 | Accepted (1 Dec 2026, M3) | row 1 Dec | ✅ |
| ADR-014 | ✅ + "Amendment 1 — 2026-12-07" | Accepted, 4 Dec 2026 | Accepted (4 Dec 2026, M3), **no mention of amendment 1** | row 4 Dec + row 7 Dec "ADR-014 amendment 1" | Fix: register note "amendment 1 (7 Dec 2026): HOG + pixels → PCA → k-NN on OpenCV core, no `cv2.ml`; selfie-copy guard" |
| (no ADR) | — | — | — | row 10 Dec: crew-member `DELETE`, analytics `overall` — "none (interface clarification, D-M3-33)" | ✅ recorded |

Every logged design change has an ADR or a recorded "no ADR". Fixes outside the register:
- **Architecture §5.3:** row 12 caption to "Docker Compose on the presenter laptop" with status "Done (P7-05)"; rows 8 and 13–15 "Done (P7-05)", since `reporter_kyc_status` is now in the ERD.
- **SAD Tables 3.2, 3.3 and 3.5:** still name Mapbox GL JS, Twilio and the Twilio SDK. Update them with the PDF text to match the new Figures 3–7 and 12.

### 9.2 Other proposals
| Proposal | Reason | Affected docs |
|---|---|---|
| Make `docker compose up --wait` usable: one long-running service `depends_on: seed-identity: service_completed_successfully` in `compose.yaml` (as `compose.demo.yaml` already does for `identity`) | `--wait` exits 1 on a fresh start (§5 #7); the README works around it with a loop | `compose.yaml`, README, CLAUDE.md §8 |
| Document that the Compose project name is fixed (`name: citypulse`), so two checkouts on one machine share volumes | §5 #6 | CLAUDE.md §11, DEMO_RUNBOOK §7 (backup laptop) |
| QA 5.3 and web E2E share data: the set-password spec leaves `RESET` OTP rows for seeded numbers, which fail the dump check until `make reset` | §5 #5 | `tests/security`, `frontend/web/e2e`, CLAUDE.md §17 (run order) |
| Add the one-time `uv sync --all-packages --frozen` to CLAUDE.md §8 and §11 | §5 #8; only CI did it | CLAUDE.md |
| Mobile integration tests need `grant_permissions.sh` (runtime permissions) and screenshots through the log | `flutter test` reinstalls and uninstalls the app | CLAUDE.md §17 (Flutter `integration_test` line) |

## 10. Notes for the next task / reviewer
- Start with `frontend/mobile/integration_test/support/live_stack.dart` (the seams used) and `docs/m3/qa/mobile-e2e/results.md`.
- Counted runs: `bash integration_test/support/run_flows.sh <flow> 3` from `frontend/mobile`; it never retries and keeps logs in `build/integration_test_logs/`.
- The conformance check is local only (not in CI); its table rows must use backticked repo paths and `contract:<key>` for import-linter contracts.
