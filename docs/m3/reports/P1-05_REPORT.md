# P1-05 — Completion Report

| Field | Value |
|---|---|
| Task | P1-05 — Mobile core: HTTP client + refresh, problem+json mapping, secure session, real login, role guard, location service, WebSocket base |
| Member | David Atif (`david-atef26`) |
| Agent / model | Claude Code — Claude Opus 5.5 (`claude-opus-5-5`) |
| Branch | `feat/P1-05-mobile-core` — code `69974d4`, format fix `d82e500`, this report (latest commit) |
| PR | not opened (member's instruction: no push, no PR) |
| Rebased on `origin/dev` at | `5417a3c` (P1-03 session auth, #20); already up to date, re-verified (§4) |
| Overall status | ⚠️ Complete with open issues — all code, tests and non-live checks are green. **The live run (AC2–AC5) was verified live by Shahd on 2026-12-05** (§3, §4 "Live run"); all four pass. Still open: AC6 (PR not opened), and the extra offline cold-start check (10b), which works but took ~4 s to home in a debug build against a ~2 s target (§6 #13) |
| Live run by | Shahd (`shahd-soud`), 2026-12-05, on the code at `78368d7`. No app code changed |

## 1. Summary
- **`ApiClient` (Dio):** `API_BASE_URL` from `--dart-define-from-file`, 10 s timeouts, an `X-Request-ID` (UUID v4) on every call, and logs of only `HTTP <METHOD> <path> → <status>`. Every failure becomes one `Problem` type (RFC 9457 + `code`/`trace_id`/`retryable`, `extra`, `errors[]`). Answers that are not problem+json become a client-side `NETWORK_UNAVAILABLE` / `HTTP_ERROR`. `ProblemMapper` turns `code`, falling back to status (SAD Table 4.9), into English/Arabic l10n text.
- **Session:** the refresh token and the last `user` JSON are kept in `flutter_secure_storage`; the access token stays **in memory only**.
  - `SessionController` (keepAlive) offers `restore()`, `login()`, `refresh()` (**single-flight**, and the new refresh token is saved first) and `logout()`. Logout clears the local session first, then calls `/auth/logout` best effort, with an explicit Bearer.
  - Only 401 `TOKEN_REVOKED`/`TOKEN_EXPIRED`/`TOKEN_INVALID` and 403 `ACCOUNT_DISABLED` end a session. Offline, timeouts and 5xx keep it.
  - An offline start goes to the role home using the cached user.
- **Auth interceptor:** it refreshes only on 401 `TOKEN_EXPIRED`/`TOKEN_INVALID` and retries the request once.
  - It never touches `/auth/login` or `/auth/refresh`, which go through a separate interceptor-free Dio.
  - 401 `AUTH_REQUIRED`, 403 `AUTH_ROLE_FORBIDDEN` and 503 pass through unchanged.
  - With no access token (offline restore) it refreshes **before** sending, so the user is never stuck on `AUTH_REQUIRED`.
- **Login and routing:**
  - Login screen: phone field (hint `01x xxxx xxxx`; validation mirrors the server's `normalize_phone` exactly; sent as `+20…`), password with show/hide, `CpButton` with a loading state, `CpToast` errors in English and Arabic, RTL-safe.
  - Router: a `/splash` route while `restore()` runs. The guard rules are unchanged, and `/sos` is still always reachable for citizens.
  - `/dev/kit` is kept, and the stub buttons and `setStub` are removed.
- **`LocationService`** wraps `geolocator`:
  - permission flow: explain → request → open settings;
  - `currentPosition()`: high accuracy, 10 s timeout;
  - `positionStream()`: every 3 s, foreground only;
  - mock fixes become a `MockLocationException` that **carries the point**, so callers decide what to do (R-11).
- **`WsClient`:** the first frame is the auth frame, and the token is fetched (and refreshed if it expires within 60 s) **before** the socket opens. Reconnects use 1 s → 30 s back-off with jitter. Close codes follow SAD **Table 4.6**: 4000/4403/4404 stop, 4401 refreshes once then stops, 4408 and drops reconnect. Server `ping` is answered with `pong`.

## 2. Files created / edited
All paths below are under `frontend/mobile/`.

| Path | Action | What changed |
|---|---|---|
| `lib/core/network/api_client.dart` | created | `apiBaseOptions`, `authDioProvider` (no auth interceptor), `apiClientProvider` (trace + auth), `ApiClient.get/post/put/patch/delete` → decoded JSON or `throw Problem` |
| `lib/core/network/auth_interceptor.dart` | created | `AccessTokenSource` port, `AuthExtra` keys, `AuthInterceptor` (pre-emptive refresh, refresh once on `TOKEN_EXPIRED`/`TOKEN_INVALID`, retry once) |
| `lib/core/network/problem.dart` | created | `Problem`, `ProblemFieldError`, `ProblemCodes` (pure Dart) |
| `lib/core/network/problem_mapper.dart` | created | `fromDioException` (problem+json / `NETWORK_UNAVAILABLE` / `HTTP_ERROR`), `message` (code → l10n), `byStatus` (Table 4.9) |
| `lib/core/network/trace_interceptor.dart` | created | `uuidV4()`, `X-Request-ID`, PII-free request log |
| `lib/core/auth/session_controller.dart` | edited | Real session (replaces the P0-05 stub; `setStub` removed; `signOut()` kept as an alias of `logout()`) |
| `lib/core/auth/session_state.dart` | edited | Same public fields + `userId`, `fullName`, `restoring`; `SessionState.restoring()`, `.fromUser()`; `SessionUser`; `UserRole/KycStatus.fromWire` |
| `lib/core/auth/session_store.dart` | created | `SessionStore` port, `SecureSessionStore` (flutter_secure_storage 11), `sessionStoreProvider` |
| `lib/core/auth/jwt_claims.dart` | created | Decode-only `sub`, `role`, `kyc_status`, `exp` (the `phone` claim is never decoded) |
| `lib/core/auth/session_api.dart` | created | freezed DTOs (`LoginRequest`, `LoginResponse`, `UserSummary`, `RefreshRequest`, `TokenPairResponse`, `LogoutRequest`, `MeResponse`; field names = `docs/api/openapi-identity.json`) + `SessionApi` on `authDio` |
| `lib/features/auth/domain/{phone_number,login_failure,auth_repository}.dart` | created | Pure Dart: `PhoneNumber.tryParse` (mirror of the server normaliser), `LoginFailure(Kind)`, `AuthRepository` port, `validateCredentials` |
| `lib/features/auth/data/session_auth_repository.dart` | created | `AuthRepository` over `SessionController.login`; `mapLoginProblem` |
| `lib/features/auth/presentation/controllers/login_controller.dart` | created | Riverpod `LoginController` (`AsyncValue<void>`) |
| `lib/features/auth/presentation/screens/login_screen.dart` | edited | Real login form (stub buttons removed), `kSignUpEnabled = false`, debug `/dev/kit` entry kept |
| `lib/features/auth/presentation/screens/splash_screen.dart` | created | Splash while `restore()` runs |
| `lib/app/router/{app_router,role_guard,routes}.dart` | edited | `/splash` route + `initialLocation`; guard rule "restoring → `/splash`"; other rules unchanged |
| `lib/core/location/location_service.dart`, `location_permission.dart` | created | R6 |
| `lib/core/realtime/{ws_client,ws_frames,backoff}.dart` | created | R7 (`WsConnection` port + `web_socket_channel` adapter, `WsTokens`, `WsClientFactory`) |
| `lib/core/l10n/app_en.arb`, `app_ar.arb` | edited | +28 keys each (login, splash, errors, toast, dev kit); 5 stub keys removed. `lib/core/l10n/gen/` is **gitignored** (regenerated by `pub get`), so not committed |
| `lib/core/design_system/dev_kit/dev_kit_screen.dart` | edited | `CpErrorState` sample + one `CpToast` trigger per tone |
| `lib/{core,features/auth}/**/.gitkeep`, `test/{core,features/auth}/**/.gitkeep` | deleted | Folders now hold real files |
| `test/core/network/{problem,trace_interceptor,auth_interceptor}_test.dart` | created | R8 |
| `test/core/auth/{jwt_claims,session_controller}_test.dart` | created | R8 |
| `test/core/location/location_service_test.dart`, `test/core/realtime/ws_client_test.dart` | created | R8 |
| `test/features/auth/domain/phone_number_test.dart`, `test/features/auth/presentation/{login_controller,login_screen}_test.dart` | created | R8 |
| `test/core/design_system/components/cp_feedback_test.dart` | created | `CpErrorState` / `CpToast` |
| `test/app/router/{app_router,role_guard}_test.dart`, `test/core/design_system/dev_kit_screen_test.dart` | edited | Router tests now use the real `SessionController` over fakes; splash rules added; dev kit lists the new widgets |
| `test/helpers/{fake_http,fake_session}.dart` | created | Fake Dio adapter, fake identity server, unsigned fake JWT, memory store, container harness |
| `docs/m3/reports/P1-05_REPORT.md` | created | This report |

**Not edited:**
- `pubspec.yaml` / `pubspec.lock`: every package was already pinned by P0-05.
- `android/app/src/main/AndroidManifest.xml`: fine and coarse location are already declared, and `usesCleartextTraffic="false"`.

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| `lib/core/design_system/components/cp_error_state.dart`, `cp_toast.dart` (+ `/dev/kit` entry) | R2/R4 require `CpErrorState`/`CpToast`, which did not exist. Approved by the member (Q1). Tokens only (no raw colours; `no_raw_colors_test` passes) |
| `lib/core/location/geo_point.dart` | R6 requires `GeoPoint` to be pure Dart, so it cannot live in `location_service.dart` (which imports geolocator). Approved (Q1) |
| `lib/core/auth/session_api.dart` | The session endpoints + freezed DTOs (CLAUDE.md §7.2) needed a home in `core/auth` (the session controller is core and must not import `features/`). Not in the four file names of the fence |
| `test/core/design_system/components/cp_feedback_test.dart`, `test/core/design_system/dev_kit_screen_test.dart` | Tests for the two new widgets |
| Local only, not in the repo: `infra/secrets/*` | The stack had never been started on this laptop. See §5 #4–#5: secrets regenerated with `infra/scripts/gen-keys.sh`, after the member approved deleting the Docker-created directories (all except `fcm-service-account.json`, left as is on the member's instruction). Gitignored; nothing committed |

`git diff --name-only origin/dev...HEAD` lists only `frontend/mobile/**` and this report (§4).

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ | `flutter analyze` → **No issues found!** `flutter test --exclude-tags golden` → **+273, all passed** (P0-05 had 123). `bash tool/check_layers.sh` → **`check_layers: OK (3 domain files checked)`** (P0-05: 0). Goldens: +4 passed. §4 |
| AC2 | ✅ verified live by Shahd | Emulator + real stack (§4 "Live run"). Manager `…0001` → "Please use the web console" (`P1-05-manager.png`). Worker `…0004` → crew "Work orders" (`P1-05-worker.png`). Verified citizen `…0009` → "My city" home with the red SOS bar (`P1-05-citizen-verified.png`). Unverified citizen `…0010` → "Verify your identity" (`P1-05-citizen-onboarding.png`); tapping **Emergency SOS** opens the SOS screen (`P1-05-sos-unverified.png`). Each login logged `auth/login → 200` + `signed in (role …)`, each sign-out `auth/logout → 204`. Also covered by `app_router_test.dart` |
| AC3 | ✅ verified live by Shahd | **Restore:** `am force-stop` + launcher start → splash → onboarding, no login screen; logcat `auth/refresh → 200`, `GET /me → 200`, `session: restored (role CITIZEN)` (`P1-05-restore.png`). **Revoke:** in-app sign-out logged `session: signed out` + `auth/logout → 204`. curl sequence: login 200 → refresh 200 → logout 204 → refresh with the logged-out token **401 `TOKEN_REVOKED`** (§4) |
| AC4 | ✅ verified live by Shahd | Wrong password → toast "Phone number or password is wrong." (`auth/login → 401`, `P1-05-wrong-password.png`). Gateway stopped → toast "You're offline. Check your connection and try again." (`auth/login → connectionError`). The app stayed up, same pid before and after (`P1-05-offline.png`) |
| AC5 | ✅ verified live by Shahd | PII grep over every log of the run (`flutter run` output for steps 6–9 plus logcat for steps 10–13, 17,518 lines): **0 hits from the app**. The only 6 hits are `adbd` lines echoing the test harness's own `adb shell input text …` commands, not app output (§4). App lines contain only method, path, status and role |
| 10b (extra) | ⚠️ works, timing target missed (debug build) — verified live by Shahd | Offline cold start (airplane mode **and** `adb reverse` removed): launch → home with the SOS bar in **3.95 s**; the refresh failed fast (`connectionError` 0.34 s after the first frame), so there was **no 10 s wait**. Tapping SOS offline opens the SOS screen. Target "home within about 2 s" not met: most of the time is debug-engine start-up before the first frame (§4, §6 #13). Screenshots `P1-05-offline-cold-start.png`, `P1-05-offline-sos.png` |
| AC6 | ⏳ pending | PR not opened (member's instruction). After the PR: paste `mobile · no-ai-attribution · agent-docs · protected-docs` here |
| AC7 | ✅ (report) | All Verification Commands pass and are pasted in §4, including the two live ones (`adb reverse tcp:8080 tcp:8080`, `flutter run -d emulator-5554 --dart-define-from-file=env/local.json`), run by Shahd |

## 4. Verification commands — real results
Run in `frontend/mobile` (Git Bash, Windows 11) after `docker compose down` and with the emulator stopped:
```text
$ flutter --version
Flutter 3.50.1 • channel stable • Framework revision ae9b586f34 (2026-11-18) • Dart 3.14.0

$ flutter pub get
Got dependencies (6 packages have newer versions incompatible with dependency constraints)

$ dart format --set-exit-if-changed <all hand-written Dart files + tokens.g.dart>
Formatted 82 files (0 changed)          fmt_exit=0
  (first run: "Changed test/helpers/fake_http.dart" → formatted, committed as d82e500; see §5 #3)

$ dart run build_runner build
Built with build_runner/aot in 16s; wrote 20 outputs.

$ flutter analyze
No issues found!

$ flutter test --exclude-tags golden
00:55 +273: All tests passed!

$ flutter test --tags golden            (local only)
00:14 +4: All tests passed!

$ bash tool/check_layers.sh
check_layers: OK (3 domain files checked)

$ flutter build apk --debug --dart-define-from-file=env/local.json
Running Gradle task 'assembleDebug'...  116.6s
✓ Built buildpp\outputslutter-apkpp-debug.apk        build_exit=0
  (only warnings: plugins still on the Kotlin Gradle Plugin, known from P0-05 §6 #7)
```

AC3, server half. Real stack on this laptop (`docker compose up -d` after `--build`; tokens kept in shell variables, only statuses and codes printed):
```text
login(citizen …0009)            → 200
refresh(rt1)                    → 200
logout(rt2, Bearer)             → 204
refresh(rt2) after logout       → 401 TOKEN_REVOKED
login(wrong password)           → 401 INVALID_CREDENTIALS
GET /me without token           → 401 AUTH_REQUIRED
```

`docker compose up -d --build` (stack images): the first attempt failed in the worker image's `apt-get` step (§5 #4). The retry built every image (exit 0). Containers then started healthy after the secrets fix: migrations and both seeds `Exited (0)`, `postgres`/`redis`/`minio`/`gateway` healthy, `GET /api/identity/.well-known/jwks.json` → 200.

### Live run — verified live by Shahd (2026-12-05)
Setup: Windows 11, Git Bash. The Docker stack was already up and healthy (8 services `healthy`, `jwks.json` → 200), so it was not rebuilt. Emulator `citypulse_pixel` (`sdk_gphone64_x86_64`, Android 17 / API 37, 1080×2400). Branch `feat/P1-05-mobile-core` @ `78368d7`, even with origin. **No app code was changed.** The UI was driven with `adb shell input` and checked with `uiautomator dump` + `screencap`.
```text
$ flutter pub get                     8 packages have newer versions incompatible with dependency constraints.
$ dart run build_runner build         Built with build_runner/aot in 117s; wrote 22 outputs.
$ adb reverse tcp:8080 tcp:8080 && adb reverse tcp:9000 tcp:9000
host-15 tcp:8080 tcp:8080
host-15 tcp:9000 tcp:9000
$ flutter run -d emulator-5554 --dart-define-from-file=env/local.json
Syncing files to device sdk gphone64 x86 64...   696ms
A Dart VM Service on sdk gphone64 x86 64 is available at: http://127.0.0.1:…
```

**Steps 6–9 (AC2)** — app log from `flutter run`:
```text
[CityPulse] push enabled
[CityPulse] HTTP POST /api/identity/auth/login → 200
[CityPulse] session: signed in (role MANAGER)        → "Please use the web console"   P1-05-manager.png
[CityPulse] session: signed out
[CityPulse] HTTP POST /api/identity/auth/logout → 204
[CityPulse] HTTP POST /api/identity/auth/login → 200
[CityPulse] session: signed in (role WORKER)         → "Work orders" (crew)            P1-05-worker.png
[CityPulse] session: signed out
[CityPulse] HTTP POST /api/identity/auth/logout → 204
[CityPulse] HTTP POST /api/identity/auth/login → 200
[CityPulse] session: signed in (role CITIZEN)        → "My city" + Emergency SOS bar   P1-05-citizen-verified.png
[CityPulse] session: signed out
[CityPulse] HTTP POST /api/identity/auth/logout → 204
[CityPulse] HTTP POST /api/identity/auth/login → 200
[CityPulse] session: signed in (role CITIZEN)        → "Verify your identity"          P1-05-citizen-onboarding.png
  tap "Emergency SOS" → "Emergency SOS" screen (Immediate SOS, press and hold)        P1-05-sos-unverified.png
```

**Step 10 (AC3 restore)**: `am force-stop com.citypulse`, then start from the launcher:
```text
23:39:59.038 ActivityTaskManager: START … cmp=com.citypulse/.MainActivity
23:40:01.824 [CityPulse] push enabled
23:40:03.367 ActivityTaskManager: Displayed com.citypulse/.MainActivity … +4s339ms
23:40:04.085 [CityPulse] HTTP POST /api/identity/auth/refresh → 200
23:40:04.204 [CityPulse] HTTP GET /api/identity/me → 200
23:40:04.290 [CityPulse] session: restored (role CITIZEN)      → "Verify your identity", no login screen   P1-05-restore.png
```

**Step 10b (extra): offline cold start, citizen `…0009`.** Airplane mode was turned on with `adb shell cmd connectivity airplane-mode enable` (`airplane_mode_on` = 1). The `adb reverse` tunnels were **also removed** (`adb reverse --list` empty). The reverse tunnel runs over the adb link, not the emulator's network, so with airplane mode alone the app could still have reached the API. Then `am force-stop` and a launcher start:
```text
23:40:54.589 ActivityTaskManager: START … cmp=com.citypulse/.MainActivity          t = 0
23:40:56.864 [CityPulse] push enabled                                              +2.28 s  (Dart main running)
23:40:58.163 ActivityTaskManager: Displayed com.citypulse/.MainActivity … +3s581ms   +3.57 s  (first Flutter frame)
23:40:58.500 [CityPulse] HTTP POST /api/identity/auth/refresh → connectionError      +3.91 s
23:40:58.503 [CityPulse] WARN session: refresh failed (NETWORK_UNAVAILABLE); session kept
23:40:58.541 [CityPulse] session: restored offline (role CITIZEN)                  +3.95 s  → "My city" + SOS bar
  tap "Emergency SOS" → SOS screen opens offline                                   P1-05-offline-cold-start.png, P1-05-offline-sos.png
```
- Launch → home: **3.95 s**. The refresh fails 0.34 s after the first frame (connection refused, not the 10 s timeout), so there is **no 10 s splash wait**. Restore logic adds about 0.4 s.
- About 3.6 s goes to process and **debug** engine start-up before the first frame. The online cold start in step 10 took 5.25 s from START to `restored`, so offline is not slower than online.
- The ~2 s target is **not met in this debug build**. A profile or release build was not measured (§6 #13).
- Afterwards: airplane mode off (`airplane_mode_on` = 0), and `adb reverse tcp:8080` / `tcp:9000` restored.

**Step 11 (AC3 revoke).** The app was first relaunched **online**, so it held an access token: `auth/refresh → 200`, `GET /me → 200`, `session: restored (role CITIZEN)`. A sign-out in the offline-restored state would skip `/auth/logout` (§6 #4). Then **Sign out** in the app:
```text
23:42:33.500 [CityPulse] session: signed out
23:42:33.928 [CityPulse] HTTP POST /api/identity/auth/logout → 204
```
Server proof: a Python `urllib` script run with `uv run python`. Tokens were kept in variables, and only statuses and codes were printed:
```text
login(citizen ...0009)          -> 200
refresh(rt1)                    -> 200
logout(rt2, Bearer)             -> 204
refresh(rt2) after logout       -> 401 TOKEN_REVOKED
```

**Steps 12–13 (AC4):**
```text
23:43:05.738 [CityPulse] HTTP POST /api/identity/auth/login → 401          toast "Phone number or password is wrong."                     P1-05-wrong-password.png
$ docker compose stop gateway   → Container citypulse-gateway-1 Stopped
23:45:03.683 [CityPulse] HTTP POST /api/identity/auth/login → connectionError   toast "You're offline. Check your connection and try again."   P1-05-offline.png
$ adb shell pidof com.citypulse → 6854 (same process before and after; no crash)
$ docker compose start gateway  → Started; `docker compose ps`: all 8 services (healthy); jwks.json → 200
```

**Step 14 (AC5)** — grep over `flutter run` output (steps 6–9) + logcat dumps for steps 10, 10b and 11–13 (17,518 lines in all; logcat had been cleared before steps 10 and 10b, so each part was saved before clearing):
```text
$ cat flutter_run.log step10_logcat.txt step10b_logcat.txt step11_13_logcat.txt \
   | grep -E "01000000001|01000000004|01000000009|01000000010|\+2010000000|CityPulse-dev-2026|wrong-password|eyJ[A-Za-z0-9_-]{20,}|refresh_token"
hits total: 6
hits from adbd: 6      (e.g. "I adbd : adbd service requested 'shell,v2,…,raw:input text 01000000009'")
hits NOT from adbd: (none)  exit=1
```
The 6 hits are Android's `adbd` daemon logging the **test harness's own** `adb shell input text …` commands that typed the credentials. They are not app output: there are **no hits from the app**. Sample of what the app *does* log (method, path, status, role only):
```text
[CityPulse] HTTP POST /api/identity/auth/login → 200
[CityPulse] session: signed in (role MANAGER)
[CityPulse] HTTP POST /api/identity/auth/refresh → 200
[CityPulse] HTTP GET /api/identity/me → 200
[CityPulse] session: restored (role CITIZEN)
[CityPulse] HTTP POST /api/identity/auth/logout → 204
[CityPulse] HTTP POST /api/identity/auth/login → 401
[CityPulse] WARN session: refresh failed (NETWORK_UNAVAILABLE); session kept
```

**After rebase on `origin/dev`:**
```text
$ git fetch origin && git rebase origin/dev
Current branch feat/P1-05-mobile-core is up to date.      (origin/dev = 5417a3c, nothing new)
$ git diff --name-only origin/dev...HEAD | grep -v '^frontend/mobile/'
docs/m3/reports/P1-05_REPORT.md
$ (clean worktree @ HEAD, CI order: pub get → format before codegen) dart format --set-exit-if-changed .
Formatted 82 files (0 changed)          fmt_exit=0
$ flutter pub get                       Got dependencies!
$ dart run build_runner build           Built with build_runner/aot in 19s
$ flutter analyze                       No issues found!
$ flutter test --exclude-tags golden    00:22 +273: All tests passed!
$ flutter test --tags golden            00:07 +4: All tests passed!
$ bash tool/check_layers.sh             check_layers: OK (3 domain files checked)
$ flutter build apk --debug …           ✓ Built (same code: the rebase was a no-op; build above at d82e500)
```

**PR CI:** not run (PR not opened).

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | Router widget test hung forever | `await login()` directly in a `testWidgets` body: Dio's futures wait on timers that never fire in fake async unless the test pumps | Real-network calls in widget tests run inside `tester.runAsync(...)` |
| 2 | Amendments 1 + 2 together could strand a user restored offline (no access token → 401 `AUTH_REQUIRED` → never refreshed) | By design `AUTH_REQUIRED` is not refreshable | `AuthInterceptor.onRequest` refreshes **before** sending when a refresh token is stored and the access token is missing/expiring (< 30 s). Tested: back online → refresh → 200; refresh revoked → signed out |
| 3 | `test/helpers/fake_http.dart` was committed unformatted | `dart fix --apply` (Dart 3.14 `new(...)` constructors) ran **after** the last format pass | Formatted; separate commit `d82e500`. Re-check: 0 changed |
| 4 | `docker compose up -d --build` failed: `E: Failed to fetch https://my.te.eg/echannel/ File has unexpected size` | The ISP (Telecom Egypt) redirected the Debian mirror download to its portal page | Retried a few minutes later: all images built |
| 5 | Postgres "superuser password is not specified", MinIO "Invalid credentials" | `infra/secrets/` had never been generated on this laptop. The first `compose up` made Docker Desktop create **every missing secret file as an empty directory**. `gen-keys.sh` then wrote "created" but `mv -f x.tmp <dir>` moved each file *into* the directory (in Git Bash `[ -s dir ]` is false for an empty NTFS directory) | With the member's approval: `docker compose down`, deleted the Docker-created directories (not `fcm-service-account.json`), ran `gen-keys.sh` again, checked from a container that every entry is a file (sizes only, no values) → stack healthy. Proposal in §9 |
| 6 | Live run impossible: emulator died once, then "CityPulse isn't responding" (system apps `com.android.phone`, GMS and the keyboard also hit ANRs) | 8 GB host with **579 MB free**: the Docker VM (~3.7 GB) + emulator (2.5 GB) + Play Store updates inside the emulator. App ANR reasons were `flutter_foreground_task` `RebootReceiver` on `MY_PACKAGE_REPLACED`, "failed to complete startup", and "no focused window" (caused by my own key events during start-up). None point at app code | Stopped (member's instruction): emulator gone, `docker compose down`. Live ACs handed over to Shahd (§7) |
| 7 | `make` not available in Git Bash | Not installed on this laptop | Ran the underlying script `bash infra/scripts/gen-keys.sh` / plain `docker compose` |
| 8 | Live run (Shahd), step 13, first try: phone field empty, so the client-side validation "Enter an Egyptian mobile number…" was shown and no request was sent | The test harness sent `input tap`/`input text` before the relaunched login form was ready, so the phone text was lost. Not an app bug | Relaunched, waited for the form, retried: offline toast as expected |
| 9 | Live run, step 10b: airplane mode alone does not make the emulator offline for this app | `adb reverse` forwards `localhost:8080` over the adb link, which airplane mode does not cut | Also removed the `adb reverse` tunnels for the test and restored them afterwards (§4) |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | ~~AC2–AC5 live run not done~~ **Closed:** verified live by Shahd on 2026-12-05 (§3, §4) | — | — |
| 2 | **Lost refresh response:** if `/auth/refresh` succeeds on the server but the answer never reaches the phone, the app keeps the old (now revoked) refresh token; the next refresh is seen as **reuse** → every session of the user is revoked → login screen | Rare (connection dropped mid-response); user must sign in again | Accept for M3 (the server's rotation design, P1-03). A server-side grace window for the just-rotated token would remove it (ADR) |
| 3 | Restored offline **without** a cached user JSON (e.g. storage written by an older build) → login screen, refresh token kept | Only users who never completed a login with this build | None needed; the next online start restores normally |
| 4 | Logout while restored offline (no access token yet) skips `/auth/logout` (it needs a Bearer) | Local session cleared; the server-side refresh token is not revoked and expires after 30 days | Acceptable (amendment 3: local always clears). Could refresh-then-logout later |
| 5 | A deep link to `/sos` during start-up goes to `/splash`, then to the role home, not back to `/sos` | Cold start from an SOS deep link needs one more tap (the SOS bar is on every citizen screen) | P4-05 (SOS) may carry the target through `/splash?from=` |
| 6 | **Server vs client phone rule, one edge:** Python's `\d` matches Unicode digits, so the server accepts e.g. `010١٢٣٤٥٦٧٨` (ASCII `010` + Arabic-Indic digits) and would store non-ASCII digits. Dart's `\d` is ASCII-only, so the app rejects it. The login field only allows ASCII digits anyway | No user impact from the app; data-quality risk on the server | Identity: compile `_NATIONAL` with `re.ASCII` (§9) |
| 7 | WebSocket close codes are in SAD **Table 4.6**, not Table 4.10 (amendment 4 asked to check 4.10): Table 4.10 only lists REST problem `code` families. 4000 and 4401 are defined in Table 4.6 (also 4403, 4404, 4408), so the client uses Table 4.6. The auth frame `{"type":"auth","token":…}` is Table 4.6/4.7 and P1-05 R7 | None | Task-template wording (§9) |
| 8 | **Doc conflict (Q2):** P1-05 §3.1 says cleartext only for `localhost`/`10.0.2.2`; P0-05's debug-only `network_security_config.xml` allows cleartext to any host so `env/lan.json` (laptop LAN IP) works. Left unchanged (member's decision); release builds stay HTTPS-only | Debug builds only | Architect confirms or narrows in a later task |
| 9 | `infra/secrets/fcm-service-account.json` is still an **empty directory** on this laptop (member's choice) | Local push stays `PUSH_PROVIDER=log`; a container that mounts it sees a directory | Delete the directory before placing a real FCM key |
| 10 | `flutter_foreground_task`'s `RebootReceiver` hit an ANR on `MY_PACKAGE_REPLACED` on the starved emulator | Seen only under extreme memory pressure | Watch in P4-05 (foreground service) on a normal machine |
| 11 | `/dev/kit` toast buttons are labelled with the raw tone names (`info`, `error`, …) | Debug-only screen | Fine; localise if the dev kit is ever shown to users |
| 12 | `mobile.yml` has not run for this branch | AC6 unverified | Open the PR; paste CI here |
| 13 | **Offline cold start: 3.95 s to home in a debug build (target ~2 s)** (live check 10b). The offline path is fast: the refresh fails 0.34 s after the first frame and there is no 10 s timeout wait. About 3.6 s is process + debug-engine start-up before the first frame. The online cold start was 5.25 s | In debug, a citizen in an emergency waits ~4 s for the SOS bar on a cold start | Measure the same scenario on a `--profile` or `--release` build (and on a real phone) to separate debug overhead from app time. If it is still > 2 s, profile what runs between Dart `main` (first app log, `push enabled`, at +2.3 s) and the first frame (+3.6 s) |

## 7. Manual human steps needed
**Steps 1 and 4–15 + 10b verified live by Shahd on 2026-12-05 (steps 2–3 skipped: secrets and stack already done). Evidence in §3/§4.**

**Live run (Shahd, or any machine that can run Docker and an emulator together; 16 GB RAM recommended).** Screenshots go to `docs/m3/reports/assets/P1-05-<name>.png`. Seed password: `CityPulse-dev-2026` unless `SEED_USER_PASSWORD` is set in `.env`.

- [x] 1. Get the branch: `git fetch origin && git switch feat/P1-05-mobile-core` (or the PR head).
- [x] 2. (skipped: done before this run) Secrets **before the first `compose up`**: `make keys` (or `bash infra/scripts/gen-keys.sh`). If `infra/secrets/` contains **directories** with secret names (made by an earlier `compose up`), delete them first, then run it again.
- [x] 3. (skipped: stack already up and healthy) Stack: `docker compose up -d --build`, then check `curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8080/api/identity/.well-known/jwks.json` → `200` (and `make smoke`).
- [x] 4. App deps: `cd frontend/mobile && flutter pub get && dart run build_runner build`.
- [x] 5. Emulator + ports: `flutter emulators --launch <id>` → `adb reverse tcp:8080 tcp:8080 && adb reverse tcp:9000 tcp:9000` → `adb logcat -c` → `flutter run -d emulator-5554 --dart-define-from-file=env/local.json`.
- [x] 6. **AC2 manager:** sign in `01000000001` → "Please use the web console" → screenshot `P1-05-manager.png` → **Sign out**.
- [x] 7. **AC2 worker:** `01000000004` (Omar Roads Worker) → crew screen → `P1-05-worker.png` → sign out (top bar icon).
- [x] 8. **AC2 verified citizen:** `01000000009` (Sara, VERIFIED) → home with the red SOS bar → `P1-05-citizen-verified.png` → sign out.
- [x] 9. **AC2 unverified citizen:** `01000000010` (Ali, UNVERIFIED) → onboarding → `P1-05-citizen-onboarding.png` → tap **Emergency SOS** → SOS screen opens → `P1-05-sos-unverified.png`. Stay signed in.
- [x] 10. **AC3 restore:** kill the app (`adb shell am force-stop com.citypulse`) and reopen it from the launcher → splash, then onboarding again **without** the login screen → `P1-05-restore.png`.
- [x] 10b. **Extra (Shahd): offline cold start:** citizen `01000000009` signed in → airplane mode on (and `adb reverse` removed, §5 #9) → force-stop → reopen → home with the SOS bar in 3.95 s (debug; target ~2 s, §6 #13), no 10 s splash wait → tap SOS → SOS screen opens → `P1-05-offline-cold-start.png`, `P1-05-offline-sos.png` → airplane mode off, `adb reverse` restored.
- [x] 11. **AC3 revoke:** sign out in the app. Proof that logout revokes the refresh token on the server: re-run the curl sequence in §4 (login → refresh → logout → refresh ⇒ `401 TOKEN_REVOKED`), printing only statuses. Paste the output.
- [x] 12. **AC4 wrong password:** `01000000009` + `wrong-password` → toast "Phone number or password is wrong." → `P1-05-wrong-password.png`.
- [x] 13. **AC4 offline:** `docker compose stop gateway` → sign in → toast "You're offline. Check your connection and try again.", no crash → `P1-05-offline.png` → `docker compose start gateway`.
- [x] 14. **AC5 log grep** (must print nothing):
  `adb logcat -d | grep -E "01000000001|01000000004|01000000009|01000000010|\+2010000000|CityPulse-dev-2026|wrong-password|eyJ[A-Za-z0-9_-]{20,}|refresh_token"`
  Also paste `adb logcat -d | grep "\[CityPulse\]" | head -20` to show what *is* logged (method, path, status, role only).
- [x] 15. Add the screenshots and outputs to §3/§4, then commit `docs(mobile): add P1-05 live-run evidence [P1-05]`.

**Member:**
- [ ] Open the PR `feat/P1-05-mobile-core` → `dev`; paste the CI checks into §3 AC6 / §4.
- [ ] After each `git pull`: `dart run build_runner build` in `frontend/mobile` (`gen/` and `*.g.dart` are gitignored).

## 8. Contract & architecture checks
- [x] Endpoints / fields / error codes match SAD Table 4.3, P1-03 §10 and D-M3-18 exactly: `/api/identity/auth/{login,refresh,logout}`, `/api/identity/me`. DTO fields = `docs/api/openapi-identity.json`. Codes: `INVALID_CREDENTIALS`, `ACCOUNT_DISABLED`, `AUTH_REQUIRED`, `TOKEN_*`, `AUTH_ROLE_FORBIDDEN`, `KYC_REQUIRED`, `VALIDATION_FAILED`, `SERVICE_UNAVAILABLE`. Client-only synthetic codes `NETWORK_UNAVAILABLE` / `HTTP_ERROR` are never sent (R2). WS close codes from SAD Table 4.6 (§6 #7)
- [x] Mobile layer check passes (`3 domain files checked`, all pure Dart). `core/` never imports `features/`
- [x] No secrets or PII in code, logs, fixtures or commits: request log = method + path + status; `SessionState`, `SessionUser`, `JwtClaims`, `GeoPoint`, `PhoneNumber` and `Problem` have PII-free `toString`. The JWT `phone` claim is not decoded. Test fixtures use fake tokens. No secret file was read or printed; `infra/secrets/` is gitignored
- [x] OpenAPI: n/a (no routes changed)
- [x] Design System tokens only (`no_raw_colors_test` passes; `CpSpace`/`CpRadius`/`CpType`/`CpSize`; `EdgeInsetsDirectional`; Phosphor icons; touch targets ≥ 48 dp via `CpButton`)
- [x] No AI attribution: `git log --format='%(trailers)' origin/dev..HEAD` → empty; no "Generated with" / session link
- [x] Commits authored by `david-atef26 <david.atif.10@gmail.com>`; the live-run evidence commit by `shahd-soud`

## 9. Proposed design changes (for the architect → ADR / doc updates)
| Proposal | Reason | Affected docs |
|---|---|---|
| `infra/scripts/gen-keys.sh` / `.ps1`: treat an existing **directory** at a secret path as an error (or remove it if empty), and make `compose up`/`make up` check that the secret files exist first | Docker Desktop silently turns every missing secret file into a directory on the first `compose up`; `gen-keys.sh` then moves the new file *into* it and reports "created" (§5 #5) | `infra/scripts/*`, README "first run", CLAUDE.md §6 (`make keys` before the first `up`) |
| Identity `normalize_phone`: compile `_NATIONAL` with `re.ASCII` | Python `\d` accepts Arabic-Indic digits after an ASCII prefix (§6 #6). The client already enforces ASCII | `backend/packages/identity/src/identity/domain/users.py` (identity task) |
| Server grace window (e.g. 30 s) for the just-rotated refresh token | Removes the "lost refresh response → reuse → global logout" edge (§6 #2) | ADR-008 / D6-2, SAD Table 4.3 |
| Task-template wording: WebSocket close codes are in SAD **Table 4.6**, not 4.10 | Amendment 4 / P1-05 R7 | `docs/m3/tasks/*` (P4-02, P4-05) |
| Note in CLAUDE.md §7.2 that `lib/core/l10n/gen/` is gitignored and regenerated | The advisor/plan assumed it was tracked | CLAUDE.md §7.2 |
| Decide the debug cleartext scope (task text vs P0-05 config) | §6 #8 | `docs/m3/tasks/P1-05.md`, P0-05 config |
| Record the hardware need: Docker stack + Android emulator needs ≥ 16 GB RAM; 8 GB laptops should use a physical phone (`adb reverse`) or split stack/emulator across two machines | §5 #6 | `docs/m3/G1_CHECKLIST.md` / README |

## 10. Notes for the next task / reviewer
### `ApiClient` (`lib/core/network/api_client.dart`)
```dart
final apiClientProvider;                       // keepAlive, one instance (trace + auth interceptors)
class ApiClient {
  Future<Object?> get(String path, {Map<String, dynamic>? query, Map<String, String>? headers});
  Future<Object?> post(String path, {Object? body, Map<String, String>? headers});
  Future<Object?> put(...);  Future<Object?> patch(...);  Future<Object?> delete(...);
  final Dio dio;                               // escape hatch; convert errors with ProblemMapper.fromDioException
}
// Every failure throws Problem {code, title, status, detail, instance, traceId, retryable, extra, errors}.
String ProblemMapper.message(AppLocalizations l10n, Problem p);   // plain-language text
String uuidV4();                                                  // Idempotency-Key (P3-x civic intake, P4-x SOS)
```
```dart
try {
  final json = await ref.read(apiClientProvider).post('/api/civic/tickets',
      body: dto.toJson(), headers: {'Idempotency-Key': uuidV4()}) as Map<String, dynamic>;
} on Problem catch (p) {
  if (!context.mounted) return;
  CpToast.show(context, ProblemMapper.message(AppLocalizations.of(context), p), tone: CpToastTone.error);
  // CpErrorState(title: …, retryable: p.retryable, onRetry: …) for full-screen errors
}
```
Paths are absolute from the gateway root (`/api/<service>/…`). Never call `/auth/*` through it; use `SessionController`.

### `SessionController` (`lib/core/auth/session_controller.dart`)
```dart
final sessionControllerProvider;               // keepAlive Notifier<SessionState>
SessionState {loggedIn, role, kycStatus, userId, fullName, restoring}
Future<void> restore();                        // runs once at start-up automatically (idempotent)
Future<void> login(String phoneNumber, String password);   // throws Problem
Future<String?> refresh();                     // single-flight; null if failed (session ended or kept offline)
Future<void> logout();                         // local first, then best-effort /auth/logout; signOut() = alias
Future<String?> freshAccessToken({Duration margin = const Duration(seconds: 60)});
String? get accessToken;                       // memory only
```
```dart
final session = ref.watch(sessionControllerProvider);
if (session.kycStatus != KycStatus.verified) { /* show the KYC prompt */ }
await ref.read(sessionControllerProvider.notifier).logout();   // router → /login
```
After e-KYC (P2-05), call `refresh()`: a new `kyc_status` claim updates `SessionState`, and the router moves the citizen from `/onboarding` to `/home`. Tests: `test/helpers/fake_session.dart` (`SessionHarness`, `FakeIdentity`, `fakeJwt`, `MemorySessionStore`).

### `LocationService` (`lib/core/location/location_service.dart`)
```dart
final locationServiceProvider;                 // keepAlive
Future<LocationAccess> checkAccess();          // granted | denied | deniedForever | serviceDisabled
Future<LocationAccess> ensureAccess({required Future<bool> Function() explain,
    required Future<bool> Function(LocationAccess reason) offerSettings});
Future<GeoPoint> currentPosition({bool allowMocked = false});   // high accuracy, 10 s
Stream<GeoPoint> positionStream({Duration interval = const Duration(seconds: 3), bool allowMocked = false});
GeoPoint {lat, lng, accuracyM, capturedAt (UTC), isMocked};  toLatLng() → {"lat","lng"}
// MockLocationException(point) · LocationUnavailableException(reason)
```
```dart
final loc = ref.read(locationServiceProvider);
if (await loc.ensureAccess(explain: () => showWhyDialog(context), offerSettings: (_) => showSettingsDialog(context))
    != LocationAccess.granted) return;
try {
  final p = await loc.currentPosition();       // civic completion photo: mocked → reject
} on MockLocationException { /* show "Turn off mock location" */ }
```
**For P4 (SOS) — amendment 5:** SOS must **flag** mocked positions and **never block** them. Use `currentPosition(allowMocked: true)` / `positionStream(allowMocked: true)` and send `isMocked` with the alert (e.g. for the dispatcher), or catch `MockLocationException` and use `e.point`. A person in danger must never be stopped by R-11. Only civic flows (completion photo geofence, FR-10) reject mocked fixes.

### `WsClient` (`lib/core/realtime/ws_client.dart`)
```dart
final wsClientFactoryProvider;                 // WsClientFactory.create(String path) → WsClient
void connect();  Future<void> close();  Future<void> dispose();
bool send(Map<String, dynamic> frame);         // false unless open; > 16 KB throws
Stream<Map<String, dynamic>> get frames;       // decoded server frames (ping handled internally)
WsState get state;  Stream<WsState> get states;   // connecting | open | reconnecting | closed
int? get lastCloseCode;                        // e.g. 4000 = alert final
```
```dart
final ws = ref.read(wsClientFactoryProvider).create('/ws/emergency/$alertId/track')..connect();
ws.frames.where((f) => f['type'] == 'status').listen((f) => /* update UI */);
ws.send({'type': 'gps', 'seq': seq, 'lat': p.lat, 'lng': p.lng, 'acc': p.accuracyM, 'ts': p.capturedAt.toIso8601String()});
// on ws.states == closed && ws.lastCloseCode == WsCloseCodes.alertFinal → stop tracking
```
Channel logic (`ready`/`last_seq` resume, `gps_batch`, `call.*` frames) is P4-05's. Tests fake `WsConnection` (`test/core/realtime/ws_client_test.dart`).
