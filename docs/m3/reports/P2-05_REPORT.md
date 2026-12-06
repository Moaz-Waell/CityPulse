# P2-05 — Completion Report

| Field | Value |
|---|---|
| Task | P2-05 — Mobile onboarding B: guided ID scan, blink selfie, presigned uploads, KYC status, token refresh, push registration |
| Member | Zeyad (`zeyadx911`) |
| Agent / model | Claude Code — Opus |
| Branch | `feat/P2-05-onboarding-kyc-capture` @ `c63186b` (+ this report commit) |
| PR | not opened yet |
| Rebased on `origin/dev` at | `406b558` (P2-02 merged) |
| Overall status | ⚠️ Complete with open issues: the live checks (AC3–AC5) are still to run, and R8 waits for P2-04 |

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
| `lib/core/l10n/app_en.arb`, `app_ar.arb` | edited | About 60 `kyc*`/`push*` keys appended at the end (EN + AR); `flutter gen-l10n` run |
| `ios/Runner/Info.plist` | edited | `NSCameraUsageDescription` now covers the ID photos and the live selfie |
| `test/**` (12 new files) | created | See §4; `test/helpers/fake_session.dart` edited (optional `overrides`) |
| `android/app/src/main/AndroidManifest.xml` | unchanged | CAMERA and POST_NOTIFICATIONS were already declared |
| `lib/app/router/app_router.dart` | **not yet** | R8 waits for P2-04 (see §6) |

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| `lib/core/auth/session_controller.dart` | Approved by the member (option a). Adds `addBeforeSignOut(callback)` → remover. `logout()` runs these callbacks in order before anything is cleared, while the access token is valid. Each is capped at 3 s; errors are logged by class name only and sign-out always goes ahead. A forced sign-out (refresh rejected / 401) runs no callbacks. Needed for R7 ("DELETE before the session is cleared"). P2-04 also edits this file (`adoptSession`); my change is in `logout` only. |
| `lib/app/app.dart` | Approved: one `ref.listen(pushOpenedEventsProvider, …)` line. It keeps device registration alive with the app and opens the status screen when a KYC notification is tapped. |
| `test/helpers/fake_session.dart` | `SessionHarness` takes optional provider `overrides` (test-only helper). |

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ | §4: format 0 changed, build_runner OK, analyze "No issues found!", 407 tests passed, check_layers OK |
| AC2 | ✅ | Tokens only (`no_raw_colors` test green); every string is in both ARB files (key-parity test green); RTL: `cp_guided_camera_overlay_test` "renders in RTL", `kyc_screens_test` "Arabic: rejection copy renders right-to-left" |
| AC3 | ⏳ pending | Live run: needs the member at the emulator (synthetic card, own face, demo card). Checklist in §7 |
| AC4 | ⏳ pending | Same live run (`mc ls`, gateway log, `flutter logs` grep) |
| AC5 | ⏳ pending | Same live run. Unit evidence: `push_registration_test` (PUT on sign-in/restore/token refresh, DELETE before clear, no calls without Firebase) |
| AC6 | ⏳ | Report written; CI runs once the PR is opened |

## 4. Verification commands — real results
```text
cd frontend/mobile
flutter pub get                                   → Got dependencies
dart format --set-exit-if-changed .               → Formatted 148 files (0 changed), exit 0
dart run build_runner build --delete-conflicting-outputs → Built with build_runner/aot in 20s; wrote 22 outputs
flutter analyze                                   → No issues found! (ran in 3.4s)
flutter test --exclude-tags golden                → 00:42 +407: All tests passed!
bash tool/check_layers.sh                         → check_layers: OK (9 domain files checked)
```
New tests (R9):
- `test/core/media/{image_quality,image_compressor,presigned_uploader}_test.dart`
- `test/core/notifications/push_registration_test.dart`
- `test/core/design_system/components/cp_guided_camera_overlay_test.dart`
- `test/features/onboarding/kyc/domain/{blink_detector,kyc_submit_flow,kyc_status_watcher}_test.dart`
- `test/features/onboarding/kyc/data/kyc_api_repository_test.dart`
- `test/features/onboarding/kyc/presentation/{kyc_screens,kyc_controllers,kyc_route_guard}_test.dart`

**Compressor test limit (as agreed):** `flutter_image_compress` cannot run under `flutter test`. The test checks the arguments the plugin gets (quality 80, JPEG, `keepExif: false`, `autoCorrectionAngle: true`, and min sides computed so that the plugin's own scale rule `max(1, min(w/minW, h/minH))` gives ≤1920×1080 for portrait and landscape). It also checks our EXIF guard (`jpegHasExif` rejects output that still has APP1). The real output size and EXIF stripping on a device are checked in the live run.

The live commands (`make android-ports`, `flutter run --dart-define-from-file=env/local.json`) have not run yet; see §4b.

**PR CI:** not opened yet (the task says stop before the PR).

### 4b. Live verification
| Step | Run by | Result | Evidence |
|---|---|---|---|
| Synthetic card + live selfie → REJECTED (`FACE_MISMATCH` or `ID_UNREADABLE`, say which) | Zeyad | pending | `docs/m3/reports/assets/P2-05-rejected.png` |
| "Try again" with the demo card (P2-02 tool, own photo) → VERIFIED → token refreshed → `/home` | Zeyad | pending | `P2-05-home.png` |
| `mc ls` shows 3 objects under `kyc-private/{user_id}/{kyc_record_id}/` | Zeyad | pending | output |
| Gateway access log: no image bytes through `/api` | Zeyad | pending | output |
| `flutter run` log grep: `localhost:9000`, `X-Amz`, `kyc-private`, `+20`, `eyJ`, FCM token prefix, `/cache/` → 0 each | Zeyad | pending | counts |
| `kyc_capture` sits in the app cache dir and is empty after submit / after × (`adb shell run-as … ls -R cache`) | Zeyad | pending | output |
| Selfie still ≥1280 px with the emulator front webcam at `ResolutionPreset.high` | Zeyad | pending | if not: report as a conflict with R3 (do not lower the limit) |
| Camera permission denied once → "Allow camera access…" + Open settings | Zeyad | pending | screenshot |
| Android 13+: the notification dialog appears on the status screen | Zeyad | pending | screenshot |
| AC5: device row after login, removed on logout; verdict as push or as the worker log line (`PUSH_PROVIDER=log`) | Zeyad | pending | SQL output |
| Without `google-services.json`: app runs, no `/me/devices` calls | Zeyad | pending | log grep |

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | The FCM token showed up in the app log on logout | `TraceInterceptor` logs `uri.path`, and `DELETE /me/devices/{fcm_token}` carries the token in the path | The DELETE goes through its own plain Dio (`pushDevicesDioProvider`) with an explicit Bearer + `X-Request-ID`, and logs `…/devices/<fcm_token>`. A test asserts the token is never logged. See §9 |
| 2 | Two taps on the same notification opened the screen only once | Riverpod drops equal `AsyncData` values (the same route string) | The stream emits `PushEvent` objects (identity equality) |
| 3 | The camera never opened in widget tests | `openCamera` called `setState` from `initState` | Deferred with `Future.microtask` + a `mounted` guard |
| 4 | Thumbnails failed with "Invalid image data" in tests | The fake compressor returned a non-decodable JPEG stub | It returns a valid 1×1 PNG |
| 5 | The review "Retake" target was not found by screen readers | The retake label was merged into the row's InkWell | Each thumbnail row is now one button labelled "Retake <photo>" |
| 6 | `flutter_image_compress` `minWidth/minHeight` are not a bounding box | The plugin scales by `max(1, min(w/minW, h/minH))` | `boundSide()` computes the min sides so that the result fits 1920×1080 for any orientation |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | **R8 not done.** P2-04 is not in `origin/dev` yet; the task forbids touching `lib/app/router/*` before it is | `/onboarding/kyc` still shows P2-04's placeholder in the real app | After P2-04 merges: rebase (keep `adoptSession`); in `app_router.dart` swap the `/onboarding/kyc` builder for `KycIntroScreen` with `routes: kycChildRoutes`; delete `kyc_placeholder_screen.dart`, its use in `onboarding_hub_test.dart`, and the `onboardingKycPlaceholder*` / `onboardingBackToSteps` ARB keys |
| 2 | 503 `Retry-After` not wired | Back-off uses 1/2/4 s instead of the server's hint | After P2-04 (`Problem.retryAfter`): pass `retryAfterOf: (p) => p.retryAfter` in `kyc_submit_controller.dart`; the flow already supports it (test "503 uses Retry-After") |
| 3 | Sign-up through `adoptSession` (P2-04) is not yet covered by a push-registration test | Registration fires on a userId change null→id, so it should already work | Add the test after the rebase |
| 4 | Router guard: KYC paths are checked with a pure `roleRedirect` test (20 cases: UNVERIFIED/PENDING/REJECTED × 6 paths allowed, VERIFIED → `/home`), not through the live router | Low; PENDING right after the 202 is allowed | Re-run the test against P2-04's guard after the rebase |
| 5 | **Deviation (R2):** the selfie shutter is enabled only after a blink is seen; the ID shutter is always available | Liveness needs a blink before the still, so a manual selfie before it would fail on the server | Accept, or tell me to enable it always |
| 6 | **Stricter than R3:** compressed photos are kept in memory only; raw camera files live in the temp dir only until they are compressed | None (fewer files on disk) | — |
| 7 | The foreground KYC push toast shows only on the status screen | Elsewhere a verdict push is not shown in-app (the hub picks it up later) | P5-04 (general push handling) |
| 8 | A tapped notification while the app is killed may land on the hub, because `go()` fires while the session restores | One extra tap for the user | Check in the live run; fix in P5-04 if needed |
| 9 | `firebase_messaging` 17 marks `getToken` / `onTokenRefresh` deprecated (in favour of `register()` / Installation IDs) | Kept on purpose with documented `// ignore`s, because the P2-03 worker sends to registration tokens | §9 |

## 7. Manual human steps needed
For the live run, on a stack built from `dev` (P2-01..P2-03 + P2-02):
- [ ] `make keys` (if needed) → `docker compose up -d --build` → `make android-ports` (`adb reverse` 8080 and 9000).
- [ ] Emulator (API 33+): Device Manager → Edit → Advanced → Front and Back camera = Webcam0.
- [ ] **Temporary, never committed:** point the router's `/onboarding/kyc` route at `KycIntroScreen` with `routes: kycChildRoutes`. Before any commit, `git status` must show nothing under `lib/app/router/`.
- [ ] Create the citizen through the API (no sign-up UI on this branch). Read the OTP from `docker compose logs worker | grep "OTP for"` yourself and never paste it. Then sign in on the login screen.
- [ ] `flutter run --dart-define-from-file=env/local.json > <scratch>/run.log`.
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
- [x] Commits authored as `zeyadx911`

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| Redact path parameters in `TraceInterceptor` (for David, `core/network`), e.g. log the route template | It logs `uri.path`; any secret in a path (FCM token) would leak. P2-05 works around it with a separate Dio | CLAUDE.md §1.5 note, P2-04 code |
| `DELETE /api/identity/me/devices/{fcm_token}` puts the token in the URL, so the Nginx access log keeps it | Conflicts with "never log tokens" (AC4). Options: `DELETE /me/devices` with a body, or redact in the gateway log format | SAD Table 4.3, architecture.md §15, `infra/nginx` |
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
Helpers in `core/media`: `LumaImage.downscale(...)`, `checkFrame`/`checkStill` + `QualityThresholds`, `GuidedQualityTracker` (600 ms steady → `capture: true`), `ImageCompressor.compressFile(path, width:, height:)` (≤1920×1080, JPEG 80, no EXIF), `CaptureCamera` via `captureCameraFactoryProvider` (fakeable).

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
  Future<void> unregister();   // DELETE /api/identity/me/devices/{fcm_token} (quiet Dio, redacted log)
  void onSignedOut();
}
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
