# P4-06 — Completion Report

| Field | Value |
|---|---|
| Task | P4-06 — Phase 4 wrap-up (code): kernel call messages, call-status log on final alerts, gateway WebSocket limit, SOS retry cap, console voice-note refresh, civic RTL chevron, botocore log level, P4-05 report tidy-up |
| Member | Moaz Wael (`Moaz-Waell`) |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `chore/P4-06-phase4-wrapup` @ `c575c35` (code) + this report |
| PR | #54 https://github.com/Moaz-Waell/CityPulse/pull/54 |
| Rebased on `origin/dev` at | `a9d7006` (P5-01 B #53). `git fetch && git rebase origin/dev` before the push was a no-op ("up to date"), so the verification in §4 ran on the pushed code |
| Overall status | ✅ Complete — R1–R8 done test-first; §5 commands green, except one civic timing test that also fails on the unchanged base commit (§6 #1); live AC4–AC7 on Moaz's laptop |

## 1. Summary
- **R1 kernel call messages:** `call_state` now emits every call message itself, exactly once per transition:
  - `request` → `call.updated` QUEUED to every console, then `call.incoming` to the app.
  - `hangup(…, by=Side)` → `call.hangup {call_id, reason}` to the side that did not hang up.
  - `rejected` → the citizen's `call.reject` to the call's dispatcher. It counts as the citizen's hangup, so there is no `call.hangup`.
  - `expire` and `end_for_final` → `call.hangup` to both sides.
  - The new `call_state.timeline_only(change)` implements the fake-voice rule: consoles keep only `call.updated`, and the app gets no call frame.
  - `CallService` lost its duplicate additions: the QUEUED add-on, the reject/hangup relay and the deadline hangups. It now relays only `offer`/`answer`/`ice`.
- **Fake voice on every path:** `CallService` (request + timeline ticks) and `LifecycleService` (close, false alarm, cancel through `end_for_final`) both pass their changes through `timeline_only` when `VOICE_PROVIDER=fake`.
- **R2:** `LifecycleService.act` writes the `call status` log line (`emergency_id`, `call_id`, `status`, `reason`) after the `MULTI` commits. It writes it once, for the attempt that committed, and only when that change ended a call.
- **R6 root cause:** `SosService.attach_audio` wrote `AUDIO_ATTACHED` but published nothing, so an open drawer never refetched. Now the same `mutate` publishes the usual `alert.updated` frame to consoles only:
  - same builder `dispatch.alert_updated_frame`, `sub_type` included;
  - `seq` from the AUDIO_ATTACHED write;
  - no new event, no new frame type, no schema change.
  
  The web drawer already refetches `GET /{id}` on `alert.updated`, and its "Audio not available" state does not latch when the URL is null, so the web side needed no change. A new Vitest test guards it.
- **R3, R4, R5, R8:**
  - **R3:** gateway `ws_ip` zone `60r/m`, `burst=20 nodelay`.
  - **R4:** the SOS retry waits `min(max(back-off, Retry-After), 10 s)`. Only `SosSendFlow` changes; `ReportSubmitFlow` has its own 30 s default and is unchanged.
  - **R5:** the civic category chevron always uses `caretRight`.
  - **R8:** `configure_logging` pins `botocore` and `boto3` at `WARNING`.
- **R7** P4-05 report tidy-up, a separate commit made after the PR existed so it can name PR #54:
  - Branch row → `feat/P4-05-mobile-sos` @ merge `3b22136` (PR #47) + `fix/P4-05-live-check` → PR #48 `1f6db37`.
  - §4b intro no longer asks Moaz to run it.
  - Row 3 → `adb reverse --remove-all && adb reconnect`, then `make android-ports`.
  - §7 three boxes ticked (each backed by §4b / AC6 / the PR #47 CI table).
  - §6 #8–#10 → "fixed in P4-06 (PR #54)" with the commit hashes. Nothing else changed.

## 2. Files created / edited
| Path | Action | What changed |
|---|---|---|
| `backend/packages/emergency/src/emergency/domain/call_state.py` | edited | R1: `request` emits `call.updated` QUEUED; `_status_change(hangup_to, hangup_reason, console_frame)`; `hangup(..., by=Side \| None)`; `rejected` → `call.reject` to the dispatcher; `expire`/`end_for_final` → `call.hangup` to both sides; new `timeline_only(change)` and `event_reason(change)` |
| `backend/packages/emergency/src/emergency/domain/call_service.py` | edited | R1: duplicate additions removed (QUEUED add-on, reject/hangup relay, deadline hangups, `_event_reason`); `_for_mode` = `timeline_only` in fake mode on request and timeline ticks |
| `backend/packages/emergency/src/emergency/domain/lifecycle.py` | edited | R2: `act` keeps the committed attempt's change and logs `call status` after `mutate`; `voice_fake` → `timeline_only` |
| `backend/packages/emergency/src/emergency/domain/intake.py` | edited | R6: `attach_audio` publishes `alert.updated` (consoles only) in the same `mutate` |
| `backend/packages/emergency/src/emergency/main.py` | edited | `install_services(..., voice_fake=settings.voice_provider == fake)` (one wiring line, P4-06 comment) |
| `backend/packages/common/src/citypulse_common/logging.py` | edited | R8: `QUIET_LOGGERS = ("botocore", "boto3")` set to WARNING in `configure_logging` |
| `infra/nginx/nginx.conf`, `infra/nginx/conf.d/citypulse.conf` | edited | R3 (lines in §4) |
| `frontend/mobile/lib/features/sos/domain/sos_send_flow.dart` | edited | R4: `SosSendFlow.sosMaxWait = 10 s` as the `maxWait` default (SOS-only parameter) |
| `frontend/mobile/lib/features/civic_report/presentation/screens/report_category_step.dart` | edited | R5: `PhosphorIconsRegular.caretRight` in both directions |
| `backend/packages/emergency/tests/test_kernel_call_state.py` | edited | `request` asserts the new QUEUED message; + 12 tests: "exactly once" for request, rejected, hangup (console / citizen / ICE_FAILED / timer), expire (QUEUED, RINGING), end_for_final (IN_PROGRESS, RINGING); hangup side; `timeline_only` |
| `backend/packages/emergency/tests/test_call_service.py` | edited | + 8 tests: QUEUED once, decline → one `call.updated` NO_ANSWER + one `call.reject`, hangup to the other side only, deadlines hang up both sides once, fake timeline only `call.updated`, fake call past the ring deadline sends no hangup. The 50 existing tests pass unchanged |
| `backend/packages/emergency/tests/test_lifecycle_calls.py` | created | R2 log (close / false alarm / cancel × IN_PROGRESS / RINGING, with a `WatchError` retry → one line); no call → no line; refused action → no line; fake voice close/false-alarm/cancel → only `call.updated`, alert frames and close 4000 kept |
| `backend/packages/emergency/tests/api/test_api_sos.py` | edited | R6 on real Redis: subscribe to `emergency:dispatch`, attach → exactly one console-only `alert.updated` (`sub_type`, `seq` 3); same key again → no frame |
| `backend/packages/common/tests/test_presign.py` | edited | R8: `configure_logging` at `DEBUG` / `10` / `INFO`, presign PUT + GET, no `x-amz-` in the formatted stream **and** no botocore/boto3 record at all (raw handler); service DEBUG lines still printed |
| `frontend/web/src/features/emergency-live/ui/AlertDrawer.test.tsx` | created | R6: open drawer shows "Audio not available"; `alert.updated` → one refetch → `<audio>` with the presigned URL, no reopen |
| `frontend/mobile/test/features/sos/domain/sos_send_flow_test.dart` | edited | R4: the 30 s cap test now expects 10 s; + fake-clock test of `min(max(back-off, Retry-After), 10 s)` (25 → 10, 3, 4, 8, 16 → 10, 30 → 10) |
| `frontend/mobile/test/features/civic_report/presentation/report_flow_screen_test.dart` | edited | R5: `en` and `ar` → 5 × `caretRight`, 0 × `caretLeft` |
| `docs/m3/reports/P4-05_REPORT.md` | edited | R7: the five listed changes only (9 lines) |
| `docs/m3/reports/P4-06_REPORT.md` | created | this report |

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| `backend/packages/emergency/src/emergency/domain/intake.py` | R6 root cause is here, not in `api/sos.py`: `SosService.attach_audio` builds the `Change` and published no frame. The fix publishes the **existing** `alert.updated` frame. Approved by Moaz before coding |
| `backend/packages/emergency/src/emergency/main.py` | The member asked that fake voice apply on **every** path, including lifecycle `end_for_final`. `LifecycleService` must know the provider; one wiring argument in `install_services` (shared file rule: only this task's line) |
| `backend/packages/emergency/src/emergency/domain/lifecycle.py` | R2's "shared mutate helper" (`LifecycleService.act` makes the `mutate` call that `api/lifecycle.py` uses). In scope per the member |

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 Backend | ✅ | ruff/format/mypy clean, `lint-imports` 9 kept; common + emergency + worker `977 passed, 1 skipped`; integration `73 passed`. R1: `test_every_transition_emits_each_message_exactly_once[*]` (10 cases), `test_decline_reaches_the_console_exactly_once`, `test_deadlines_hang_up_both_sides_exactly_once`. R2: `test_final_action_logs_the_ended_call_once`. R8: `test_debug_logging_never_prints_a_canonical_request` |
| AC2 Web | ✅ | lint, typecheck, Vitest `466 passed (36 files)`, build ✓; `gen:api` → empty `git diff --stat src/shared/api/generated`; R6 `AlertDrawer.test.tsx` |
| AC3 Mobile | ✅ | `dart format` 0 changed, build_runner ✓, `flutter analyze` no issues, `flutter test --exclude-tags golden` `+829 All tests passed`, `check_layers: OK (29 domain files)`; R4 + R5 tests |
| AC4 Live calls | ✅ | §4b rows 1–4 |
| AC5 Live WS limit | ✅ | §4b row 5: 25 spaced → 25 × 101; burst of 100 → 21 × 101, 79 × 429 |
| AC6 Live voice note | ✅ | §4b row 6 |
| AC7 Log grep | ✅ | `0` on the webrtc emergency instance that relayed a real `call.offer` + 7 `call.ice` (62 lines), and `0` over all five services (676 lines) — §4b row 7 |
| AC8 PR CI + report | ✅ | PR #54 on `bf5440b`: backend, web, mobile, agent-docs, protected-docs, no-ai-attribution all pass (§4); report written; no AI attribution |

## 4. Verification commands — real results
```text
cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy packages && uv run lint-imports
All checks passed! · 335 files already formatted · Success: no issues found in 314 source files · Contracts: 9 kept, 0 broken.

uv run pytest packages/common/tests packages/emergency/tests packages/worker/tests -q
977 passed, 1 skipped in 77.36s

uv run pytest tests/integration -q
73 passed in 66.97s

make openapi && git diff --exit-code docs/api        (what CI's backend job checks)
wrote docs/api/openapi-{identity,civic,emergency}.json · diff exit=0 (no drift)

uv run pytest packages -q            (full, no -k; requested by the member)
2 failed, 1872 passed, 1 skipped in 241.99s
  FAILED civic/tests/test_api_intake.py::test_redis_down_second_intake_is_fast_and_leaves_no_future
         AssertionError: second 503 took 0.283 s (limit 0.1 s)
  FAILED civic/tests/test_category_fallback.py::test_fifty_timed_out_reads_leak_no_connection
  → both civic timing tests, no civic file touched. Alone: test_fifty… passes; test_redis_down…
    fails 1 of 3 runs on this branch (0.115 s) and 3 of 3 runs on the unchanged base a9d7006
    (0.103 / 0.114 / 0.116 s). Windows-laptop timing; not edited (§6 #1).

cd frontend/web && npm ci && npm run gen:api && git diff --stat src/shared/api/generated
(empty — no schema change)
npm run lint → eslint --max-warnings 0 clean · npm run typecheck → clean
npm test -- --run → Test Files 36 passed (36) · Tests 466 passed (466)
npm run build → ✓ built in 2.35s (existing chunk-size warning only)

cd frontend/mobile && flutter pub get && dart format --set-exit-if-changed . && dart run build_runner build && flutter analyze && flutter test --exclude-tags golden && bash tool/check_layers.sh
dart format → Formatted 288 files (0 changed), exit 0
  (the first run reformatted 45 stale, gitignored *.g.dart files from an earlier codegen; no tracked file)
build_runner → Built with build_runner/aot in 27s; wrote 48 outputs
flutter analyze → No issues found!
flutter test --exclude-tags golden → 00:55 +829: All tests passed!
check_layers: OK (29 domain files checked)

VOICE_PROVIDER=webrtc docker compose up -d --build && SMOKE_STRICT=1 bash infra/scripts/smoke.sh
exit 0 (health, 3 × openapi 200, JWKS 200, console 200, problem+json 404s). The first run
started before the services were healthy (503 → FAILED); rerun after all 8 containers were healthy.

docker compose logs emergency gateway worker identity civic | grep -cE "\+20[0-9]{9}|eyJ|a=candidate|(^|[^a-z])v=0|X-Amz-"
0          (676 log lines; emergency = the webrtc instance created 13:46:48 that relayed SDP/ICE, §4b row 7)
```

**R3 gateway lines (old → new):**
```text
infra/nginx/nginx.conf
-    limit_req_zone $binary_remote_addr zone=ws_ip:10m    rate=10r/m;
+    limit_req_zone $binary_remote_addr zone=ws_ip:10m    rate=60r/m;  # P4-06: console + app + simulator share one IP in local demos
infra/nginx/conf.d/citypulse.conf  (location /ws/emergency/)
-        limit_req zone=ws_ip burst=5 nodelay;
+        limit_req zone=ws_ip burst=20 nodelay;
```
Live `nginx -T` shows both new lines; `otp_ip`, `login_ip`, `api_ip` and `limit_req_status 429` are unchanged.

**PR CI** — PR #54 https://github.com/Moaz-Waell/CityPulse/pull/54, checks on `bf5440b` (`gh pr checks 54`):

| Check | Result | Time |
|---|---|---|
| `backend` | ✅ pass | 3m41s |
| `web` | ✅ pass | 51s |
| `mobile` | ✅ pass | 8m33s |
| `agent-docs` | ✅ pass | 5s |
| `protected-docs` | ✅ pass | 5s |
| `no-ai-attribution` | ✅ pass | 5s |

No re-runs were needed. The civic timing flake of §6 #1 did not show in CI.

### 4b. Live verification (Moaz's own laptop, 2026-12-09; stack + Playwright console + `simulate_sos.py`)
| Step | Run by | Result | Evidence |
|---|---|---|---|
| 1. AC4 webrtc decline: `simulate_sos.py --citizen sara --answer-calls`, Dina clicks **Call citizen** in the Playwright console | Moaz | ✅ | Run twice (13:36, call `021cbd9b…`; again after the webrtc restart at 13:47, call `deec6c60…`). Both times Dina's recorder socket got `call.updated QUEUED`, `call.updated RINGING`, `call.updated NO_ANSWER`, `call.reject`, **one each, no `call.hangup`**. App: `recv call.incoming` → `sent call.reject`. Drawer shows "No answer" |
| 2. AC4 close during a webrtc call (Nour, call RINGING, Dina acknowledge → dispatch → on-scene → close) | Moaz | ✅ | Run twice: API call (13:36, `0053578a…`) and **browser call** (13:48, `44227cd9…`: the console sent a real `call.offer` + 7 `call.ice`, all relayed to the app). Both times the console got `call.updated QUEUED/RINGING/NO_ANSWER` once each, **one** `call.hangup reason=ALERT_FINAL`, then `alert.updated CLOSED`. App: `recv call.hangup` → `status CLOSED` → close 4000. Emergency log: **one** `"msg": "call status", "logger": "emergency.domain.lifecycle", "status": "NO_ANSWER", "reason": "ALERT_FINAL"` (ids only); 0 `call frame dropped` |
| 3. AC4 fake mode (`VOICE_PROVIDER=fake`), call from the Playwright console | Moaz | ✅ | Browser socket frames: `call.updated QUEUED` **once**, then RINGING, IN_PROGRESS, COMPLETED; no `call.hangup`/`call.reject`; drawer "Call ended" |
| 4. Fake mode, close during a call (Ali) | Moaz | ✅ | Console: `call.updated` QUEUED → RINGING → IN_PROGRESS → COMPLETED only. App: only `status` ACKNOWLEDGED/DISPATCHED/ON_SCENE/CLOSED + close 4000, **no call frame**. Log: one `call status` from `emergency.domain.lifecycle` (COMPLETED) |
| 5. AC5 handshakes from one IP (Python client on `/ws/emergency/console`) | Moaz | ✅ | 25 handshakes 2.4 s apart (13:38:12 → 13:39:13): `{"101": 25}`. Then 100 back-to-back: `{"101": 21, "429": 79}` (burst 20 + 1) |
| 6. AC6 voice note on an open drawer | Moaz | ✅ | Drawer for Sara's alert open showing "Audio not available"; Sara `audio-url` → `PUT` 200 → `POST /audio` 204 at 13:39:30; console got `alert.updated seq=5` at 13:39:30.085; `<audio>` present with `src` on `localhost:9000`, notice gone, drawer never closed. Browser console: no CSP error and no error in this step (the only errors are WS 503/504 during the deliberate emergency restart for step 3, then it reconnected) |
| 7. AC7 log grep | Moaz | ✅ | Switching `VOICE_PROVIDER` recreates the emergency container and drops its logs, so the webrtc steps were rerun on a fresh webrtc instance (created 13:46:48, rows 1–2) and grepped **before** any further switch: emergency `0` / 62 lines (the instance that relayed SDP + ICE), all five services `0` / 676 lines |

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | Where the hangup goes after a peer's `call.hangup` | The kernel did not know which side ended the call | `hangup(..., by=Side)`; `None` (timer, fake timeline) = both sides. The forwarded reason = the peer's `reason` if sent, else the event reason (CANCELLED / ICE_FAILED; none for COMPLETED), so the earlier relay's meaning is kept |
| 2 | Fake voice through lifecycle would have sent `call.hangup` to app and console | `end_for_final` is called from the state machine, which does not know the provider | Filtering in `LifecycleService` (`timeline_only`), wired from settings; the kernel state machine stays provider-free |
| 3 | The web R6 test passed on first run | The web side was already right: the cause was the missing frame (backend test was red first: no frame on `emergency:dispatch`) | Kept the web test as a guard for the drawer half of the fix |
| 4 | First AC7 grep did not cover the webrtc session | `VOICE_PROVIDER=fake docker compose up -d emergency` recreated the container, dropping the webrtc instance's logs | Reran the webrtc decline + close (browser call with real SDP/ICE) on a fresh webrtc instance and grepped before switching again (§4b row 7) |
| 5 | Python file edits on Windows wrote CRLF | `open(..., "w")` text mode | Git stores LF (`.gitattributes eol=lf`); working copies re-checked out with LF |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | `civic/tests/test_api_intake.py::test_redis_down_second_intake_is_fast_and_leaves_no_future` asserts `< 0.1 s` and fails on this Windows laptop (0.10–0.28 s) on this branch **and** on the base `a9d7006`; `test_fifty_timed_out_reads_leak_no_connection` failed once in the full run and passes alone | Local flake only, not caused by P4-06 (no civic file touched); not edited per instructions | Civic owner: widen the limit or measure relative to the first call |
| 2 | `alert.updated` on audio attach carries no `audio_available` (frame shape unchanged by design) | Consoles refetch `GET /{id}` to learn it, ~1 request per attach | Already on the §19.13 #7 list (`audio_available` on frames) |

## 7. Manual human steps needed
- None. (The live stack on this laptop was left with `VOICE_PROVIDER=webrtc` for the emergency service; `docker compose up -d emergency` returns it to the `fake` default.)

## 8. Contract & architecture checks
- [x] Endpoints / fields / error codes match SAD Section 4: no new endpoint, frame type, Redis key, column, event or migration; `gen:api` no diff
- [x] `uv run lint-imports` 9 kept · `check_layers.sh` OK · eslint boundaries clean
- [x] No secrets or PII in code, logs, fixtures or commits (AC7 = 0; tests assert no phone/reporter id in captured logs)
- [x] OpenAPI unchanged (no route change)
- [x] Design System: only an icon swap (Phosphor), no new colours/sizes
- [x] No AI attribution in any commit or the PR text
- [x] Commits authored by Moaz Wael's own git identity

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| Docs sync: §19.12 "Kernel call messages" row → as built: `hangup(by=Side)`, `rejected` sends `call.reject` to the dispatcher, `timeline_only` for fake voice on every path (incl. lifecycle), and the audio attach publishes `alert.updated` | Keep architecture §19.12 matching the code | `docs/project/architecture.md` §19.8, §19.12 |

## 10. Notes for the next task / reviewer
- Every call message now comes from `call_state`. New callers must pass `by=` to `hangup` when a peer ended the call. Fake-voice callers wrap the change in `call_state.timeline_only`.
- `CallService` relays only `call.offer` / `call.answer` / `call.ice`.
- `LifecycleService(..., voice_fake=...)` defaults to `False`. Only `install_services` sets it from `VOICE_PROVIDER`.
