# P4-05 — Completion Report

| Field | Value |
|---|---|
| Task | P4-05 — Mobile SOS: panic hold + branches/sub-options, `< 10 KB` send with one key, `503` direct-dial (122/123/180), foreground GPS every 3 s over WebSocket with `gps_batch` after reconnect, status screen, cancel, 10 s voice note, incoming-call sheet + `flutter_webrtc` |
| Member | Youstina Mamdouh (`YoustinaM`) |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `feat/P4-05-mobile-sos` @ `b9c703a` (+ this report update) |
| PR | #47 https://github.com/Moaz-Waell/CityPulse/pull/47 |
| Rebased on `origin/dev` at | `c186dd2` (P4-04 #46; `dev` has P4-01 A+B, P4-02, P4-03, P4-04) |
| Overall status | ⚠️ Complete offline, PR CI green; AC2–AC7 pending — live check by Moaz |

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

### Out-of-scope edits
None.
- The plan listed `test/app/router/app_router_test.dart` for overrides, but it was **not needed**. `SosScreen` ignores a failed `/mine/active` and a missing location plugin, and the existing router tests still pass.
- `lib/core/location/location_service.dart` was not touched: last-known and the 2 s fix live in `features/sos/data/sos_location.dart`.

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ | §4: format 0 changed, `build_runner build` OK, analyze "No issues found!", **810 tests passed** (123 new), `check_layers: OK (29 domain files)` |
| AC2 | pending — live check by Moaz | §4b step 2 |
| AC3 | pending — live check by Moaz | §4b step 3 |
| AC4 | pending — live check by Moaz | §4b step 4 |
| AC5 | pending — live check by Moaz | §4b step 5 |
| AC6 | pending — live check by Moaz | §4b step 6 |
| AC7 | pending — live check by Moaz | §4b step 7 |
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

### 4b. Live verification by proxy (D-M3-22) — **all pending — live check by Moaz**
Youstina's laptop has 8 GB RAM, so per the architect's rule nothing live was run here. Moaz: check out `feat/P4-05-mobile-sos`, run the steps below and paste the results into this table (or into a PR comment that Youstina copies in) before the merge. Never log or screenshot a real phone number, token or SDP.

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
| 1 | On the first SOS screen open, Android asks for location → **While using the app**. After the first send, Android 13+ asks for notifications → Allow | The location dialog appears on open. The notification dialog appears **after** the send started; the SOS does not wait for it. A notification "SOS active · Sharing your location with the dispatcher" appears | Moaz | pending — live check by Moaz |
| 2 (AC2) | Hold the red button 1 s | The status screen opens. Console row < 1 s (P4-04 `cp:alert-visible` mark, or `GET /api/emergency/active`). Logcat: `[CityPulse] sos: RECEIVED answer in N ms`. Record **N** (must be < 500). Then Extended controls → **Routes**: load a short Cairo route, speed ×1, **Play** | Console track grows by one point about every 3 s; app indicator "Sharing your location" | Moaz | pending — live check by Moaz |
| 3 (AC3) | While the route plays: `adb reverse --remove tcp:8080` (or airplane mode) for 30 s, then `make android-ports` (or airplane off). Before and after, run `docker compose exec redis redis-cli -a "$(cat infra/secrets/redis_password)" LLEN emergency:trail:<id>` | During the gap: indicator "Reconnecting…"; console shows signal lost after ~15–20 s. After restore: logcat `tracking: ready (…)`; the trail grows by about 10 buffered points in one go (`gps_batch`), then +1 every 3 s; the console shows signal back (the service does not log `gps_batch`; the `LLEN` jump is the evidence) | Moaz | pending — live check by Moaz |
| 4 (AC4) | New SOS: **Police** tile → **Traffic accident** (2 taps). Then **Cancel SOS** → confirm. Another SOS: in the console Dina acknowledges → dispatch → on scene → close | Request has `POLICE`/`TRAFFIC_ACCIDENT`. Cancel: "You cancelled this SOS.", badge Cancelled, indicator "Location sharing stopped", notification gone (`4000`). Second alert: the timeline ticks Acknowledged → Unit dispatched → On scene live, ends with "Your SOS is closed." + badge Closed; no reconnect after `4000` | Moaz | pending — live check by Moaz |
| 5 (AC5) | `docker compose stop emergency`, then panic. Tap **Police 122**, return to the app, then `docker compose start emergency` | The direct-dial panel appears within 3 s ("We keep trying to send your SOS."), and `tel:122` / `123` / `180` open the dialer (the number pre-filled, not called). After the start: the same SOS lands (one alert in the console; `emergency:idem:*` has one key for it) and the screen switches to status | Moaz | pending — live check by Moaz |
| 5a | Same as 5, but **stay in the dialer** while `docker compose start emergency` runs; wait ~30 s with the emulator route playing, then return to the app | The console already shows the alert **and live points** before you return (tracking starts with the `201`, not with the screen); on return the status screen shows "Sharing your location" | Moaz | pending — live check by Moaz |
| 5b | Sign out, sign in as **Ali** (UNVERIFIED), SOS bar → panic | Ali can send; the console shows KYC unverified | Moaz | pending — live check by Moaz |
| 5c | On an active alert: **Record 10 s voice note** → allow the mic → wait 10 s | "Voice note sent". Console drawer `audio-player` plays it (or `GET /api/emergency/{id}` as Dina → `audio_url`) | Moaz | pending — live check by Moaz |
| 6 (AC6) | `VOICE_PROVIDER=webrtc docker compose up -d emergency`; check with `docker compose exec -T emergency printenv VOICE_PROVIDER`. Emulator: Extended controls → Microphone → enable **"Virtual microphone uses host audio input"**. Active alert on the phone; Dina → **Call citizen** | Sheet "Dispatcher calling" with vibration → **Answer** → allow the mic → two-way audio ≥ 20 s, timer counting, Mute / Speaker work. Hang up from the phone once, from the console once. Console shows COMPLETED with a duration. One more call → **Decline** → console "No answer" (no offer after the decline). Switch back: `docker compose up -d emergency`. If the emulator carries no audio, use a real phone (see §10) and say which | Moaz | pending — live check by Moaz |
| 6b | Logs: `docker compose logs emergency gateway \| grep -E "\+20[0-9]{9}\|eyJ\|a=candidate\|v=0" \| wc -l` and the same grep on `adb logcat -d` | `0` both | Moaz | pending — live check by Moaz |
| 7 (AC7) | Screenshots (light, no real names or numbers) to `docs/m3/reports/assets/`: `P4-05-sos.png`, `P4-05-subtypes.png`, `P4-05-direct-dial.png`, `P4-05-status-ack-reconnecting.png` (ACKNOWLEDGED during the step 3 gap), `P4-05-incoming-call.png`, `P4-05-in-call.png`, `P4-05-sos-ar.png` (emulator language Arabic) | 7 files, checked | Moaz | pending — live check by Moaz |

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

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | **D1:** GPS and the tracking socket run in the main isolate; the foreground service only holds the process (`stopWithTask`). **Swiping the app away from recents ends tracking**; locking the screen or switching apps does not | A citizen who kills the app stops sharing until they open it again (`/sos` re-attaches) | Accepted for M3 (the call peer needs the same isolate). A `TaskHandler` isolate with its own socket and token is a later option |
| 2 | Live behaviour (permissions dialogs, foreground service on Android 14, real WebRTC audio, `record` on the emulator) is not verified | AC2–AC7 open | §4b by Moaz |
| 3 | The call sheet shows only on the status screen. If the citizen is on another tab while an alert is active, `call.incoming` is handled (ringing vibrates) but the sheet appears only when they return to the status screen | A missed call → NO_ANSWER after 30 s | P7 polish: navigate to the status screen on `call.incoming` |
| 4 | The SOS bar opens `/sos`, which shows the SOS screen for a moment before re-attaching to the active alert | Cosmetic | — |
| 5 | Not measured offline: the on-device `201` time (QA 5.1) | §10 needs the number | Moaz records N in §4b step 2 |

## 7. Manual human steps needed
- [ ] Moaz: run §4b on this branch, save the 7 screenshots, and fill in the rows before the merge.
- [ ] Moaz: for AC6, switch `VOICE_PROVIDER=webrtc` and switch it back afterwards.
- [ ] Youstina: push the branch and open the PR when the architect says go; paste the CI checks in §4.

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
Pending (Moaz, §4b step 2). The app logs `[CityPulse] sos: RECEIVED answer in N ms`: request → response of the successful `POST /sos`, with no ids.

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
