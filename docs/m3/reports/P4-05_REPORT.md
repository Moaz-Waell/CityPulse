# P4-05 — Completion Report

| Field | Value |
|---|---|
| Task | P4-05 — Mobile SOS: panic hold + branches/sub-options, `< 10 KB` send with one key, `503` direct-dial (122/123/180), foreground GPS every 3 s over WebSocket with `gps_batch` after reconnect, status screen, cancel, 10 s voice note, incoming-call sheet + `flutter_webrtc` |
| Member | Youstina Mamdouh (`YoustinaM`) |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `feat/P4-05-mobile-sos` @ merge `3b22136` (PR #47); live check `fix/P4-05-live-check` → PR #48 `1f6db37` |
| PR | #47 https://github.com/Moaz-Waell/CityPulse/pull/47 |
| Rebased on `origin/dev` at | `c186dd2` (P4-04 #46; `dev` has P4-01 A+B, P4-02, P4-03, P4-04) |
| Overall status | ✅ Live check done by Moaz on `fix/P4-05-live-check` (2026-12-08): AC2–AC7 pass after 5 mobile fixes found in the live check (§5 #8–#12). Residuals in §6 |

## 1. Summary
- **SOS screen (`/sos`):**
  - `CpPanicButton` hold 1 s sends `UNCLASSIFIED`.
  - Three `CpBranchTile`s each open a sheet with the 4 §19.2 sub-options; one tap sends (2 taps in total).
  - On open, the screen asks for location (the system dialog) and runs `GET /mine/active` **in parallel**; a `200` re-attaches. The panic button works from the first frame (D3).
- **Send (`SosSendFlow`, R2/R3):**
  - Location: the last fix if ≤ 10 s old, else a fresh fix within 2 s, else the old last fix. With no fix at all, the direct-dial panel shows at once and the SOS goes out with the first fix (never a made-up location). Mock fixes are sent and only logged.
  - The body and one `Idempotency-Key` are built **once** per attempt and resent byte for byte.
  - No answer within 3 s → the panel shows; the request in flight keeps running.
  - `503`/`504`/`429`/`5xx`/network → the panel shows and the flow retries without limit, waiting `max(back-off, Retry-After)` capped at 30 s.
  - `413` → shrink (drop `sub_type`, round `accuracy_m`) and resend once with the same key.
  - `422 IDEMPOTENCY_KEY_REUSED` → a new key and one resend.
  - Anything else → refused; the panel stays, with the reason shown.
- **Tracking (R4):**
  - One `WsClient` per alert on `/ws/emergency/{id}/track` carries both the GPS frames and the call signalling.
  - The `auth` frame goes first. Nothing is sent before `ready`. On `ready`, the next seq becomes `max(local, last_seq + 1)` and buffered points go out as `gps_batch` (≤ 50, seq > `last_seq`), then live `gps` follows, one per 3 s.
  - `TrackBuffer` holds up to 2 000 points (oldest dropped) and is cut at each `ack`. No seq is ever sent twice on one connection.
  - Close codes: `4000` → final screen, GPS and service stopped. `4403`/`4404` → re-read `/mine/active`. `4401` → refresh the token once (`WsClient`). `1013`/`1001`/`1008`/`1009`/handshake `429` → back-off.
  - An Android foreground service (type `location`) keeps the process alive.
  - Tracking starts **with the `201`/`200`**, not with the status screen: the send controller starts the per-alert controller at once, so tracking also runs when the citizen is in the dialer or has left the SOS screen.
- **Status screen (`/sos/alert/:id`, `CpSosStatus`):**
  - Badge, timeline from `status` frames plus `GET /mine/active` (on open and on resume), and "Help is on the way. Keep this screen open."
  - Indicator: Sharing / Reconnecting… / Paused — no GPS / stopped.
  - Cancel only in RECEIVED or ACKNOWLEDGED, with a confirm dialog; `409` refreshes the alert and hides the button.
  - 10 s voice note: `record` AAC `.m4a`, then `audio-url`, then the presigned `PUT` (exact headers, no auth), then `audio {key}`. A failure shows "Voice note not sent" + Try again.
  - The direct-dial numbers stay in the app bar. Back goes to `/home`.
- **Call (R6, ADR-011):**
  - `call.incoming` shows `CpIncomingCallSheet` and vibrates (haptics, no asset). An early `call.offer` is kept; console ICE is queued until the remote description is set.
  - Answer: `RECORD_AUDIO`, then the peer with `ice_servers`, then `call.answer`. Local ICE goes out as `call.ice`. `call.connected` is sent once.
  - In call: timer, Mute, Speaker, Hang up. ICE failure sends `call.hangup {reason: ICE_FAILED}`. Decline sends `call.reject` and ignores any late offer or ICE.
  - Ringing stops on Answer, Decline, a server `call.hangup` (any reason) and `4000`.
  - An incoming call cancels a voice note that is recording (the mic is needed).

## 2. Files created / edited
All paths are under `frontend/mobile/`.

| Path | Action | What changed |
|---|---|---|
| `lib/features/sos/domain/sos_catalog.dart` | created | `SosBranch`, `SosPriority`, `SosSubType` (§19.2 codes + default priority) |
| `lib/features/sos/domain/sos_models.dart` | created | `SosRequest` (body, `< 10 KB` check, `shrunk()`), `SosReceipt`, `AlertView`, `ActiveAlert`, `AudioUploadTicket`, `AlertStatus`, `SosProblemCodes`. `toString` never shows coordinates or URLs |
| `lib/features/sos/domain/sos_ports.dart` | created | `SosRepository`, `SosFixSource`, `VoiceRecorder`, `VoiceUploader` |
| `lib/features/sos/domain/sos_send_flow.dart` | created | R2/R3 send flow with events (`SosLocating` / `WaitingForFix` / `Sending` / `Slow` / `Retrying` / `Delivered` / `Rejected`), injected clock, timer, sleep and back-off |
| `lib/features/sos/domain/track_buffer.dart` | created | `TrackPoint.fromFix` (point hygiene) + `TrackBuffer` (cap, chunks, ack cut) |
| `lib/features/sos/domain/tracking_session.dart` | created | Ready/seq/batch/ack rules over a `TrackSocket` port |
| `lib/features/sos/domain/call_session.dart` | created | Citizen-side call state machine over the `CallPeer` / `CallRinger` ports |
| `lib/features/sos/domain/voice_note_flow.dart` | created | Record, then upload with one URL renewal on a storage 403; retry with the same clip; `interrupt()` |
| `lib/features/sos/data/sos_api.dart` | created | `SosApi` on `ApiClient` (Table 4.5 paths, `Idempotency-Key`) |
| `lib/features/sos/data/sos_location.dart` | created | `GeolocatorFixSource` (no dialogs, never throws), the 3 s tracking stream (mock fixes logged once), and the location-permission request |
| `lib/features/sos/data/tracking_channel.dart` | created | `WsTrackSocket` (16 KB guard) and the `TrackClientFactory` provider on `wsClientFactory` |
| `lib/features/sos/data/voice_note_uploader.dart` | created | `PresignedVoiceUploader` (on `PresignedUploader`) and `RecordVoiceRecorder` |
| `lib/features/sos/data/call_peer_adapter.dart` | created | `WebRtcCallPeer`, `HapticRinger` (vibrates every 1.5 s), `micPermission` (`permission_handler`) |
| `lib/features/sos/presentation/controllers/sos_send_controller.dart` | created | Kept-alive send controller; starts the service (D2); starts the alert controller (tracking) on delivery; asks for notifications after the first POST without awaiting it; dialer and notification-text providers; `sos: … answer in N ms` timing log (no ids) |
| `lib/features/sos/presentation/controllers/sos_alert_controller.dart` | created | Kept-alive per-alert controller: socket, 3 s ticker, GPS, service, status/timeline, close codes, cancel, voice note, call |
| `lib/features/sos/presentation/sos_messages.dart` | created | Labels by code, mapping to `CpStatus` / `CpBranchKind` |
| `lib/features/sos/presentation/screens/sos_screen.dart` | edited | Placeholder replaced (R1–R3) |
| `lib/features/sos/presentation/screens/sos_status_screen.dart` | created | Status screen + call sheet overlay, lifecycle refresh, back → home |
| `lib/features/sos/presentation/widgets/{cp_branch_tile,cp_direct_dial_panel,cp_sos_status,cp_incoming_call_sheet}.dart` | created | DESIGN_SYSTEM §6 components (`CpBranchTile` + `SosSubTypeSheet`, `CpDirectDialPanel`, `CpSosStatus`, `CpIncomingCallSheet`) |
| `lib/core/call/webrtc_audio_peer.dart` | created | `flutter_webrtc` 1.7 audio-only answerer; candidate parsing (object or bare string); mute, speaker, close releases the mic |
| `lib/core/media/audio_recorder.dart` | created | `record` 7: AAC-LC mono 64 kbit/s `.m4a` in the cache dir; the file is deleted after it is read |
| `lib/core/location/foreground_tracking.dart` | created | `flutter_foreground_task` 11 service (type `location`, `stopWithTask`), best effort, never throws |
| `lib/core/realtime/ws_frames.dart` | edited | Close codes 1001/1008/1009/1013 and `TrackFrameTypes` (ready, ack, status, gps, gps_batch, call.*) |
| `lib/app/router/routes.dart`, `app_router.dart` | edited | `/sos/alert/:alertId` (top level; the guard already allows `/sos/**` for any KYC status) |
| `lib/core/l10n/app_en.arb`, `app_ar.arb` | edited | 69 `sos*` / `call*` / `directDial*` keys appended at the end; `sosStubSent` removed (placeholder only) |
| `android/app/src/main/AndroidManifest.xml` | edited | The `flutter_foreground_task` `<service … foregroundServiceType="location" stopWithTask="true"/>` entry only |
| `lib/features/sos/{data,domain}/.gitkeep`, `lib/core/{call,media}/.gitkeep`, `test/core/call/.gitkeep` | deleted | Real files exist now |
| `test/features/sos/**` (`sos_fakes.dart`, `sos_harness.dart`, `domain/*`, `data/*`, `presentation/*`) | created | 113 tests |
| `test/core/call/webrtc_audio_peer_test.dart`, `test/core/location/foreground_tracking_test.dart`, `test/core/media/audio_recorder_test.dart` | created | 10 tests |
| `docs/m3/reports/P4-05_REPORT.md` | created | This report |

Live-check fixes (branch `fix/P4-05-live-check`, §5 #8–#12; all under `frontend/mobile/`):

| Path | Action | What changed |
|---|---|---|
| `lib/features/sos/presentation/controllers/sos_alert_controller.dart` | edited | `SosIncomingCalls` (the last `call.incoming` on any alert) + `openAlertOnIncomingCall` (opens `/sos/alert/:id` unless it is already shown) |
| `lib/app/app.dart` | edited | Listens to `sosIncomingCallsProvider` next to the push listener (cascade) |
| `lib/core/location/foreground_tracking.dart` | edited | Remembers the notification text and posts it again once `POST_NOTIFICATIONS` is granted; `taskOptions` without `stopWithTask` (the manifest's `android:stopWithTask="true"` applies) |
| `lib/features/sos/domain/sos_ports.dart` | edited | `SosFixSource.warmUp()` |
| `lib/features/sos/data/sos_location.dart` | edited | Warm-up listener; `lastKnown()` returns the newer of the warm fix and the platform cache (by fix time); one `_streamSettings` for tracking and warm-up |
| `lib/features/sos/presentation/screens/sos_screen.dart` | edited | Starts the warm-up once location is granted, stops it on dispose |
| `lib/features/sos/presentation/widgets/cp_branch_tile.dart`, `screens/sos_status_screen.dart` | edited | `caretRight` / `arrowLeft` only (Phosphor mirrors them in RTL) |
| `test/features/sos/{sos_harness,sos_fakes}.dart`, `test/features/sos/presentation/{sos_screen,sos_status_screen}_test.dart`, `test/features/sos/data/sos_location_test.dart` (new), `test/core/location/foreground_tracking_test.dart` | edited / created | 16 new tests (826 in total) |
| `docs/m3/reports/assets/P4-05-*.png` | created | 7 screenshots for AC7 + `P4-05-dialer-122.png` (row 5 evidence) |

### Out-of-scope edits
- Live check (`be97438`): `lib/app/app.dart` (not in the card's scope fence, which lists only `lib/app/router/*`) — one `ref.listen(sosIncomingCallsProvider, …)` next to the existing push listener. Reason: the architect fix (§5 #8) must navigate from a kept-alive controller, and a feature cannot import `app_router.dart` without an import cycle (`app_router` → `sos_status_screen` → the controller); `app.dart` already owns the router and the push-navigation listener.

Original P4-05 PR: none.
- The plan listed `test/app/router/app_router_test.dart` for overrides, but it was **not needed**. `SosScreen` ignores a failed `/mine/active` and a missing location plugin, and the existing router tests still pass.
- `lib/core/location/location_service.dart` was not touched: last-known and the 2 s fix live in `features/sos/data/sos_location.dart`.

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ | §4: format 0 changed, `build_runner build` OK, analyze "No issues found!", **810 tests passed** (123 new), `check_layers: OK (29 domain files)` |
| AC2 | ✅ (after §5 #10) | §4b row 2: `201` answer **325 ms** (first run 332 ms), console visible **87 ms** after the `201` (first run 117 ms), track +1 point / 3 s. The first run sent a stale cached location → fixed (§5 #10) and rerun |
| AC3 | ✅ | §4b row 3: "Reconnecting…", `LLEN` 151 → 151 during the gap → 177 after; 22 buffered points from the gap delivered, seq 0–180 without gap or duplicate; console signal lost after ≈14 s, back ≈2 s after `ready` |
| AC4 | ✅ | §4b row 4: `POLICE`/`TRAFFIC_ACCIDENT` in 2 taps; cancel → Cancelled + `4000` + notification gone; ACK → dispatched → on scene → Closed live |
| AC5 | ✅ (after §5 #11) | §4b rows 5, 5a, 5b, 5c. The first row-5 run failed (service stopped in the dialer, process frozen) → fixed (§5 #11) and rerun: panel ≈3 s, `tel:122` pre-filled, one alert / one key; 5a alert + live points while in the dialer; Ali sends; voice note plays (10.2 s) |
| AC6 | ✅ | §4b row 6 (emulator, virtual mic = host audio; no real phone needed): sheet opened by itself from the home tab (§5 #8), two-way audio ≥ 20 s confirmed by Moaz, COMPLETED 98 s (app hang-up) and 27 s (console hang-up), Decline → "No answer" (`NO_ANSWER`/`DECLINED`), no offer after the decline. Also closes P4-04 AC6 |
| AC7 | ✅ | `docs/m3/reports/assets/P4-05-{sos,subtypes,direct-dial,status-ack-reconnecting,incoming-call,in-call,sos-ar}.png`, each opened and checked: no real name, number, token or coordinates. The Arabic one was retaken after §5 #12 |
| AC8 | ✅ | PR #47 checks on `3b6d413`: `Graphify` pass 2m23s; `agent-docs` pass 6s; `mobile` pass 10m32s; `no-ai-attribution` pass 6s; `protected-docs` pass 7s |

R10 test map:

| Requirement | Tests |
|---|---|
| Catalog codes | `sos_catalog_test` "sub-type codes and default priorities match §19.2 exactly" |
| < 10 KB | "body is far below 10 KB" |
| Key reused / new per attempt | `sos_send_flow_test` "a new key per attempt", "503 / network / 504 … same key and the same bytes"; widget "503 → … same key until 201" |
| 3 s → direct dial while the retry continues | "no answer within 3 s …" (domain + widget) |
| 413 | "413 → drop optional fields …", "a second 413 is a refusal" |
| `TrackBuffer` | cap, chunks, ack; "a batch built from mixed points is always valid" |
| Tracking starts with the `201` | "tracking starts with the 201 even when the SOS screen is gone …" |
| Tracking channel | Status-screen widget tests with a fake `WsConnection`: auth first, nothing before ready, 3 s cadence, `ready.last_seq` resume, batch after reconnect (1013), no duplicate seq, 4000 stops, 4404 → ended |
| Status screen | Each status with cancel visibility, live timeline, cancel confirm / keep / 409 |
| Voice note | Fake recorder + uploader: sent once, failure + Try again, ALERT_FINAL, storage 403, mic refused, interrupted by a call |
| Call | Fake peer: offer before answer kept, ICE queued, `call.connected` once, reject / hangup / ICE_FAILED / 4000 cleanup; ringing stops on Answer, Decline, server hangup (3 reasons) and 4000 (domain + widget) |

Extra checks from the go message:

| # | Requirement | Tests |
|---|---|---|
| 1 | Point hygiene | `TrackPoint hygiene` group |
| 2 | No permission dialog blocks the send | "every permission denied: the panic still works …"; "notification permission is asked after the POST went out …" (the fake dialog never completes) |
| 3 | Mock location never blocks | Domain + widget tests |
| 4 | No duplicate seq on one connection | Domain + widget tests |

## 4. Verification commands — real results
Rerun after the final rebase on `b9c703a` (`origin/dev` still `c186dd2`; Windows, Git Bash; offline only per D-M3-22 — no Docker, no emulator):
```text
$ cd frontend/mobile
$ flutter pub get
Got dependencies!                                   (exit 0)

$ dart format --set-exit-if-changed .
Formatted 287 files (0 changed) in 0.88 seconds.    (exit 0)

$ dart run build_runner build --delete-conflicting-output
Could not find an option named "--delete-conflicting-output".   (exit 64 — see §5 #1)

$ dart run build_runner build
  Built with build_runner/aot in 14s; wrote 54 outputs.          (exit 0)

$ flutter analyze
No issues found!                                    (exit 0)

$ flutter test --exclude-tags golden
01:05 +810: All tests passed!                       (exit 0)

$ bash tool/check_layers.sh
check_layers: OK (29 domain files checked)          (exit 0)
```
New tests only: `flutter test test/features/sos test/core/call test/core/location/foreground_tracking_test.dart test/core/media/audio_recorder_test.dart` → 123 tests (121 before the fix in §5 #7, then +2).

Note: running `dart format --set-exit-if-changed .` **after** `build_runner` reports the freshly generated, gitignored `*.g.dart` files (38 "changed", exit 1; `--output=none` lists 0 non-`.g.dart` files; `git status` clean). The CLAUDE.md §8 order (format **before** codegen) is green, and so is a format run after the generated files were formatted once.

**PR CI** (`gh pr checks 47`, on `3b6d413`):
```text
Graphify	pass	2m23s	https://app.graphify.com/moaz-s-workspace-adca1b/reviews?run=c67e1b8c-7c6b-41c8-beed-014c5ff58211	
agent-docs	pass	6s	https://github.com/Moaz-Waell/CityPulse/actions/runs/48122764963/job/147677539031	
mobile	pass	10m32s	https://github.com/Moaz-Waell/CityPulse/actions/runs/48122764472/job/147677538692	
no-ai-attribution	pass	6s	https://github.com/Moaz-Waell/CityPulse/actions/runs/48122764963/job/147677538600	
protected-docs	pass	7s	https://github.com/Moaz-Waell/CityPulse/actions/runs/48122764963/job/147677539061	
```

**Rerun on `fix/P4-05-live-check` @ `4872d43`** (after the last live-check fix; Windows, Git Bash; the same chain also ran green after each fix commit):
```text
$ cd frontend/mobile
$ dart format --set-exit-if-changed .
Formatted 288 files (0 changed) in 2.54 seconds.    (exit 0)

$ dart run build_runner build
  Built with build_runner/aot in 22s; wrote 46 outputs.          (exit 0)

$ flutter analyze
No issues found! (ran in 6.0s)                      (exit 0)

$ flutter test --exclude-tags golden
01:01 +826: All tests passed!                       (exit 0)

$ bash tool/check_layers.sh
check_layers: OK (29 domain files checked)          (exit 0)

$ flutter test --tags golden          # local-only goldens (the §5 #12 icon change)
00:21 +4: All tests passed!                         (exit 0)
```
`git fetch origin && git rebase origin/dev` before the push: already up to date (`origin/dev` still `3b22136`).

### 4b. Live verification by proxy (D-M3-22) — **done by Moaz, 2026-12-08**
Youstina's laptop has 8 GB RAM, so per the architect's rule nothing live was run on it. Moaz ran the steps below on his laptop (2026-12-08) and the results are in this table. Never log or screenshot a real phone number, token or SDP.

**As run (Moaz, 2026-12-08, after the merge):** `dev` @ `3b22136` (P4-05 #47), then branch `fix/P4-05-live-check` with the fixes of §5 #8–#12; each row says which build it ran on. `docker compose up -d --build` + `SMOKE_STRICT=1 bash infra/scripts/smoke.sh` → done, all green; `make seed` → 11 users upserted; Sara / Ali / Dina login → `200` each. Emulator `Medium_Phone_API_37.0` (API 37, Google Play image — the only AVD; not a Pixel profile), `make android-ports`, `flutter run --dart-define-from-file=env/local.json`, start point `adb emu geo fix 31.2357 30.0444`. Console: Playwright Chromium (mic allowed for `http://localhost:8080`), Dina through the real login page. Times are UTC unless marked as emulator time (logcat, UTC+2; the emulator clock ran 2.68–2.70 s behind the host). Browser console: no error caused by the app — only WebSocket handshake `503`/`504` while `emergency` was stopped or restarted on purpose (back-off, then reconnected), `401` → `POST /auth/refresh` `200` → retry `200` on access-token expiry, and MapLibre style warnings from the OpenFreeMap style. Gateway WebSocket `429`: none seen.

**Setup**

1. Start the stack and ports:
   ```bash
   git fetch origin && git switch feat/P4-05-mobile-sos
   docker compose up -d --build && make smoke
   make seed
   # emulator first, then (adb reverse tcp:8080 + tcp:9000)
   make android-ports
   ```
2. Build the app:
   ```bash
   cd frontend/mobile
   flutter pub get && dart run build_runner build
   flutter run --dart-define-from-file=env/local.json
   ```
3. Emulator: Pixel API 34+ with Google APIs. **Extended controls → Location**: set a point inside Cairo (e.g. 30.0444, 31.2357). Sign in as **Sara** (seed citizen, `SEED_USER_PASSWORD`).
4. Console: Chrome `http://localhost:8080/dispatcher`, signed in as **Dina**.
5. App logs: `adb logcat -s flutter | grep CityPulse` shows `[CityPulse] …` lines. They carry no ids, coordinates or tokens.

| # | Step | Expect | Run by | Result |
|---|---|---|---|---|
| 1 | On the first SOS screen open, Android asks for location → **While using the app**. After the first send, Android 13+ asks for notifications → Allow | The location dialog appears on open. The notification dialog appears **after** the send started; the SOS does not wait for it. A notification "SOS active · Sharing your location with the dispatcher" appears | Moaz (agent-driven via Playwright + adb; Moaz's confirmations where noted) | ✅ after §5 #9. **First run (build `3b22136`)**: the location dialog appeared on open; the notification dialog appeared after the `POST` (the SOS did not wait: `201` came while it was open), but **no "SOS active" notification ever showed** — the service was foreground (`dumpsys`: `isForeground=true`, type location) and its notification had been posted while `POST_NOTIFICATIONS` was still denied → §5 #9. **Rerun (build with `29342d0`)**, permissions revoked first (`pm revoke`): location dialog on open → While using the app; notification dialog after the send → Allow; the shade shows **"SOS active · Sharing your location with the dispatcher"**. Both dialogs were answered on the emulator (Moaz clicked during the run; the adb taps landed after the dialogs had closed) |
| 2 (AC2) | Hold the red button 1 s | The status screen opens. Console row < 1 s (P4-04 `cp:alert-visible` mark, or `GET /api/emergency/active`). Logcat: `[CityPulse] sos: RECEIVED answer in N ms`. Record **N** (must be < 500). Then Extended controls → **Routes**: load a short Cairo route, speed ×1, **Play** | Console track grows by one point about every 3 s; app indicator "Sharing your location" | Moaz (agent-driven via Playwright + adb; Moaz's confirmations where noted) | ✅ after §5 #10. **N = 332 ms** (first run), **325 ms** (rerun on the fixed build). Console visible (Playwright `cp:alert-visible:<id>` vs the app's `201`, emulator clock corrected by the measured offset −2 679 / −2 693 ms, 3 samples each): **+117 ms** / **+87 ms**. Movement: `adb emu geo fix` every 3 s, ≈5 m north per step; trail `LLEN` 11 → 16 in 14 s (one point / 3 s), console track grows, app "Sharing your location". **Found:** the first run's SOS went out with the emulator's stale cached fix (a point in California, not Cairo) after a 2 s wait for a fresh fix; the alert's location in the console drawer was that point → §5 #10. Rerun: no locate pause (hold → `POST` < 0.3 s), first trail point in Cairo |
| 3 (AC3) | While the route plays: `adb reverse --remove-all && adb reconnect` for 30 s, then `make android-ports`. Before and after, run `docker compose exec redis redis-cli -a "$(cat infra/secrets/redis_password)" LLEN emergency:trail:<id>` | During the gap: indicator "Reconnecting…"; console shows signal lost after ~15–20 s. After restore: logcat `tracking: ready (…)`; the trail grows by about 10 buffered points in one go (`gps_batch`), then +1 every 3 s; the console shows signal back (the service does not log `gps_batch`; the `LLEN` jump is the evidence) | Moaz (agent-driven via Playwright + adb; Moaz's confirmations where noted) | ✅ (build `3b22136`). `adb reverse --remove tcp:8080` alone did **not** cut the open WebSocket (the trail kept growing 128 → 139), so the gap was made with `adb reverse --remove-all` + `adb reconnect` (drops every tunnelled stream), then `make android-ports`. Gap 19:10:54.6 → 19:11:34.4 restore (the app reconnected at 19:11:59.6, ≈25 s later because of the grown back-off; effective outage 65 s). App: "Reconnecting…" during the gap; logcat `ws … closed (1006)` then `tracking: ready (151 frames sent)`. **`LLEN` before 151, during 151, after 177** (+26 in one go, then +1 / 3 s); all 22 points taken during the outage arrived; trail seq 0–180, **0 duplicates, 0 gaps**. Console: **signal lost 19:11:08.4** (≈14 s after the cut), **signal back 19:12:01.6** (≈2 s after `ready`); the service logs `signal lost` / `signal back` at the same times. Gateway 429s: 0. ACK + Reconnecting screenshot taken on a later alert (the first ACK click only opened the classify dialog) |
| 4 (AC4) | New SOS: **Police** tile → **Traffic accident** (2 taps). Then **Cancel SOS** → confirm. Another SOS: in the console Dina acknowledges → dispatch → on scene → close | Request has `POLICE`/`TRAFFIC_ACCIDENT`. Cancel: "You cancelled this SOS.", badge Cancelled, indicator "Location sharing stopped", notification gone (`4000`). Second alert: the timeline ticks Acknowledged → Unit dispatched → On scene live, ends with "Your SOS is closed." + badge Closed; no reconnect after `4000` | Moaz (agent-driven via Playwright + adb; Moaz's confirmations where noted) | ✅. Police → Traffic accident (2 taps): alert hash `branch=POLICE`, `sub_type=TRAFFIC_ACCIDENT`. Cancel → confirm: "You cancelled this SOS.", badge Cancelled, "Location sharing stopped", logcat `closed (4000)` + `tracking service: stopped`, no "SOS active" notification left. Other alert: Dina Acknowledge (classify dialog) → Dispatch → On scene → Close: the app ticked Acknowledged 21:13 → Unit dispatched 21:13 → On scene 21:13 → Closed 21:13 live, "Your SOS is closed.", badge Closed, `4000`, service stopped, no reconnect afterwards |
| 5 (AC5) | `docker compose stop emergency`, then panic. Tap **Police 122**, return to the app, then `docker compose start emergency` | The direct-dial panel appears within 3 s ("We keep trying to send your SOS."), and `tel:122` / `123` / `180` open the dialer (the number pre-filled, not called). After the start: the same SOS lands (one alert in the console; `emergency:idem:*` has one key for it) and the screen switches to status | Moaz (agent-driven via Playwright + adb; Moaz's confirmations where noted) | ✅ after §5 #11. **First run failed:** panel ≈3 s, `tel:122` opened the dialer, but in the dialer the foreground service stopped (`TrackVisibilityUtils`) and Android **froze the process** 70 s later; the retries ended in `connectionError` and never reached the gateway; the SOS did not land → §5 #11. **Rerun (build with `a3d0ded`):** `emergency` stopped → hold done 21:39:13.9 → first `POST` 504 at +3.1 s, the panel ("We keep trying to send your SOS.") at ≈3 s; **Police 122** → dialer with **122 pre-filled, not called** (`P4-05-dialer-122.png`); in the dialer the service stayed and the `503` retries kept reaching the gateway; Back ×2 → app; `docker compose start emergency` at 19:40:02 → `201` at ≈19:40:32 (the 30 s back-off cap), status screen "Sharing your location". **1 alert, 1 `emergency:idem:*` key** pointing at it, 1 `sos received` log line |
| 5a | Same as 5, but **stay in the dialer** while `docker compose start emergency` runs; wait ~30 s with the emulator route playing, then return to the app | The console already shows the alert **and live points** before you return (tracking starts with the `201`, not with the screen); on return the status screen shows "Sharing your location" | Moaz (agent-driven via Playwright + adb; Moaz's confirmations where noted) | ✅ (build with `a3d0ded`). Stayed in the dialer; `emergency` started 19:42:29; console row at **19:42:41** (app still in the dialer); trail `LLEN` 4 → 12 between 19:42:51 and 19:43:15 with the dialer on top; console marker moving. Back to the app: status screen, "Sharing your location" |
| 5b | Sign out, sign in as **Ali** (UNVERIFIED), SOS bar → panic | Ali can send; the console shows KYC unverified | Moaz (agent-driven via Playwright + adb; Moaz's confirmations where noted) | ✅. Ali (UNVERIFIED) signed in through the app; hub says "SOS works now."; SOS bar → panic → `201` (511 ms) → status screen. Console drawer: **"ID not verified"** |
| 5c | On an active alert: **Record 10 s voice note** → allow the mic → wait 10 s | "Voice note sent". Console drawer `audio-player` plays it (or `GET /api/emergency/{id}` as Dina → `audio_url`) | Moaz (agent-driven via Playwright + adb; Moaz's confirmations where noted) | ✅. Record 10 s voice note → mic dialog → While using the app → "Recording… 7 s" → **"Voice note sent"** (`audio-url` 200, presigned `PUT`, `audio` 204). Console drawer `audio-player`: duration **10.2 s**, played 2.46 s in 2.5 s, no media error, source MinIO (`localhost:9000`). The emulator mic recorded silence/host audio (expected). Note: a drawer already open when the note arrives keeps "Audio not available" until reopened (§6) |
| 6 (AC6) | `VOICE_PROVIDER=webrtc docker compose up -d emergency`; check with `docker compose exec -T emergency printenv VOICE_PROVIDER`. Emulator: Extended controls → Microphone → enable **"Virtual microphone uses host audio input"**. Active alert on the phone; Dina → **Call citizen** | Sheet "Dispatcher calling" with vibration → **Answer** → allow the mic → two-way audio ≥ 20 s, timer counting, Mute / Speaker work. Hang up from the phone once, from the console once. Console shows COMPLETED with a duration. One more call → **Decline** → console "No answer" (no offer after the decline). Switch back: `docker compose up -d emergency`. If the emulator carries no audio, use a real phone (see §10) and say which | Moaz (agent-driven via Playwright + adb; Moaz's confirmations where noted) | ✅ (build with `be97438` + `a3d0ded`). `VOICE_PROVIDER=webrtc` → `printenv` = `webrtc`. App on the **home tab**; Dina → Call citizen: the app **opened `Your SOS` with the "Dispatcher calling" sheet by itself** (§5 #8). Emulator: virtual microphone = host audio (enabled by Moaz). Answer via adb. **Moaz confirmed two-way audio ≥ 20 s.** Call 1, hang up from the app: QUEUED 19:50:13.073 → RINGING 13.078 → IN_PROGRESS 28.947 → **COMPLETED 19:52:07.731**, console "Call ended · 98 s". Call 2, hang up from the console: RINGING 19:52:39.682 → IN_PROGRESS 46.104 → **COMPLETED 19:53:13.791**, console "27 s". Call 3, Decline: RINGING 19:53:40.274 → **NO_ANSWER (reason DECLINED) 19:53:45.283**, console "No answer"; the console's outgoing frames (types only, hooked in the page) were `call.offer` + 7 `call.ice` at 19:53:40.53–40.66 (while ringing) and **nothing after the decline**. The emulator carried the audio; no real phone needed. Switched back: `docker compose up -d emergency` → `printenv` = `fake` |
| 6b | Logs: `docker compose logs emergency gateway \| grep -E "\+20[0-9]{9}\|eyJ\|a=candidate\|v=0" \| wc -l` and the same grep on `adb logcat -d` | `0` both | Moaz (agent-driven via Playwright + adb; Moaz's confirmations where noted) | ✅. `docker compose logs emergency gateway \| grep -cE …` → **0**. `adb logcat -d \| grep -cE …` → 6 raw matches, **all false positives**: libwebrtc `channel.cc` lines "Changing state, recv=0 send=0" (`recv=0` contains `v=0`); with `(^\|[^a-z])v=0` instead of `v=0` → **0**, and SDP/ICE markers (`o=-`, `m=audio`, `ice-ufrag`, `ice-pwd`, `candidate:`) → **0**. App `[CityPulse]` log capture → 0; browser console log → 0 |
| 7 (AC7) | Screenshots (light, no real names or numbers) to `docs/m3/reports/assets/`: `P4-05-sos.png`, `P4-05-subtypes.png`, `P4-05-direct-dial.png`, `P4-05-status-ack-reconnecting.png` (ACKNOWLEDGED during the step 3 gap), `P4-05-incoming-call.png`, `P4-05-in-call.png`, `P4-05-sos-ar.png` (emulator language Arabic) | 7 files, checked | Moaz (agent-driven via Playwright + adb; Moaz's confirmations where noted) | ✅. `P4-05-sos.png`, `P4-05-subtypes.png`, `P4-05-direct-dial.png`, `P4-05-status-ack-reconnecting.png` (ACKNOWLEDGED + Reconnecting during a short cut), `P4-05-incoming-call.png`, `P4-05-in-call.png`, `P4-05-sos-ar.png` (device locale `ar-EG` via `cmd locale set-device-locale`, then back to `en-US`; retaken after §5 #12) + `P4-05-dialer-122.png`. Each file opened and checked: no real name, phone number, token or coordinates |

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | `dart run build_runner build --delete-conflicting-output` exits 64 | `build_runner` 2.17.1 (pinned) removed the flag | Used `dart run build_runner build` (the card's §5 command and CLAUDE.md §8), which succeeds. The brief's command should drop the flag |
| 2 | Generated code missing at first run | Fresh branch; `*.g.dart` is gitignored (§11) | `flutter pub get && dart run build_runner build` |
| 3 | `const new._(…)` rejected by the builders | The Dart 3.14 `new` constructor syntax does not allow `.` before the name | `const new _(…)` |
| 4 | "Tried to modify a provider while the widget tree was building" | `resetIfDone()` was called in `initState` | Moved it to the post-frame callback |
| 5 | Widget tests: a server close never reached the controller, and `_stop()` hung | `StreamSubscription.cancel()` futures complete on the root-zone microtask queue, which `testWidgets`' fake async does not drain (`WsClient._teardown` awaits one) | Test harness `serverCloses(tester, code)` runs real async once (`tester.runAsync`). The controller no longer **awaits** GPS-subscription or socket cancels in `_stop()` (on a device the platform side may answer late too) |
| 7 | Tracking began only when the status screen was first built (found in self-review) | The alert controller was created by the screen; with the app in the dialer (AC5) or the SOS screen gone, no frame builds it | `SosSendController` reads `sosAlertControllerProvider(id)` on `SosDelivered`; widget test added |
| 6 | Panic hold did not fire in widget tests | The hold animation starts on the next frame | `holdPanic` pumps one frame first (same as `cp_sos_widgets_test`) |
| 8 | **Found in the live check** (architect fix, was §6 #3): a dispatcher call while the citizen was on another tab only vibrated; the sheet showed on return to the status screen | The sheet lives on the status screen and nothing navigated there on `call.incoming` | The alert controller publishes the ring (`SosIncomingCalls`); `app.dart` calls `openAlertOnIncomingCall`, which opens `/sos/alert/:id` unless it is already shown. Widget tests from `/home` and `/sos`, plus "no navigation when already there". Live: row 6 from the home tab. Commit `be97438` |
| 9 | **Found in the live check** (row 1): no "SOS active · Sharing your location…" notification, although the service was in the foreground | The service starts when the attempt begins (D2), before the notification dialog is answered; Android drops a notification posted while `POST_NOTIFICATIONS` is denied, and nothing posted it again | `ForegroundTracking` remembers the shown text and calls `update` once the permission comes back granted (`flutter_foreground_task` `updateService` → `notify`). Unit tests: grant → posted again; refusal → nothing. Live: row 1 rerun shows the notification. Commit `29342d0` |
| 10 | **Found in the live check** (row 2): the SOS went out with the emulator's stale cached location (a point in California), 2 s after the hold; the console drawer showed that point as the alert's location, then the track jumped to Cairo | R2's last fallback: no fix ≤ 10 s old (nothing was listening to GPS before the hold), the fresh fix did not come within 2 s, so the platform's last-known fix "whatever its age" was used | The SOS screen warms GPS up once location is granted (`SosFixSource.warmUp()`, same 3 s stream settings as tracking; on Android one shared platform stream that stops with its last listener); `lastKnown()` returns the newer of the warm fix and the platform cache by fix time, so the ≤ 10 s rule finds a recent fix. Unit tests (warm beats stale, cache beats older warm, stop cancels) + widget tests (warm-up after the grant, none when refused, stopped on leave). Live: rerun — no locate pause, first point in Cairo. Commit `221023a` |
| 11 | **Found in the live check** (row 5): in the dialer the SOS retries stopped reaching the server (`connectionError`), and the SOS never landed after `emergency` came back | `flutter_foreground_task` 11.0.3 with `stopWithTask: true` installs `TrackVisibilityUtils`, which **stops the service as soon as no activity is resumed** (any app switch, not only a task swipe); Android then froze the process (`freezing … com.citypulse` 70 s later). This also broke tracking in the background (R4, D1) | `stopWithTask` left unset in `ForegroundTaskOptions`, so the manifest's `android:stopWithTask="true"` applies: only removing the task stops the service (D1 unchanged). Test: the options leave `stopWithTask` unset and `allowAutoRestart` false. Live: rows 5 and 5a rerun — the service stays in the dialer, retries go on, alert + live points arrive while in the dialer. D1 checked live on the final build (`4872d43`): SOS → "SOS active" in the shade → Home for 80 s: service still running, trail 9 → 37 (one point / 3 s), no process freeze → swipe from recents: service and notification gone, trail stops (41 → 41 in 9 s). Commit `a3d0ded` |
| 12 | **Found in the live check** (row 7, Arabic): the branch-tile chevrons pointed right (backwards) in RTL; the status screen's back arrow pointed the wrong way too | Phosphor's caret/arrow `IconData` have `matchTextDirection: true`; the code also picked the left/right icon by direction, so RTL flipped them twice | Always `caretRight` / `arrowLeft`; Flutter mirrors them. Widget tests in `en` and `ar` for both. Live: `P4-05-sos-ar.png` retaken. Commit `4872d43` |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | **D1:** GPS and the tracking socket run in the main isolate; the foreground service only holds the process (`stopWithTask`). **Swiping the app away from recents ends tracking**; locking the screen or switching apps does not | A citizen who kills the app stops sharing until they open it again (`/sos` re-attaches) | Accepted for M3 (the call peer needs the same isolate). A `TaskHandler` isolate with its own socket and token is a later option |
| 2 | ~~Live behaviour not verified~~ — **done**: verified live in §4b (2026-12-08), with the fixes of §5 #9–#12 | — | — |
| 3 | ~~Call sheet only on the status screen~~ — **moved to §5 #8** (fixed in the live check, `be97438`) | — | — |
| 4 | The SOS bar opens `/sos`, which shows the SOS screen for a moment before re-attaching to the active alert | Cosmetic | — |
| 5 | ~~On-device `201` time not measured~~ — **done**: §4b row 2 and §10 | — | — |
| 6 | After §5 #10, a hold made **before the first warm-up fix** (cold GPS in the first seconds after opening the SOS screen) still falls back to the platform's last-known fix whatever its age (R2), and the request has no fix-age field, so the dispatcher cannot tell a stale point | Rare on a phone that already had a fix; the live track corrects it within one 3 s tick, but the alert's stored location stays the stale point | Architect: either wait for a fresh fix when the cached one is older than N minutes (direct-dial panel meanwhile, like "no fix"), or add an optional `fix_age_s` to `LocationIn` (contract change — not done here) |
| 7 | `201` answer times over the 7 live sends: 332, 640, 325, 151, 61, 511, 363 ms. Both panic-hold row-2 runs were < 500 ms, but the Police send right after a reinstall + location grant (640 ms) and Ali's first send after sign-in (511 ms) were above | QA 5.1 is met on the measured panic path; first sends on a cold connection can exceed 500 ms on the emulator (the server handled the first SOS in 14.5 ms, so the rest is gateway + `adb reverse` + emulator network) | Measure on a real phone over Wi-Fi in P7 (load / QA 5.1 evidence) |
| 8 | ~~On the AC5 path the SOS landed ≈30 s after `emergency` came back (the retry back-off had reached its 30 s cap)~~ — **fixed in P4-06 (PR #54)** (`edc09c4`: SOS retry cap 10 s) | The citizen waits up to 30 s more after the server is back; the direct-dial panel is on screen meanwhile | As specified (R3 / §18 cap 30 s). Architect may want a lower cap for SOS only |
| 9 | ~~Same RTL double flip as §5 #12 in the civic feature: `features/civic_report/presentation/screens/report_category_step.dart:46` picks `caretLeft` in RTL~~ — **fixed in P4-06 (PR #54)** (`c575c35`) | Category chevrons point backwards in Arabic | Not P4-05 scope; one-line fix like `4872d43` in a civic task |
| 10 | ~~Console (P4-04): a drawer that is already open when the voice note arrives keeps "Audio not available" until it is closed and reopened~~ — **fixed in P4-06 (PR #54)** (`3306ce5`: the attach publishes `alert.updated`) | The dispatcher may miss a new voice note | Web: refetch the alert (or patch `audio_url`) on the `alert.updated` that carries the audio |
| 11 | §4b row 3's `adb reverse --remove tcp:8080` does not cut an **open** WebSocket (only new connections), and airplane mode does not affect `adb reverse` | The step does not create the gap it describes | Use `adb reverse --remove-all && adb reconnect` (as done here) or a real phone's airplane mode over Wi-Fi |

## 7. Manual human steps needed
- [x] Moaz: run §4b on this branch, save the 7 screenshots, and fill in the rows before the merge.
- [x] Moaz: for AC6, switch `VOICE_PROVIDER=webrtc` and switch it back afterwards.
- [x] Youstina: push the branch and open the PR when the architect says go; paste the CI checks in §4.

## 8. Contract & architecture checks
- [x] Endpoints, fields and codes match `openapi-emergency.json` / §19.4–§19.8 / P4-02/P4-03 §10. Nothing was invented; gaps are listed in §9
- [x] `tool/check_layers.sh` passes; `domain/` imports only pure Dart (`core/location/geo_point.dart`, `core/network/problem.dart`, `core/realtime/backoff.dart` are pure)
- [x] No secrets or PII: logs carry counts, codes and ms only. Nothing logs SDP or candidates. `toString` hides coordinates, URLs and keys. Fixtures use synthetic UUIDs and a Cairo point
- [x] OpenAPI: no route changed
- [x] Design System: tokens only (`no_raw_colors_test` passes); ≥ 64 dp tested for the branch tiles, the 3 direct-dial buttons and Answer (other SOS buttons use the same 64 dp `SizedBox`); TalkBack labels; RTL test; no looping animation
- [x] No AI attribution in any commit
- [x] Commits authored by `YoustinaM`

## 9. Proposed design changes / contract gaps (for the architect)
| # | Gap / proposal | Reason | Affected docs |
|---|---|---|---|
| 1 | A citizen has no read for a **final** alert: `GET /{id}` is DISPATCHER/MANAGER only, and `/mine/active` answers `204` once the alert is final | After a cold start once the alert has ended, the app cannot show "Closed / Cancelled / False alarm"; it shows the SOS screen. Proposal: `GET /mine/{id}` (owner, AlertView) or a `last_final` in the `204` | architecture §19.5, SAD Table 4.5 |
| 2 | No push for an incoming call | The sheet only appears while the app process and socket are alive (foreground or backgrounded with the service). Proposal (later): a `CALL_INCOMING` FCM data message | §19.8, ADR-011 |
| 3 | `status` frames carry no `seq` | The app orders them by arrival and fills gaps from `GET /mine/active` on resume. Fine today (one socket); adding `seq` would make the order explicit | §19.8, Table 4.6 |
| 4 | Card R4 says `4403`/`4404` → "stop tracking, show the error"; the brief says "re-read `GET /mine/active`" | Both done: re-read first; `200` with another id → re-attach; `204` → "This alert has ended." | card R4 |
| 5 | `LocationIn.accuracy_m` is **required**, so the card's `413` path ("drop optional fields (`sub_type`, `accuracy_m` rounding)") can only round it | Implemented as: drop `sub_type`, round `accuracy_m`, same key (413 is checked before idempotency) | card R3 |
| 6 | **D2:** the foreground service starts when the attempt **begins** (text "Sending your SOS…"), not after the `201` | Android 12+ refuses a foreground-service start from the background, and on the AC5 path the app is in the dialer when the `201` arrives. If the attempt is refused, the service stops | card R4 |
| 7 | **D3:** `/mine/active` runs alongside the SOS screen instead of before it | A slow or down API never delays the panic button; `POST /sos` re-attaches with `200` anyway | card R1 |
| 8 | The brief's `build_runner build --delete-conflicting-output` fails on the pinned `build_runner` 2.17.1 | The flag was removed upstream | Task template / prompts: use `dart run build_runner build` |

## 10. Notes for the next task / reviewer (P7-01, P7-05, Gate G5)

### Demo on the emulator
1. `docker compose up -d --build && make smoke && make seed && make android-ports`.
2. `cd frontend/mobile && flutter run --dart-define-from-file=env/local.json`.
3. Emulator location inside Cairo (Extended controls → Location; Routes for a moving track).
4. Sign in as Sara (VERIFIED) or Ali (UNVERIFIED: SOS works, D6-3).
5. For the call: `VOICE_PROVIDER=webrtc docker compose up -d emergency` and "Virtual microphone uses host audio input". With `VOICE_PROVIDER=fake` the app gets **no** `call.incoming`; that is normal.

### Demo on a real phone
- **USB:** `make android-ports` (`adb reverse` 8080 + 9000) + `env/local.json`. Nothing else changes. This is the most reliable path for real call audio.
- **Same Wi-Fi without USB:**
  - Put the laptop's LAN IP in `env/lan.json` (`API_BASE_URL` / `WS_BASE_URL`).
  - Run the stack with `compose.demo.yaml` so `STORAGE_PUBLIC_ENDPOINT` is the LAN IP (voice note `PUT`).
  - `flutter run --dart-define-from-file=env/lan.json`.
  - The debug build allows cleartext to the LAN IP (debug `network_security_config`).
  - The browser console must be on `http://localhost` (secure context for the mic), i.e. on the laptop itself. Same-network peers need no TURN (ADR-011).

### Android permissions and when they are asked
| Permission | When | If refused |
|---|---|---|
| Location (fine, **while in use**) | When the SOS screen opens (system dialog; the screen is the explanation) | The SOS still works: the direct-dial panel shows at once and the SOS waits for the first fix. A banner says "Location is off…" |
| Notifications (Android 13+) | Right **after** the first `POST /sos` has gone out, not awaited | The service still runs (the notification is hidden) |
| Microphone (`RECORD_AUDIO`) | On **Answer** (call) or on **Record 10 s voice note** | Call → `call.reject` + "Microphone access is needed…"; voice note → "Microphone access is off…" |
| Background location | **Never asked** | A `location` foreground service started while the app is visible may read location in the background with while-in-use permission. The service starts only if location is already granted (Android 14 requires it) |

`CALL_PHONE` is not used: direct dial opens the dialer with the number (`tel:`), and the user presses call.

### Measured on-device `201` time
**325 ms** (panic hold, §4b row 2 rerun on the fixed build; first run 332 ms), emulator `Medium_Phone_API_37.0` over `adb reverse` to the local stack. The console showed the alert 87 ms after the `201` (117 ms in the first run). All 7 live sends: 61–640 ms (§6 #7). The app logs `[CityPulse] sos: RECEIVED answer in N ms`: request → response of the successful `POST /sos`, with no ids.

### `integration_test` hooks (ValueKeys)
| Screen | Keys |
|---|---|
| SOS | `sos-screen`, `sos-panic` (hold the inner `cp-panic-circle` ≥ 1 s), `sos-branch-POLICE` / `-AMBULANCE` / `-FIRE`, `sos-subtype-<CODE>` (e.g. `sos-subtype-TRAFFIC_ACCIDENT`), `sos-location-off`, `sos-send-<phase>` (`locating` / `waitingForFix` / `sending` / `rejected`) |
| Direct dial | `direct-dial-panel`, `direct-dial-122` / `-123` / `-180`, `direct-dial-open` (status app bar) |
| Status | `sos-status`, `sos-status-badge-<STATUS>`, `sos-status-headline`, `sos-tracking-<sharing\|reconnecting\|noGps\|stopped>`, `sos-timeline`, `sos-cancel`, `sos-cancel-confirm`, `sos-cancel-keep`, `sos-cancel-refused`, `sos-voice-record`, `sos-voice-recording`, `sos-voice-uploading`, `sos-voice-sent`, `sos-voice-failed`, `sos-voice-retry`, `sos-home`, `sos-status-back` |
| Call | `call-sheet`, `call-answer`, `call-decline`, `call-timer`, `call-mute`, `call-speaker`, `call-hangup` |

### Test harness
`test/features/sos/sos_harness.dart` → `SosHarness().pump(tester, initial:, locale:)` overrides every SOS provider:

| Field / helper | What it is |
|---|---|
| `repo` | `FakeSosRepository`; script with `sendReplies` / `activeReplies` / `cancelReplies` / …; set `defaultActive` |
| `fixes` | `FakeFixSource` |
| `service` | `FakeForegroundPlatform`; its `notificationAnswer` never completes |
| `gps` | Stream controller; push fixes with `emitFix()` |
| `connections`, `socket`, `sent` | `FakeConnection` per (re)connect |
| `serverReady(tester, lastSeq:)`, `serverSends`, `serverCloses(tester, code)` | Play the server |
| `peers`, `ringer`, `recorder`, `uploader`, `dialed` | Fake call, voice-note and dialer pieces |
| `finish(tester)` | Disposes the kept-alive controllers (call it at the end of each test) |

### Code entry points
- `SosSendFlow`, `TrackingSession`, `CallSession` and `VoiceNoteFlow` are pure Dart and reusable by P7 load or demo scripts.
- The 3 s cadence is `SosTiming.gpsEvery`.
