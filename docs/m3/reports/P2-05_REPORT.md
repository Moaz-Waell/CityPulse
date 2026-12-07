# P2-05 — Completion Report

| Field | Value |
|---|---|
| Task | P2-05 — Mobile onboarding B: guided ID scan, blink selfie, presigned uploads, KYC status, token refresh, push registration |
| Member | Zeyad (`zeyadx911`) |
| Agent / model | Claude Code — Opus |
| Branch | `feat/P2-05-onboarding-kyc-capture` @ `49e54df` (+ this report commit) |
| PR | #30 (open) |
| Rebased on `origin/dev` at | `e6f9428` (P2-04 merged, PR #29) |
| Overall status | ✅ All 15 live rows pass (recheck 2026-12-07 by Moaz on a USB phone, row 15 on the emulator) after the camera fixes (`f2f8575`, `6651b40`) and the push-registration fix (`49e54df`), all fixed by Moaz; AC1–AC5 ✅; AC6 = PR #30 CI |

## 1. Summary
- **The e-KYC flow is built under `features/onboarding/kyc`.** Its steps are intro → ID front → ID back → blink selfie → review (retake any photo) → upload and submit → status screen. The first `GET /kyc/status` on the intro routes PENDING to the status screen and VERIFIED to a refresh followed by home.
- **New design-system overlay, `CpGuidedCameraOverlay`.** It has an ID-1 card frame or a selfie oval, a live hint chip, a green frame when the checks pass, and an 80 dp shutter.
- **Live frame checks** run on a ≤160 px luma downscale of the preview stream: darkness (mean), blur (Laplacian variance) and motion between frames. The ID screen auto-captures after 600 ms steady.
- **Photo handling.** Each still is re-checked (≥1280 px long side), compressed (bounding box 1920×1080, JPEG 80, EXIF dropped and verified), and kept in memory only. Raw camera files go to `<temp>/kyc_capture/`, which is deleted after each photo, on cancel and when the intro opens.
- **Uploads go straight to storage.** They use a plain Dio with no Authorization header and exactly the returned headers. Network errors get 2 retries; a storage 403 gets new URLs once. Submit handles 409/403/422/503 as the task's R4 requires, and a 202 is followed by `SessionController.refresh()` once.
- **Blink liveness** uses an ML Kit state machine (eyes below 0.3, then above 0.7 within 10 s, then 1 s with eyes open). The status screen polls every 3 s, then every 10 s after 30 s. A KYC push polls at once. On VERIFIED it calls `refresh()` once and checks the claim before going home.
- **Push registration** sends `PUT /me/devices` on sign-in, restore and token refresh. On logout it sends `DELETE` before the session is cleared, through a new before-sign-out hook. Without Firebase it makes no calls.

## 2. Files created / edited
| Path (under `frontend/mobile/`) | Action | What changed |
|---|---|---|
| `lib/features/onboarding/kyc/domain/{kyc_models,kyc_repository,kyc_submit_flow,blink_detector,status_poll_policy,kyc_status_watcher}.dart` | created | Pure Dart: models, ports, the submit/retry flow, the blink state machine, the poll policy and the watcher |
| `lib/features/onboarding/kyc/data/{kyc_api_repository,kyc_temp_store,face_analyzer}.dart` | created | API adapter (`/api/identity/kyc*`), temp-file store, ML Kit face analyzer |
| `lib/features/onboarding/kyc/presentation/**` | created | Routes (`kycChildRoutes`), 3 controllers, 5 screens, camera host mixin, scaffold with the SOS bar, l10n helpers |
| `lib/core/design_system/components/cp_guided_camera_overlay.dart` | created | R2 overlay |
| `lib/core/design_system/dev_kit/dev_kit_screen.dart` | edited | Dev-kit section showing both overlay variants |
| `lib/core/media/{image_quality,guided_capture,image_compressor,presigned_uploader,camera_source}.dart` | created | Frame/still checks, the auto-capture tracker, compressor, presigned uploader, and a camera abstraction (fakeable) |
| `lib/core/notifications/{push_messages,push_registration}.dart` | created | Push gateway, KYC push events and device registration |
| `lib/core/notifications/push_bootstrap.dart` | edited | Exposes `pushAvailableProvider` |
| `lib/core/media/nv21.dart` | created (fix, Moaz) | `toNv21()`: one packed NV21 buffer from a 1-plane NV21 or 3-plane YUV_420_888 frame, honouring `rowStride`/`pixelStride` |
| `lib/core/media/camera_source.dart` | edited (fix, Moaz) | One stream with a swappable handler + raw-frame tick; every controller call checks it is still the live, initialised controller; idempotent `dispose()`; frame errors logged once by class name |
| `lib/features/onboarding/kyc/presentation/controllers/kyc_camera_controller.dart` | created (fix, Moaz) | `KycCamera`: the flow's one camera (leases, serialized open/close, lens reuse, awaited dispose, lifecycle, 3 s no-frames watchdog) |
| `lib/features/onboarding/kyc/presentation/{widgets/kyc_camera_host,screens/kyc_id_capture_screen,screens/kyc_selfie_screen}.dart` | edited (fix, Moaz) | Screens hold a lease instead of a controller; selfie holds one face analyzer, own-clock 10 s window, failure counter |
| `lib/core/notifications/push_registration.dart` | edited (fix, Moaz) | Failed `PUT /me/devices` retried (5/15/30/60 s); sign-out DELETEs the current token even if no PUT succeeded |
| `test/core/media/nv21_test.dart`, `test/features/onboarding/kyc/presentation/kyc_camera_flow_test.dart` | created (fix, Moaz) | §4 |
| `test/features/onboarding/kyc/{kyc_fakes,kyc_test_app}.dart`, `test/core/notifications/push_registration_test.dart` | edited (fix, Moaz) | Fake camera event log / slow dispose / raw ticks; throwing + counting analyzer; push retry tests |
| `lib/core/l10n/app_en.arb`, `app_ar.arb` | edited | About 60 `kyc*`/`push*` keys appended at the end (EN + AR); `flutter gen-l10n` run |
| `ios/Runner/Info.plist` | edited | `NSCameraUsageDescription` now covers the ID photos and the live selfie |
| `test/**` (12 new files) | created | See §4; `test/helpers/fake_session.dart` edited (optional `overrides`) |
| `android/app/src/main/AndroidManifest.xml` | unchanged | CAMERA and POST_NOTIFICATIONS were already declared |
| `lib/app/router/app_router.dart` | edited (R8) | Only the `/onboarding/kyc` builder: `KycIntroScreen` with `routes: kycChildRoutes` (+ 2 imports, placeholder import removed) |
| `lib/features/onboarding/hub/presentation/kyc_placeholder_screen.dart` | deleted (R8) | P2-04 placeholder |
| `test/features/onboarding/hub/onboarding_hub_test.dart` | edited (R8) | Placeholder route replaced by the test file's own `stubRoute(…, 'KYC')` |
| `lib/core/l10n/app_en.arb`, `app_ar.arb` | edited (R8) | Removed `onboardingKycPlaceholderTitle`, `onboardingKycPlaceholderBody`, `onboardingBackToSteps` |

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| `lib/core/auth/session_controller.dart` | Approved by the member (option a). Adds `addBeforeSignOut(callback)` → remover. `logout()` runs these callbacks in order before anything is cleared, while the access token is valid. Each is capped at 3 s; errors are logged by class name only and sign-out always goes ahead. A forced sign-out (refresh rejected / 401) runs no callbacks. Needed for R7 ("DELETE before the session is cleared"). After the rebase on P2-04 the file has both `adoptSession` (P2-04) and `addBeforeSignOut` (P2-05); the rebase merged it without conflict. |
| `lib/app/app.dart` | Approved: one `ref.listen(pushOpenedEventsProvider, …)` line. It keeps device registration alive with the app and opens the status screen when a KYC notification is tapped. |
| `test/helpers/fake_session.dart` | `SessionHarness` takes optional provider `overrides` (test-only helper). |

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ | §4 (after the fixes): format exit 0, build_runner OK, analyze "No issues found!", 581 tests passed, check_layers OK |
| AC2 | ✅ | Tokens only (`no_raw_colors` test green); every string is in both ARB files (key-parity test green); RTL: `cp_guided_camera_overlay_test` "renders in RTL", `kyc_screens_test` "Arabic: rejection copy renders right-to-left" |
| AC3 | ✅ | Live recheck 2026-12-07 (§4b): sign-up → intro → ID front/back (synthetic card) → blink selfie → REJECTED **`ID_UNREADABLE`** (twice) → Try again with the demo card (Moaz's own photo, P2-02 tool) → **VERIFIED** (face distance 0.422) → `POST /auth/refresh` 200 → `/home`. Screenshots `P2-05-{intro,camera-denied,overlay-hint,notification-dialog,rejected,home}.png` (no card, no thumbnail, no phone number) |
| AC4 | ✅ | `mc ls`: 3 records × `{id_front,id_back,selfie}.jpg` under `kyc-private/{user_id}/{kyc_record_id}/`; gateway: 3 attempts, no image PUT through `/api` (only `PUT /me/devices`, `/me/address`); app logs p1–p6: 0 for `localhost:9000`, `X-Amz`, `kyc-private`, `+20`, `eyJ`, `APA91b`, `/cache/` (and the FCM prefix in p1–p3) |
| AC5 | ✅ | With `google-services.json`: device row after sign-up/sign-in; sign-out → `DELETE /me/devices/[REDACTED]` 204 before `/auth/logout`, row count 0 after sign-out; a registration that failed during an offline restore is retried and the sign-out DELETE is sent anyway (`49e54df`, first attempt ❌ before it). Verdict: `PUSH_PROVIDER=log` → worker line `push sent (log)` with `KYC_REJECTED` / `KYC_VERIFIED`. Without the file (emulator): app runs, 0 `/me/devices` calls |
| AC6 | ⏳ | Report written; PR #30 open, CI runs on this push (results to be pasted here) |

## 4. Verification commands — real results
```text
# after the live-check fixes (f2f8575, 6651b40, 49e54df), branch on origin/dev e6f9428 (P2-04)
cd frontend/mobile
flutter pub get                                   → Got dependencies!
dart format --set-exit-if-changed <files>         → exit 0, 160 files (tracked + new .dart, *.g.dart / gen/ excluded:
                                                    `git ls-files` list in batches of 40, as `dart format .` trips over build/)
dart run build_runner build --delete-conflicting-outputs → Built with build_runner/aot; OK
flutter analyze                                   → No issues found!
flutter test --exclude-tags golden                → 00:40 +581: All tests passed!
bash tool/check_layers.sh                         → check_layers: OK (14 domain files checked)
```
Tests added by the fixes (Moaz):
- `test/core/media/nv21_test.dart`: "three YUV_420_888 planes with padded rows (rowStride > width) and pixelStride 2 → packed Y, then V,U interleaved"; "three planes with pixelStride 1 (planar chroma) work too"; "one packed NV21 plane (what camera_android_camerax delivers) is passed through unchanged"; "one NV21 plane with padded rows is repacked"; "odd sizes round the chroma up"; "planes too short for the size, or a stride below the width → FrameFormatError (no out-of-range read)"
- `test/features/onboarding/kyc/presentation/kyc_camera_flow_test.dart`: "ID front and ID back share one back camera; the back screen gets the frames"; "ID back → selfie: the back camera is fully released before the front one opens"; "no preview frames for 3 s → \"camera not available\" + Try again, which opens it again"; "frames keep the watchdog quiet"; "app inactive → camera released; resumed → reopened and frames restart"; "leaving the flow (×) releases the camera"; "every analysis throws → after 10 s on its own clock: \"We didn't see a blink\" + Try again; Try again starts a new window"; "more than 30 failed analyses in a row → the same panel at once"; "a blink seen near the end of the window is not cut off while the eyes settle"; "one face analyzer for the whole selfie screen, never closed while frames stream"
- `test/core/notifications/push_registration_test.dart`: "a failed PUT (session restored offline) is retried until it succeeds"; "sign-out after a PUT that never succeeded still sends the DELETE, before the session is cleared"; "no PUT retries once the user has signed out"

Tests added after the first review:
- `kyc_screens_test` "no blink within 10 s → clear hint + Try again; shutter stays off; Try again restarts the blink check"
- `kyc_controllers_test` "503 with Retry-After → the controller waits what the server says, same kyc_record_id"
- `push_registration_test` "sign-up through adoptSession (null → user id) → exactly one PUT"
- `kyc_route_guard_test` (20 cases) now runs against P2-04's real `roleRedirect` (with `isPublicRoute`): all pass
New tests (R9):
- `test/core/media/{image_quality,image_compressor,presigned_uploader}_test.dart`
- `test/core/notifications/push_registration_test.dart`
- `test/core/design_system/components/cp_guided_camera_overlay_test.dart`
- `test/features/onboarding/kyc/domain/{blink_detector,kyc_submit_flow,kyc_status_watcher}_test.dart`
- `test/features/onboarding/kyc/data/kyc_api_repository_test.dart`
- `test/features/onboarding/kyc/presentation/{kyc_screens,kyc_controllers,kyc_route_guard}_test.dart`

**Compressor test limit (as agreed):** `flutter_image_compress` cannot run under `flutter test`. The test checks the arguments the plugin gets (quality 80, JPEG, `keepExif: false`, `autoCorrectionAngle: true`, and min sides computed so that the plugin's own scale rule `max(1, min(w/minW, h/minH))` gives ≤1920×1080 for portrait and landscape). It also checks our EXIF guard (`jpegHasExif` rejects output that still has APP1). The real output size and EXIF stripping on a device are checked in the live run.

Live commands: see §4b.

**PR CI:** PR #30 is open; its checks run on this push.

### 4b. Live verification
**Recheck 2026-12-07 by Moaz, after the fixes.** Stack = this branch (backend identical to `dev` @ `e6f9428`), already running: 8 services healthy, `SMOKE_STRICT=1 make smoke` → `smoke: done`. Device: USB phone **Realme RMX3840, Android 16 (API 36)**, app uninstalled first (fresh permission prompts), `adb reverse` 8080 + 9000; row 15 on the emulator `Medium_Phone_API_37.0` (API 37). Citizen = new test number +2010000003xx (signed up in the app). Synthetic card = `infra/seed/sample-images/synthetic_id_{front,back}_1.png`, demo card = P2-02 tool output from Moaz's own photo in `local/kyc-demo/` (never committed, never screenshotted); both shown on the laptop screen. OTPs read from the worker log, not recorded. App logs p1–p6 in a scratch folder outside the repo (the cable came off twice: `adb reverse` redone, logs continued in a new file). The previous run's results (emulator back camera ❌, phone selfie ❌) are in §6 #6–#7.

Builds: rows 1–13 ran on the build with `6651b40`; rows 14–15 on `49e54df`, which changes only `lib/core/notifications/push_registration.dart`.

Camera handover check: pass 1 (front → back → selfie → review → ×) ran in one app process (p2). The cable then came off and the app restarted (03:52:05). After that, **three complete flows ran back to back in one process** (p3): front → back → selfie → review → submit at 03:53, 03:54 and 03:56. Across p1–p6, 0 matches each for `E[/ ]flutter`, `EXCEPTION CAUGHT`, `setState() called after dispose`, `PlatformException`, `CameraException`, `Unhandled Exception`, `used after being disposed`, `releaseFlutterSurfaceTexture`, `face analysis failed`, `frame skipped` and `no preview frames` (p3/p5 are logcat captures, so the patterns cover both log formats).

| Step | Run by | Result | Evidence |
|---|---|---|---|
| Stack healthy; device ready; `make android-ports` | Moaz | ✅ | 8 services healthy, `smoke: done`; phone RMX3840 Android 16 via USB, `adb reverse` 8080 + 9000 (emulator API 37 for row 15) |
| In-app sign-up (P2-04) with the console OTP (read by the member, not recorded) → hub → address → "Verify identity" opens the KYC intro | Moaz | ✅ | `POST /signup` 201, `PUT /me/address` 200; `P2-05-intro.png` |
| ID front/back: hint chip reacts (dark / blurry / hold steady), frame turns green, auto-capture after ~600 ms | Moaz | ✅ | Lens covered → "More light needed" (`P2-05-overlay-hint.png`, finger only); synthetic front → green → auto-capture; **ID back preview opens by itself** on the same back camera and auto-captures (3 passes) |
| Selfie: no blink for 10 s → "We didn't see a blink…" + Try again; then blink → captured | Moaz | ✅ | Panel + Try again after 10 s without a blink; slow blink → still taken → Review; 0 `face analysis failed` lines. No face screenshot (by choice) |
| Synthetic card + live selfie → REJECTED (`FACE_MISMATCH` or `ID_UNREADABLE`, say which) | Moaz | ✅ | **`ID_UNREADABLE`**: 03:53 synthetic card → REJECTED; 03:54 (per Moaz) a card image without his face → REJECTED. Both have worker `kyc verdict` REJECTED and face distance `null` (the number check fails first). App: "We couldn't read your ID number…" + Try again (`P2-05-rejected.png`). The images stay only in the local dev stack's `kyc-private` |
| "Try again" with the demo card (P2-02 tool, own photo) → VERIFIED → token refreshed → `/home` | Moaz | ✅ | Worker `kyc verdict` VERIFIED, face distance **0.422** (≤ 0.6); `users.kyc_status` = VERIFIED; app `POST /auth/refresh` → 200 after the verdict, then Home (`P2-05-home.png`) |
| `mc ls` shows 3 objects under `kyc-private/{user_id}/{kyc_record_id}/` | Moaz | ✅ | `mc ls --recursive m/kyc-private` (UUIDs masked): `3 <uuid>/<uuid>/id_front.jpg`, `3 …/id_back.jpg`, `3 …/selfie.jpg` = 3 records (2 rejected + 1 verified) × 3 objects |
| Gateway access log: no image bytes through `/api` | Moaz | ✅ | 3 × `POST /kyc/upload-urls` 200 + `POST /kyc` 202; the only `PUT`s on `/api` are `/me/devices` and `/me/address`; the 9 image PUTs went to storage (`:9000`) |
| `flutter run` log grep: `localhost:9000`, `X-Amz`, `kyc-private`, `+20`, `eyJ`, FCM token prefix, `/cache/` → 0 each | Moaz | ✅ | 0 each in all six app logs (p1–p6, upload path included), + `APA91b` 0; FCM prefix 0 in p1–p3 (the citizen's token row is gone after sign-out, so p4–p6 rely on `APA91b`) |
| `kyc_capture` sits in the app cache dir and is empty after submit / after × (`adb shell run-as … ls -R cache`) | Moaz | ✅ | After a selfie: empty; after × on Review: `kyc_capture` removed, 0 `.jpg/.jpeg` in the app data; after submit: no `kyc_capture`, 0 JPEG files. It lives in `code_cache/` (§6 #8) |
| Selfie still ≥1280 px with the emulator front webcam at `ResolutionPreset.high` | Moaz | ✅ | Phone front camera: 1280×720 JPEG still (CameraX stream config), kept without a size Retake: long side exactly 1280, meets R3 |
| Camera permission denied once → "Allow camera access…" + Open settings | Moaz | ✅ | `P2-05-camera-denied.png`; Open settings → allow → Back: same app process, the camera reopened by itself (resume retry) |
| Android 13+: the notification dialog appears on the status screen | Moaz | ✅ | `P2-05-notification-dialog.png` ("Allow CityPulse to send you notifications?" over "Waiting for review") |
| AC5: device row after login, removed on logout; verdict as push or as the worker log line (`PUSH_PROVIDER=log`) | Moaz | ✅ | First try ❌: after an offline restore the PUT failed, was never retried, and sign-out sent no DELETE (§5 #11). After `49e54df`: offline restore → `push: register failed` → retried 5 s after the port came back → `PUT /me/devices` 204; sign-out → `DELETE /me/devices/[REDACTED]` 204 before `POST /auth/logout` 204; `device_tokens` for the citizen = **0** after sign-out; sign-in → PUT 204. Verdict: worker `push sent (log)`, templates `KYC_REJECTED` / `KYC_VERIFIED` |
| Without `google-services.json`: app runs, no `/me/devices` calls | Moaz | ✅ | Emulator, `flutter clean` + fresh install: `push disabled (google-services.json not configured)`; sign-in 200, sign-out 204; 0 `/me/devices` in the app log and at the gateway. File renamed back; `git status` clean for it |

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | The FCM token showed up in the app log on logout | `TraceInterceptor` logs `uri.path`, and `DELETE /me/devices/{fcm_token}` carries the token in the path | The DELETE goes through its own plain Dio (`pushDevicesDioProvider`) with an explicit Bearer + `X-Request-ID`, and logs `…/devices/<fcm_token>`. A test asserts the token is never logged. See §9 |
| 2 | Two taps on the same notification opened the screen only once | Riverpod drops equal `AsyncData` values (the same route string) | The stream emits `PushEvent` objects (identity equality) |
| 3 | The camera never opened in widget tests | `openCamera` called `setState` from `initState` | Deferred with `Future.microtask` + a `mounted` guard |
| 4 | Thumbnails failed with "Invalid image data" in tests | The fake compressor returned a non-decodable JPEG stub | It returns a valid 1×1 PNG |
| 5 | The review "Retake" target was not found by screen readers | The retake label was merged into the row's InkWell | Each thumbnail row is now one button labelled "Retake <photo>" |
| 6 | `flutter_image_compress` `minWidth/minHeight` are not a bounding box | The plugin scales by `max(1, min(w/minW, h/minH))` | `boundSide()` computes the min sides so that the result fits 1920×1080 for any orientation |
| 7 | Rebase on P2-04: conflicts at the end of `app_en.arb` / `app_ar.arb` | Both tasks append keys at the end | Kept both blocks (P2-04 first, then P2-05); `session_controller.dart` merged cleanly (P2-04 `adoptSession`, P2-05 `logout` hook) |
| 8 | No hint after a failed blink window | The 10 s timeout hint replaced the live hint, but the stream kept running and the shutter stayed off | Review step 6: on timeout the analysis pauses and a panel shows "We didn't see a blink. Blink slowly, once." + Try again (restarts the detector) |
| 9 | **Live ❌ (first run): ID back stayed black** after the front capture (emulator); "CameraController was used after being disposed" and `releaseFlutterSurfaceTexture` exceptions (phone) | Each screen owned a controller; the old screen's `unawaited(dispose())` tore down the next screen's camera session; no state guard on controller calls | **Fixed by Moaz** (`f2f8575`, `6651b40`): one flow-scoped owner `KycCamera` (keep-alive notifier) — ID front and back share one back-lens controller (the back screen swaps the frame handler); open/close are serialized and the back controller's `dispose()` is awaited before the front lens opens; every controller call checks it is still the live, initialised controller; dispose is idempotent; lifecycle per the `camera` docs (release on `inactive`, reopen on `resumed`, ignore while not open so the permission dialog cannot loop, retry a refusal after Settings); 3 s without preview frames → "The camera is not available." + Try again |
| 10 | **Live ❌ (first run): selfie blink check never ran** (no hint change, no 10 s panel, blink ignored) | `faceAnalyzerProvider` is auto-dispose and the screen `ref.read` it **per frame**, so every frame built a new ML Kit detector that Riverpod closed at once; `processImage` raced a closed detector, errors were swallowed, and the 10 s timeout only advanced on successful analyses. The first report's YUV hypothesis was wrong: `camera_android_camerax` 0.7.6+4 already delivers one packed NV21 plane for `ImageFormatGroup.nv21` | **Fixed by Moaz** (`6651b40`, `f2f8575`): the analyzer is held for the screen's life (`listenManual`); analysis has a 2 s timeout; the 10 s window runs on its own timer from stream start (cancelled once a blink is seen, so the settle second is not cut), and Try again restarts it; > 30 failed analyses in a row → same panel + one WARN; the first failure of a streak is logged by class name only. Safety net: `toNv21()` repacks padded rows / converts 3-plane YUV_420_888 with strides. The live recheck logged 0 analysis failures, consistent with the lifetime cause |
| 11 | **Live ❌ (recheck): device row left after sign-out** | After the app restarted while offline, `PUT /me/devices` failed and was never retried; `unregister()` returned early without a registered token, so no DELETE | **Fixed by Moaz** (`49e54df`): failed PUTs retried at 5/15/30/60 s while signed in; sign-out DELETEs the pending or current FCM token even if no PUT succeeded in this run; re-tested live (§4b row 14) |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | **Deviation (R2), accepted by the member:** the selfie shutter turns on only after a blink is seen (the ID shutter is always on). After 10 s without a blink a panel shows "We didn't see a blink. Blink slowly, once." with Try again | Liveness needs a blink before the still, so a manual selfie without one would fail on the server | — |
| 2 | **Stricter than R3:** compressed photos are kept in memory only; raw camera files live in the temp dir only until they are compressed | None (fewer files on disk) | — |
| 3 | The foreground KYC push toast shows only on the status screen | Elsewhere a verdict push is not shown in-app (the hub picks it up later) | P5-04 (general push handling) |
| 4 | A tapped notification while the app is killed may land on the hub, because `go()` fires while the session restores | One extra tap for the user | Check in the live run; fix in P5-04 if needed |
| 5 | `firebase_messaging` 17 marks `getToken` / `onTokenRefresh` deprecated (in favour of `register()` / Installation IDs) | Kept on purpose with documented `// ignore`s, because the P2-03 worker sends to registration tokens | §9 |
| 6 | **Fixed in `6651b40` (+ guards in `f2f8575`), live-rechecked ✅ — was: Live ❌, camera handover between KYC screens.** After the ID-front capture, `context.go(idBack)` builds the next screen, whose `initState` opens a new camera. The old screen's `dispose()` (`kyc_camera_host.dart`) runs `unawaited(cam?.dispose())`, and that dispose tears down the new screen's CameraX session (`Starting CameraGraph-12` → `Closing UseCaseCamera-12` → `Closing Camera 10`). The new screen still holds a "ready" camera, so no error state or retry is shown. The phone log has the matching `A CameraController was used after being disposed` and `releaseFlutterSurfaceTexture() cannot be called` exceptions. Fake-camera widget tests cannot catch this | Emulator: the ID back stays black (row 3). Phone: it surfaced as unhandled exceptions | Zeyad: make the next screen open its camera only after the previous controller's `dispose()` has finished (or share one controller across the steps), and add a live re-check |
| 7 | **Fixed in `6651b40` + `f2f8575`, live-rechecked ✅ (cause was the analyzer lifetime, §5 #10; the YUV hypothesis below was wrong) — was: Live ❌, selfie blink check never runs.** `startFrames` (`camera_source.dart`) swallows every frame exception. `_onFrame` (`kyc_selfie_screen.dart`) feeds the blink detector, and with it the 10 s timeout, only after `faceAnalyzer.analyze(frame)` returns. So if `analyze` throws on every frame, nothing ever changes on screen. That is what was seen. Likely cause (not proven, the error is not logged): the stream arrives as 1280×720 `YUV_420_888` although `ImageFormatGroup.nv21` is requested, and `_toFrame` concatenates the three plane buffers, row padding included, into an "NV21" buffer that ML Kit `InputImage.fromBytes` rejects | Blocks submit: rows 5–8, 13, the submit half of 10, the verdict in 14 | Zeyad: log the exception class in the frame catch, convert YUV_420_888 → NV21 properly (or use one-plane NV21 output), and feed the timeout from a clock that keeps running even when frame analysis fails |
| 8 | `kyc_capture` is under `code_cache/` (`Directory.systemTemp` on Android), the app's private temp folder, not `cache/` | Still app-private and deleted by the app after each photo, on × and after submit (live ✅); Android's "Clear cache" does not empty `code_cache/` | Kept as is: `path_provider` is only a transitive dependency, and no package is added for this. The R3 wording "app's temp dir" is met |

## 7. Manual human steps needed
For the live run, on a stack built from `dev` @ `e6f9428` (P2-01..P2-04), with this branch checked out (no temporary changes):
- [ ] `make keys` (if needed) → `docker compose up -d --build` → `make android-ports` (`adb reverse` 8080 and 9000).
- [ ] Emulator (API 33+): Device Manager → Edit → Advanced → Front and Back camera = Webcam0.
- [ ] `flutter run --dart-define-from-file=env/local.json > <scratch>/run.log`.
- [ ] Sign up in the app (P2-04 flow). Read the OTP yourself from `docker compose logs worker | grep "OTP for"`; never paste or record it.
- [ ] Synthetic card (`infra/seed/sample-images`) on a second screen → front, back, selfie → note `FACE_MISMATCH` or `ID_UNREADABLE`.
- [ ] Demo card from the P2-02 tool (your own photo, output in `local/kyc-demo/` only) → VERIFIED → home.
- [ ] `mc ls` / SQL for `device_tokens`, the log grep, and the screenshots (intro, an overlay hint, REJECTED, home — no review thumbnails, so there is no card number).
- [ ] Paste the results into §4b.

## 8. Contract & architecture checks
- [x] Endpoints, fields and codes match SAD §4 and the P2-01/P2-02 reports: `POST /kyc/upload-urls {}`, `PUT` with the returned headers, `POST /kyc {kyc_record_id, liveness:{challenge:"BLINK", completed_at}}`, `GET /kyc/status`, `PUT /me/devices {fcm_token, platform}`, `DELETE /me/devices/{fcm_token}`; codes `KYC_IN_PROGRESS`, `KYC_ALREADY_VERIFIED`, `KYC_KEY_NOT_OWNED`, `VALIDATION_FAILED` + `ALREADY_USED`
- [x] `tool/check_layers.sh` OK (`domain` pure Dart)
- [x] No secrets or PII in code, logs or fixtures: tests use fake URLs (`storage.test`) and synthetic bytes; `PresignedTarget`/`KycUploadTarget` `toString` is redacted; no real ID card anywhere
- [x] OpenAPI: n/a (no backend change)
- [x] Design System tokens only (`no_raw_colors` green)
- [x] No AI attribution in the commits
- [x] Commits authored as `zeyadx911`; the live-check fixes and reports by Moaz (`Moaz Wael`)

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| Redact path parameters in `TraceInterceptor` (for David, `core/network`), e.g. log the route template | It logs `uri.path`; any secret in a path (FCM token) would leak. P2-05 works around it with a separate Dio | CLAUDE.md §1.5 note, P2-04 code |
| ~~`DELETE /api/identity/me/devices/{fcm_token}` puts the token in the URL, so the Nginx access log keeps it~~ **Already handled:** `infra/nginx/nginx.conf` maps the path to `/api/identity/me/devices/[REDACTED]` in the access log; seen live (`DELETE /api/identity/me/devices/[REDACTED]` 204) | No change needed in the gateway; the token is still in the URL itself, so a body-based DELETE stays an option for a later API version | SAD Table 4.3 (note only) |
| Decide whether to move to FCM Installation IDs (`register()` / `onRegistered`) | `firebase_messaging` 17 deprecates the token API; the worker (P2-03) sends to registration tokens | ADR-011/012 area, P2-03 worker |

## 10. Notes for the next task / reviewer (APIs for P3-03, P5-03, P5-04)

### `CpGuidedCameraOverlay` (`lib/core/design_system/components/cp_guided_camera_overlay.dart`)
```dart
enum CpCameraGuide { idCard, selfie }

const CpGuidedCameraOverlay({
  required CpCameraGuide guide,      // card frame (ID-1 85.6×54, corner guides) or upright oval
  required Widget preview,           // full-bleed camera preview
  required String shutterLabel,      // Semantics label of the 80 dp shutter
  String? hint,                      // live hint chip (live region); hidden when null
  bool aligned = false,              // checks pass → frame turns green
  bool busy = false,                 // capture running → spinner, shutter inactive
  VoidCallback? onShutter,           // null → shutter disabled
  String? instruction,               // title above the frame
});
static Rect guideRect(CpCameraGuide guide, Size size); // hole position, e.g. for cropping
```
Example (P3-03 completion photo, using the frame checks from `core/media`):
```dart
CpGuidedCameraOverlay(
  guide: CpCameraGuide.idCard,               // or a later "free" variant
  preview: camera.buildPreview(),
  instruction: l10n.completionPhotoTitle,
  hint: issue == null ? null : l10n.kycFrameHint(issue),
  aligned: issue == null,
  busy: capturing,
  shutterLabel: l10n.kycShutter,
  onShutter: capturing ? null : _capture,
)
```
Helpers in `core/media`: `LumaImage.downscale(...)`, `checkFrame`/`checkStill` + `QualityThresholds`, `GuidedQualityTracker` (600 ms steady → `capture: true`), `ImageCompressor.compressFile(path, width:, height:)` (≤1920×1080, JPEG 80, no EXIF), `CaptureCamera` via `captureCameraFactoryProvider` (fakeable), `toNv21(width:, height:, planes:)` (`core/media/nv21.dart`).

### Camera ownership (after live-check bug #6) — read before P3-03
```dart
// core/media/camera_source.dart
abstract interface class CaptureCamera {
  Future<void> startFrames(FutureOr<void> Function(CameraFrame) onFrame,
      {Duration minInterval, void Function()? onRawFrame}); // a second call swaps the handler on the same stream
  Future<void> stopFrames();
  Future<String> takePicture();   // throws CameraUnavailable when the controller is gone
  Future<void> dispose();         // idempotent
}
// features/onboarding/kyc/presentation/controllers/kyc_camera_controller.dart
final kycCameraProvider;          // KycCamera (keep-alive): one camera per flow
KycCameraLease acquire(CameraFacing facing);  void release(KycCameraLease lease);
Future<void> startFrames(lease, onFrame, {minInterval});  Future<void> stopFrames(lease);
Future<String> takePicture(lease);  Future<void> retry();
static const noFramesLimit = Duration(seconds: 3); // watchdog → KycCameraStatus.failed
```
Rules learned live: never `unawaited` a controller `dispose()` while another camera may open (the late dispose kills the new session); keep one controller per flow and swap frame handlers; await the old lens's dispose before opening the other lens; release on `inactive` / reopen on `resumed`; never read an auto-dispose provider per frame (hold it with `ref.listenManual` for the screen's life). For civic photos (P3-03), copy the `KycCamera` pattern (or move it into `core/media` with a generic name) rather than opening controllers per screen.

### Presigned uploader (`lib/core/media/presigned_uploader.dart`)
```dart
class PresignedTarget { const PresignedTarget({required String url, required Map<String, String> headers, String method = 'PUT'}); }
class PresignedUploader {
  PresignedUploader({Dio? dio, int retries = 2, Future<void> Function(Duration)? sleep});
  Future<void> upload(PresignedTarget target, Uint8List bytes, {void Function(double fraction)? onProgress});
  // throws PresignedUrlExpired (storage 403 → ask the service for a new URL),
  //        PresignedUploadFailed(statusCode) (other HTTP error, or network after the retries)
}
final presignedUploaderProvider; // Riverpod
```
It uses its own Dio with **no interceptors**: no `Authorization`, no `X-Request-ID`, exactly `target.headers`. It never logs the URL, key or bytes.
Example (P3-01/P3-03 civic media):
```dart
final up = ref.read(presignedUploaderProvider);
try {
  await up.upload(PresignedTarget(url: r.url, headers: r.headers), jpegBytes,
      onProgress: (f) => state = state.copyWith(progress: f));
} on PresignedUrlExpired {
  // request a new upload URL once, then upload again
}
```

### Push registration (`lib/core/notifications/push_registration.dart`, `push_messages.dart`) and `SessionController.addBeforeSignOut`
```dart
// Device registration: kept alive by app.dart; does nothing without Firebase.
final pushRegistrationProvider;            // PushRegistration? (null without Firebase)
class PushRegistration {
  Future<void> onSignedIn();   // getToken → PUT /api/identity/me/devices {fcm_token, platform}; also on onTokenRefresh
  Future<void> unregister();   // DELETE /api/identity/me/devices/{fcm_token} (quiet Dio, redacted log),
                               // also when no PUT succeeded in this run (pending or current FCM token)
  void onSignedOut();
}
// A failed PUT is retried while signed in; delays from:
final pushRetryDelaysProvider;   // List<Duration>, default PushRegistration.defaultRetryDelays (5, 15, 30, 60 s; the last repeats)
// Incoming pushes
class PushEvent { PushTemplate template; bool opened; String? rejectionCode; String get route; static PushEvent? fromData(Map data, {required bool opened}); }
final pushEventsProvider;          // Stream<PushEvent>: foreground + opened + launch
final pushOpenedEventsProvider;    // Stream<PushEvent>: taps only (app.dart navigates to event.route)
// Session hook (core/auth)
void Function() SessionController.addBeforeSignOut(Future<void> Function() callback); // returns a remover; 3 s cap each
```
Example (P5-04, adding civic templates): extend `PushTemplate` + `PushEvent.fromData` with e.g. `TICKET_FIXED` and its `route`. `app.dart` already navigates on a tap. A screen that wants live updates listens to `pushEventsProvider`:
```dart
ref.listen(pushEventsProvider, (_, next) {
  final e = next.value;
  if (e?.template == PushTemplate.ticketFixed) ref.invalidate(ticketProvider);
});
// cleanup before sign-out (while the token is valid):
final remove = ref.read(sessionControllerProvider.notifier).addBeforeSignOut(() => myApi.forgetDevice());
ref.onDispose(remove);
```
