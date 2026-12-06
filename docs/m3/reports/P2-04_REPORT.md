# P2-04 — Completion Report

| Field | Value |
|---|---|
| Task | P2-04 — Mobile onboarding A: sign-up + OTP, forgot password, onboarding hub, `CpAddressPinPicker` + address form |
| Member | David Atif (`david-atef26`) |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `feat/P2-04-onboarding-account-address` @ `8dfc0ce` (code: `53d2fc4` feature + `230509c` review fixes + `8dfc0ce` row 8 fix; `b697072` Shahd's live check); this report update is the last commit |
| PR | #29 open |
| Rebased on `origin/dev` at | `406b558` (P2-02 merged; it touched no `frontend/mobile` file) |
| Overall status | ⚠️ Complete with one open item: live §4b row 8 (AC5) failed and is fixed in `8dfc0ce`, waiting for Shahd's rerun of row 8 |

## 1. Summary
- **Sign-up.** Phone → `POST /otp/request {SIGNUP}` → six-box OTP screen → name + password → `POST /signup` → new `SessionController.adoptSession(...)` → the router lands on `/onboarding`.
  - There is no "check code" endpoint, so the code is checked by `/signup`.
  - `OTP_INVALID`, `OTP_EXPIRED` and `OTP_ATTEMPTS_EXCEEDED` send the user back to the OTP screen with the boxes cleared. The name and password are kept.
- **Forgot password.** Phone → `otp/request {RESET}` → the same OTP widget → new password → `POST /auth/password-reset` → 204 → `/login` with the toast "Password changed. Sign in with your new password."
  - The flow never says whether the number has an account.
- **Onboarding hub (`/onboarding`).** It replaces the P0-05 placeholder and shows four steps:
  - Account ✓
  - Home address, done when `GET /me` has an `address`
  - Identity check → `/onboarding/kyc`, a placeholder that P2-05 replaces
  - Waiting for review, from `SessionState.kycStatus`

  The next step is the primary button. `CpSosBar` and sign-out stay on the screen.
- **`CpAddressPinPicker` (core Design System widget).**
  - Fixed centre pin over a MapLibre / OpenFreeMap map, with the OSM attribution visible.
  - The lookup runs 600 ms after the map stops moving, and only the latest answer is used.
  - On `503 GEOCODING_UNAVAILABLE`, any other error, or a 6 s timeout, the chip says "Couldn't find the address — type it in" and the fields must be typed.
  - All the logic is in `AddressPinLogic`, which is tested without a platform view.
- **Location.** On open, the address screen runs the P1-05 permission flow: an explanation dialog, then the system request.
  - If permission is denied or GPS is off: Cairo centre plus a "Use my location" chip. Tapping the chip also offers the system settings.
  - A mocked fix is used without any message (R-11 only matters for SOS and crew).
  - A GPS fix that arrives before the map exists is applied once the map attaches, so the saved `home` always matches the drawn pin.
- **Address form.** It saves with `PUT /me/address`, sending `null` for empty optional fields (never `""`). It then refreshes the hub's `GET /me` and goes back to the hub with step 2 checked.
- **Approved core changes:**
  - `Problem.retryAfter`, read from the `Retry-After` header on 429/503.
  - Arabic-Indic (٠-٩) and Persian (۰-۹) digits are turned into ASCII in every phone field (login included) and in the OTP boxes.
  - `tool/check_layers.sh` now also checks nested `domain/` folders.

## 2. Files created / edited
All under `frontend/mobile/`.

| Path | Action | What changed |
|---|---|---|
| `lib/core/auth/session_controller.dart` | edited | New `adoptSession({accessToken, refreshToken, user})`. `login` now calls it, so login behaviour is unchanged and the existing session tests still pass. |
| `lib/core/network/problem.dart`, `problem_mapper.dart` | edited *(approved out of scope)* | `Problem.retryAfter` (int seconds). `ProblemMapper.parseRetryAfter` reads delta-seconds on 429/503 only. |
| `lib/core/design_system/components/cp_address_pin_picker.dart` | created | `CpAddressPinPicker`, `AddressPinLogic`, `PinMapController`, `PinAddress`, `PinLatLng`, and the MapLibre implementation |
| `lib/core/design_system/dev_kit/dev_kit_screen.dart` | edited | Third tab with the picker and a canned lookup. It is only built when `showMap` is true, so the dev-kit test never builds a map view. |
| `lib/core/l10n/app_en.arb`, `app_ar.arb` | edited | 73 new keys appended at the end, prefixed `signup` / `otp` / `reset` / `onboarding` / `address` (including `resetForgotPassword`, `resetBackToSignIn` and 8 `addressLocation*` dialog strings). There are 5 ICU placeholders. |
| `lib/app/router/routes.dart`, `role_guard.dart`, `app_router.dart` | edited | 8 new routes and `Routes.publicRoots`. `isPublicRoute()` makes `/login`, `/signup/**` and `/reset/**` public. OTP and details screens are child routes of their flow's phone screen; onboarding sub-screens are children of `/onboarding`. |
| `lib/features/auth/domain/{digits,account_rules,otp_flow}.dart` | created | `toAsciiDigits`; password, name and OTP rules; `OtpPurpose`, `OtpChallenge`, `OtpFlowStep`, `OtpFailure(Kind)`, `OtpProblemCodes`, `OtpFlowState` (pure Dart) |
| `lib/features/auth/domain/auth_repository.dart` | edited | `validateCredentials` turns Eastern digits into ASCII before parsing |
| `lib/features/auth/data/otp_api.dart` | created | `OtpApi.requestCode` and `resetPassword` on the normal `ApiClient`; `mapOtpProblem` maps a problem to an `OtpFailure` |
| `lib/features/auth/presentation/controllers/{otp_flow_support,reset_flow_controller}.dart` | created | Shared flow state changes; the reset-flow notifier (kept alive, reset by `start()`) |
| `lib/features/auth/presentation/widgets/{otp_code_field,otp_step_view,phone_step_view,password_field,ascii_digits_formatter,otp_flow_navigation}.dart` | created | Shared by sign-up and reset |
| `lib/features/auth/presentation/{otp_messages.dart, screens/reset_screens.dart}` | created | Error text for flow failures; `ResetPhoneScreen` (with a "Back to sign in" link, since the flow replaces the page stack), `ResetOtpScreen`, `ResetPasswordScreen` |
| `lib/features/auth/presentation/screens/login_screen.dart` | edited | `kSignUpEnabled = true`. "Create account" and "Forgot password?" both clear their flow's state before opening it. The phone field uses `AsciiDigitsFormatter.phone()`. |
| `lib/features/onboarding/account/data/signup_repository.dart` | created | `SignupResponse` (freezed; it has no `expires_in`, unlike login) and `SignupRepository` (`/signup` → `adoptSession`) |
| `lib/features/onboarding/account/presentation/{controllers/signup_flow_controller,screens/signup_screens}.dart` | created | Sign-up notifier; `SignupPhoneScreen`, `SignupOtpScreen`, `SignupDetailsScreen` |
| `lib/features/onboarding/address/{domain/home_address,data/address_repository}.dart` | created | `HomeAddressDraft.validate()` (P2-01 R5 limits) and `toAddress()` (empty optional fields become `null`); `lookup` and `save` |
| `lib/features/onboarding/address/presentation/{controllers/address_save_controller,screens/address_screen}.dart` | created | Validate, `PUT`, then refresh the hub provider; the screen with the picker, the 6 fields and the P1-05 permission flow (explain and settings dialogs) |
| `lib/features/onboarding/hub/{domain/onboarding_progress,data/onboarding_profile_repository}.dart` | created | Step states; `onboardingHasAddressProvider` (`GET /me`, no automatic retry) |
| `lib/features/onboarding/hub/presentation/{onboarding_hub_screen,kyc_placeholder_screen}.dart` | created | Hub; the `/onboarding/kyc` placeholder |
| `lib/features/onboarding/presentation/screens/onboarding_screen.dart` | deleted *(approved out of scope)* | The P0-05 placeholder, replaced by the hub (git records it as renamed to `kyc_placeholder_screen.dart`) |
| `tool/check_layers.sh` | edited *(approved out of scope)* | `^lib/features/[^/]+/domain/` → `^lib/features/.+/domain/` |
| `test/helpers/{fake_http,pump_app}.dart` | edited | `FakeReply(headers:)`, so a test can send `Retry-After`; `pumpApp(overrides:)` |
| `test/helpers/fake_onboarding_api.dart`, `test/features/onboarding/onboarding_test_app.dart` | created | Fake P2-01 endpoints; a small router plus session harness for the onboarding screens |
| `test/**` (11 new test files, 5 edited) | created / edited | See §3 and §4 |

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| `lib/core/network/problem.dart`, `problem_mapper.dart` (+ `test/core/network/problem_test.dart`) | Approved by David at "go" (change 1): `Retry-After` reaches the feature code as `Problem.retryAfter`. |
| `tool/check_layers.sh` | Approved (option A). The old pattern skipped nested `domain/` folders such as `onboarding/account/domain/`. Proof is in §4. |
| `lib/features/onboarding/presentation/screens/onboarding_screen.dart` (deleted) | Approved. The hub replaces it, and nothing else referenced it apart from `app_router_test`, which now uses `OnboardingHubScreen`. |

These are inside the fence but worth knowing:
- The OTP widget, phone step and password field live in `features/auth/presentation/widgets/`, because both flows use them and reset belongs to `auth`. `features/onboarding/account` imports them (one direction only, onboarding → auth).
- I created nothing under `features/onboarding/kyc/**`, which P2-05 owns.

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ | `dart format` clean, `build_runner` built, `flutter analyze` "No issues found!", `flutter test --exclude-tags golden` "+425: All tests passed!" (342 before), `check_layers: OK (8 domain files checked)` (3 before). Output in §4. |
| AC2 | ✅ | **Colours:** no `Color(0x…)`, `Color.fromARGB` or `Color.fromRGBO` in the changed files, and `no_raw_colors_test` passes. Colours come from `CpSemanticColors`, sizes from `CpSpace` / `CpSize` / `CpRadius`. **l10n:** all 73 strings are in both ARB files (`l10n_test` "same keys" passes). **RTL (widget tests in Arabic):** `onboarding_hub_test` "Arabic: RTL"; `cp_address_pin_picker_test` "Arabic: RTL layout, chip text in Arabic"; `otp_code_field_test` "Arabic locale: boxes still read left-to-right" (digit boxes stay left-to-right inside the RTL layout); the existing `login_screen_test` Arabic test. |
| AC3 | ✅ | Grep in §4. The only log calls in changed `lib/` files are the existing `session:` lines in `session_controller.dart` (role or problem code only). The new feature files contain **no** `print`, `debugPrint`, `AppLog` or `log(` calls. `signup_flow_controller_test` "no phone number, code, password or token in any log line" captures `debugPrint` and the trace logs through a whole sign-up, and finds none of `01012345678`, `+201012345678`, `123456`, `Live-pass-2026`, `rt-signup`. `toString()` of `OtpFlowState`, `OtpChallenge`, `HomeAddress(Draft)`, `PinAddress` and `AddressSuggestion` shows no personal data. |
| AC4 | ✅ | Live by Shahd, 2026-12-06 (§4b rows 1–2): sign-up → hub, address saved → step 2 checked. |
| AC5 | ❌ | Live by Shahd, 2026-12-06 (§4b rows 3–8): five of six rows pass. **Row 8 fails:** after a failed lookup the chip says "Couldn't find the address — type it in", but the fields keep the previous lookup's address (§6 #8). |
| AC6 | ✅ | Live by Shahd, 2026-12-06 (§4b rows 9–10): password reset → login works; existing number → "already has an account". |
| AC7 | ⏳ | PR #29: CI green on `8dfc0ce` (`mobile` pass 8m7s, `agent-docs`, `protected-docs`, `no-ai-attribution` pass; runs 47662209369 / 47662209400). Waiting for Shahd's rerun of §4b row 8 before merge. |

**R7 test mapping**

| R7 requirement | Test file and test name |
|---|---|
| OTP widget: paste fills all boxes and auto-submits on the 6th digit | `otp_code_field_test`: "paste of six digits fills all boxes and auto-submits once", "digits one by one: auto-submit only on the sixth" |
| OTP widget: countdown, then resend | `otp_code_field_test`: "countdown from resend_after, then "Resend code" is enabled" |
| OTP widget: boxes cleared on `OTP_INVALID` | `otp_code_field_test`: "OTP_INVALID: boxes cleared (clearEpoch) and the message shown" |
| Sign-up controller: success and every error code | `signup_flow_controller_test` (14 tests): success; 409 on `otp/request` and on `/signup`; 422 `OTP_INVALID`; 410; 429 `OTP_LIMIT` with `Retry-After: 42`; 429 `OTP_ATTEMPTS_EXCEEDED` with no header; `VALIDATION_FAILED` on field `password`; offline; client-side checks; Arabic digits |
| `adoptSession` | `session_controller_test` group "adoptSession() (P2-04 sign-up)" (3 tests) |
| Reset flow: happy path and 410 | `reset_flow_controller_test` (5 tests), plus the end-to-end test "forgot password: RESET → code → new password → /login with the toast" |
| Picker logic | `cp_address_pin_picker_test`: "debounce: 5 camera-idle events within 600 ms → one lookup", "latest wins", "503 … → failed + manual", "timeout → manual", "recenter moves the map" |
| Address form | `home_address_test` (validation, PUT body shape, `null` optional fields); `address_screen_test` "503 … empty fields are required, nothing sent" and "lookup fills … save → PUT body → back to the hub"; row 8 fix: "row 8: 200 fills, pin moves, 503 → the auto-filled fields are cleared and required, nothing sent" and "row 8: 200 fills, user edits Street, pin moves, 503 → Street keeps the typed text, the other two are cleared" |
| Location and permission | `address_screen_test`: "GPS fix (even a mocked one) moves the pin there; the PUT sends that point", "permission not granted yet: explanation first; "Not now" → Cairo + chip, nothing requested", ""Use my location" → explain → Continue → denied forever → settings offer → Open settings"; `cp_address_pin_picker_test`: "recenter before the map exists waits for attach, then moves the camera" |
| Router | `role_guard_test` group "P2-04 public flows": signed-out users can open each sign-up/reset route; signed-in users are redirected away; unverified users go to `/onboarding`; `/sos` is still reachable |
| End to end on the real router | `signup_screens_test` (7 tests), including "every sign-up / reset path resolves to its own page" and "reset phone screen links back to /login" |

No test creates a real MapLibre view: a fake `PinMapBuilder` and controller stand in for it.

## 4. Verification commands — real results
Run on David's laptop (Windows, Git Bash), on the final branch (`8dfc0ce` + this report) rebased onto `origin/dev@406b558`. No Docker and no emulator (D-M3-22).

```text
$ cd frontend/mobile && flutter pub get
Try `flutter pub outdated` for more information.          (exit 0)

$ dart format --set-exit-if-changed .
PathNotFoundException: Directory listing failed, path = '.\build\flutter_image_compress_common\.transforms\…\handle\common\*'
  → local-only: a gitignored Gradle `build/` folder from the P1-05 Android run is deeper than the Windows path limit. See §5 #3.
$ git ls-files '*.dart' | xargs dart format --set-exit-if-changed   # exactly the Dart files CI sees (no generated files)
Formatted 115 files (0 changed) in 0.31 seconds.          (exit 0)
# (`git ls-files frontend/mobile | grep '\.dart$' | grep -vE '/(lib|test|tool)/'` lists nothing: every tracked Dart file is under lib/, test/ or tool/.)

$ dart run build_runner build --delete-conflicting-outputs
Built with build_runner/aot in 10s; wrote 2 outputs.

$ flutter analyze
No issues found! (ran in 67.3s)

$ flutter test --exclude-tags golden
00:26 +425: All tests passed!

$ bash tool/check_layers.sh
check_layers: OK (8 domain files checked)
```

**`check_layers.sh` fix (option A): count before and after, and proof that it now fails**
```text
# before (origin/dev, old regex ^lib/features/[^/]+/domain/):
check_layers: OK (3 domain files checked)
# after (this branch):
check_layers: OK (8 domain files checked)    # +5: auth/domain/{digits,account_rules,otp_flow}, onboarding/{address,hub}/domain/*

# probe: temporary lib/features/onboarding/zz_probe/domain/probe.dart containing `import 'package:dio/dio.dart';`
$ bash tool/check_layers.sh
Layer violation: domain/ must be pure Dart (no flutter, dio, riverpod, flutter_webrtc, maplibre):
lib/features/onboarding/zz_probe/domain/probe.dart:1:import 'package:dio/dio.dart';
exit=1
# the same tree with the old regex:
(old regex: no match -> would have passed)
# probe deleted, then:
check_layers: OK (3 domain files checked)
```

**AC3 grep:** `print` / `debugPrint` / `AppLog` / `log(` in every `lib/` Dart file this branch changes or adds:
```text
lib/core/auth/session_controller.dart:92:    AppLog.info('session: signed in (role ${role.wire})');
lib/core/auth/session_controller.dart:112:   AppLog.info('session: signed out');
lib/core/auth/session_controller.dart:117:   AppLog.warn('session: server logout failed; local session cleared');
lib/core/auth/session_controller.dart:155..299  (9 more existing P1-05 'session: …' lines: role / problem code only)
(no match in any other changed or new file)
```
Requests are logged only by the existing `TraceInterceptor` as `HTTP <method> <path> → <status>`, with the path only. The lookup's `lat` / `lng` are query parameters and are never logged.

Golden tests (`flutter test --tags golden`) were not run: no golden widget changed.

**PR CI (#29, head `8dfc0ce`):**
```text
$ gh pr checks 29
agent-docs         pass  6s
mobile             pass  8m7s
no-ai-attribution  pass  5s
protected-docs     pass  5s
```

### 4b. Live verification by proxy (D-M3-22)
| Step (task §4) | Run by | Result | Evidence |
|---|---|---|---|
| AC4: new citizen sign-up with a fresh phone number; code from `docker compose logs worker` (console provider) → lands on the hub | Shahd | ✅ Hub "Set up your account" with Account checked; worker printed `OTP for +20…01: <code>` (number masked) | `docs/m3/reports/assets/P2-04-live-signup.png` |
| AC4: address pin with `GEOCODER_PROVIDER=fake` (chip fills) → save → step 2 checked | Shahd | ✅ Fake lookups → 200, `PUT /me/address` → 200, hub shows Home address checked (the screenshot shows the hub after the save, not the map) | `docs/m3/reports/assets/P2-04-live-address.png` |
| AC5: wrong code → message | Shahd | ✅ `/signup` → 422, "That code is not right. Check the SMS and try again." | |
| AC5: wait for expiry, or use an old `otp_id` → 410 path (message + "Resend code" enabled) | Shahd | ✅ Code left past its 5 min TTL → `/signup` 410 → OTP screen: "This code has expired. We'll send you a new one.", boxes cleared, "Resend code" enabled | |
| AC5: resend after the 60 s countdown | Shahd | ✅ "Resend code" → `otp/request` 202, new code → `/signup` 201 → hub | |
| AC5: stop the identity container → offline / 503 message, no crash | Shahd | ✅ `/auth/login` → 503, "CityPulse is busy right now. Try again in a moment.", app stayed on Sign in with input kept | |
| AC5: `GEOCODER_PROVIDER=nominatim` + contact email → real Cairo address in the chip | Shahd | ✅ Chip "ميدان التحرير, باب اللوق, القاهرة"; Governorate / District / Street filled; OSM attribution visible | `docs/m3/reports/assets/P2-04-live-nominatim.png` |
| AC5: email removed → "Couldn't find the address — type it in" + manual fields | Shahd | ❌ Lookup → 503 and the chip shows "Couldn't find the address — type it in", but the fields kept the Tahrir address from the previous lookup (200) while the pin was in Maadi (§6 #8) | `docs/m3/reports/assets/P2-04-live-no-email.png` |
| AC6: forgot password on a seeded citizen → the new password works at login | Shahd | ✅ `auth/password-reset` → 204, "Password changed" toast, login with the new password → 200 → hub (account from row 5, not a seeded one: §6 #10) | |
| AC6: sign-up with an existing number → "This number already has an account. Sign in instead." | Shahd | ✅ `otp/request` → 409, red "This number already has an account. Sign in instead." + "Sign in instead" link | |

Run on Shahd's laptop (32 GB) at `b5920d7`: `docker compose up -d --build` + `SMOKE_STRICT=1 make smoke` (all green), emulator `citypulse_pixel` (Android, `adb reverse` 8080/9000), `flutter run --dart-define-from-file=env/local.json`. Providers switched per row with shell overrides on the identity container (`.env` unchanged). Emulator GPS set with `adb emu geo fix` (Tahrir; Heliopolis/Maadi for row 8). Test numbers in the synthetic `+2010000001xx` range.

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | The existing `phone_number_test` broke after Arabic digits were accepted inside `PhoneNumber.tryParse` | That test pins `tryParse` to reject what the server rejects (P1-06 ASCII-only), which is a deliberate contract | `PhoneNumber` stays strict. The conversion happens before it: input formatters, `validateCredentials`, and both flow controllers call `toAsciiDigits` first. A test documents both behaviours. |
| 2 | In the end-to-end test, `/signup/details` showed go_router's error page | The details route was nested under `otp`, so its real path was `/signup/otp/details` | OTP and details are now siblings under `/signup` and `/reset`. New test "every sign-up / reset path resolves to its own page" guards this. |
| 3 | `dart format --set-exit-if-changed .` crashes on this laptop | The gitignored `frontend/mobile/build/` from the P1-05 Gradle build has a path longer than Windows allows | I ran the same check on `lib test tool` (all tracked Dart files): 0 changed. CI runs on a clean Linux checkout without `build/`. Locally, `flutter clean` (or deleting `build/`) fixes it; I did not delete David's build output. |
| 4 | Address and hub widget tests never got their fake HTTP answers | Dio requests started inside the widget-test fake-async zone need fake time to pass | The `settle()` helper alternates `runAsync` (real time) with `pump(50 ms)` (fake time). |
| 5 | A perl edit double-encoded the Arabic text in `login_screen_test.dart` | Wide characters in a perl replacement re-encoded the whole file | Repaired the line and grep-checked every Dart and ARB file for mojibake: none. |
| 6 | A self-review before the report found three gaps (fixed in `8d85b5b`) | (a) The address screen only checked the permission and never asked; the chip skipped the explanation. (b) A GPS fix that arrived before the map existed updated `center` but not the camera, so the saved `home` could differ from the drawn pin. (c) After `context.go('/reset/otp')`, nothing led back to `/login`. | (a) P1-05 `ensureAccess` on open, with explain and settings dialogs. (b) `AddressPinLogic` keeps the pending move and applies it in `attach()`; the style-loaded callback reports the real camera. (c) "Back to sign in" link. Each has a test. |
| 7 | Live §4b row 8 failed (§6 #8): after a lookup ended in 503, the chip asked the user to type the address, but Governorate / District / Street still held the previous lookup's address (Tahrir) while the pin was in Maadi | `AddressScreen._onPin()` wrote the three fields only on `found` and never cleared them on `failed`; the existing widget test only covered a 503 on the first lookup, when the fields were still empty | Fixed in `8dfc0ce`: the screen remembers what the last successful lookup wrote. On any failed lookup (not found, 503, another error, timeout) it clears each of the three fields only if its text still equals that value, so typed text is kept; Building / Floor / Apartment are never touched; a later successful lookup fills them as before. Two new widget tests (names in §3), both fail on the old code and pass now. |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | Hub step 4 reads `kycStatus` from the session, which only changes on a token refresh or restore | After P2-05 submits, the hub shows PENDING only once the session updates | P2-05: after `POST /kyc`, poll `GET /kyc/status` and refresh tokens on `VERIFIED` (D7-2) |
| 2 | `OTP_EXPIRED` copy says "We'll send you a new one", but the app does not resend by itself: it enables "Resend code" at once | One extra tap | Keep (an automatic resend could hit `OTP_LIMIT`), or change the copy in the wrap-up |
| 3 | `OTP_ATTEMPTS_EXCEEDED` has no `Retry-After` from the server | The text is "Too many tries. Ask for a new code." instead of "Wait {n} seconds" | None needed; noted for the architect |
| 4 | After returning to the OTP screen with a code error, retyping the code opens the details screen again (prefilled), and the user taps "Create account" again | One extra tap | Optional: submit straight from the OTP screen when the details are already filled |
| 5 | When the OTP screen is rebuilt after an error from the details screen, the resend countdown restarts at the full `resend_after` (60 s). After `OTP_ATTEMPTS_EXCEEDED` the text says "Ask for a new code", but resend stays locked for up to 60 s. | Up to 60 s of waiting the server would not need | Store an absolute "resend allowed at" time in `OtpFlowState` instead of a duration |
| 6 | The ARB keys `onboardingTitle` and `onboardingBody` (old placeholder) are no longer used | Dead strings | Remove in a later l10n cleanup (P2-05 may reuse them) |
| 7 | Live behaviour (MapLibre camera idle, real SMS code, Nominatim) is not checked on this laptop | AC4–AC6 open | Shahd's live run (§4b): done 2026-12-06, see #8–#12 |
| 8 | **Live check failure (§4b row 8, AC5).** `AddressScreen._onPin()` (`address_screen.dart:69-77`) writes Governorate / District / Street only when a lookup is `found`, and never clears them on a failed lookup. Live: the first lookup at the start position returned 200 (most likely Cairo centre/Tahrir from the Redis cache), and after the pin moved to Maadi the lookup returned 503. The chip said "Couldn't find the address — type it in", but the fields still showed القاهرة / باب اللوق / ميدان التحرير. The class comment says "after a geocoder failure they must be typed". | The user can save a different place's address text with the new pin's coordinates | Fixed in `8dfc0ce` (§5 #7), waiting for Shahd's rerun of row 8 |
| 9 | Live, §4b row 4: right after the 410, Shahd first read the wrong-code text; the screenshot taken a moment later shows the expired message, boxes cleared and "Resend code" enabled. The earlier `OTP_INVALID` text was on the same OTP screen before | None found; the app mapped 410 → `OTP_EXPIRED` correctly (`HTTP POST /signup → 410` in the app trace) | None |
| 10 | Live, §4b row 9 used the citizen created in row 5, not a seeded citizen (seeded passwords are not known to the tester) | Same code path (`otp/request {RESET}` → `auth/password-reset`) | Optional: repeat on a seeded citizen |
| 11 | Live: no 422 came back from `PUT /me/address` on any save (three saves, all 200), so what the app shows on a save 422 was not seen live | Covered only by widget tests | None |
| 12 | Live, for the architect (identity, P2-01, not this branch): the uvicorn access log writes the full `lat` / `lng` of `/address/lookup` in the query string; only some digit runs are replaced by `[REDACTED]` (apparently the 6-digit filter matching coordinate digits) | Home location ends up in the logs | Drop the query string from access logs, or redact `lat` / `lng` |

## 7. Manual human steps needed
- [x] **Shahd (2026-12-06):** live run done, results in §4b. Row 8 failed (§6 #8): re-run it after David's fix.
- [x] **Shahd, before AC4/AC5:** set the emulator's location to Cairo: Extended controls → Location → 30.0444, 31.2357 → *Set location*. The default emulator location is in California. Once permission is granted, the pin moves there, the lookup answers 422 (outside Egypt) and the save fails with 422.
- [x] **Shahd:** run §5 "Shahd" commands of the task file and fill §4b (screenshots `docs/m3/reports/assets/P2-04-live-*.png`). The console OTP line is `docker compose logs -f worker | grep -i "otp for"`.
- [x] **David:** open the PR (#29, no AI attribution in the title or body) and paste the CI checks into §4.
- [x] **David:** commit Shahd's results as `docs(mobile): add P2-04 live check [P2-04]` (`b697072`).
- [ ] **Shahd:** rerun §4b row 8 at `8dfc0ce` or later (Tahrir → lookup 200 → remove the contact email → move the pin to Maadi → lookup 503): Governorate / District / Street must be empty, then fill §4b row 8 and AC5.
- [ ] **Optional, David:** `flutter clean` in `frontend/mobile` so `dart format --set-exit-if-changed .` works locally again.

## 8. Contract & architecture checks
- [x] Endpoints, fields and error codes match SAD Table 4.3 and the P2-01 report §10:
  - `otp/request {phone_number, purpose}` → `{otp_id, expires_in, resend_after}`
  - `signup {otp_id, code, full_name, phone_number, password}` → `{user, access_token, refresh_token}`
  - `auth/password-reset {otp_id, code, new_password}` → 204
  - `address/lookup?lat&lng`
  - `PUT me/address {home:{lat,lng}, governorate, district, street, building, floor?, apartment?}`
  - `GET me .address`
  - Codes: `PHONE_ALREADY_REGISTERED`, `OTP_INVALID`, `OTP_EXPIRED`, `OTP_ATTEMPTS_EXCEEDED`, `OTP_LIMIT`, `VALIDATION_FAILED` (bare `errors[].field`), `GEOCODING_UNAVAILABLE`.

  No verify endpoint was invented.
- [x] Layer check passes, and now covers nested `domain/` folders (8 files). Domain files import only `meta` and pure app files.
- [x] No secrets or PII in code, logs or fixtures. Test phones and passwords are fake values. No PII in commit messages.
- [x] OpenAPI export: not applicable (no backend change).
- [x] Design System tokens only. Icons are Phosphor. Strings go through l10n in English and Arabic. The map attribution is visible.
- [x] No AI attribution in the commit. Checked: `git log -1 --format=%B` has no trailer.
- [x] The commit is authored by `david-atef26`.

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| Mention `Problem.retryAfter` (client) in CLAUDE.md §7.1 next to "offer retry only if `retryable: true`" | Other screens (civic 429, SOS 503) can show "wait N s" the same way | CLAUDE.md §7.1 |
| Document that mobile phone and OTP inputs convert Arabic-Indic / Persian digits to ASCII before sending | The server accepts ASCII only (P1-06), and Arabic keyboards type Eastern digits | CLAUDE.md §7.2, DESIGN_SYSTEM §8 |
| CLAUDE.md §7.2: `check_layers.sh` checks `domain/` folders at any depth | The sub-feature folders (`onboarding/account/domain`) were not checked before | CLAUDE.md §7.2 |

## 10. Notes for the next task / reviewer (P2-05)

**`SessionController.adoptSession`** (`lib/core/auth/session_controller.dart`)
```dart
Future<void> adoptSession({required String accessToken, required String refreshToken, required UserSummary user});
```
- Does exactly what a successful `login` does, and `login(phone, password)` now calls it:
  - refresh token and `user` JSON go to `SessionStore`;
  - the access token stays in memory only;
  - the state becomes `SessionState.fromUser`, so the router redirects by role and KYC status.
- An unknown role → throws `Problem(HTTP_ERROR)`, clears the store and stays signed out.

**OTP widget** (`lib/features/auth/presentation/widgets/otp_code_field.dart`)
```dart
OtpCodeField({required ValueChanged<String> onCompleted, OtpCodeController? controller,
              bool enabled = true, bool hasError = false, bool autofocus = true});
class OtpCodeController extends ChangeNotifier { String get value; void clear(); }
```
- Six boxes driven by one hidden input, so a paste or the SMS autofill fills all six.
- Numeric keyboard, `AutofillHints.oneTimeCode`.
- Eastern digits become ASCII.
- `onCompleted` fires once per complete code.
- Laid out left-to-right in Arabic too.
- Test keys: `otp.input`, `otp.box.0`–`otp.box.5`.
- `OtpStepView(state:, onCompleted:, onResend:)` wraps it with the countdown, "Code valid for N minutes" and the error line. It restarts the countdown when `state.cooldownEpoch` changes and clears the boxes when `state.clearEpoch` changes.

**`CpAddressPinPicker`** (`lib/core/design_system/components/cp_address_pin_picker.dart`)
```dart
AddressPinLogic({required PinAddressLookup lookup, PinLatLng initial = cpPinCairo,
                 Duration debounce = const Duration(milliseconds: 600), Duration timeout = const Duration(seconds: 6)});
CpAddressPinPicker({required AddressPinLogic logic, VoidCallback? onUseMyLocation,
                    PinMapBuilder? mapBuilder, String styleUrl = Env.mapStyleUrl});
// PinAddressLookup = Future<PinAddress> Function(PinLatLng); throw on any failure → manual mode.
```
Example (the civic report location picker could reuse it):
```dart
final logic = AddressPinLogic(lookup: (p) async {
  final s = await repository.lookup(p.lat, p.lng);
  return PinAddress(governorate: s.governorate, district: s.district, street: s.street);
});
CpAddressPinPicker(logic: logic, onUseMyLocation: locationMissing ? locate : null);
// Read logic.center (the pin), logic.address, logic.manual; call logic.recenter(point).
```
- Tests pass a `mapBuilder` that returns a plain box and a fake `PinMapController`; no platform view.

**Placeholder P2-05 must replace:** in `lib/app/router/app_router.dart`, under `Routes.onboarding`:
```dart
// P2-05 replaces this builder with the e-KYC flow.
GoRoute(path: _child(Routes.onboardingKyc), builder: (context, state) => const KycPlaceholderScreen()),
```
- Swap the builder for the KYC entry screen and delete `lib/features/onboarding/hub/presentation/kyc_placeholder_screen.dart`, plus its use in `test/features/onboarding/hub/onboarding_hub_test.dart`.
- The hub opens it with `context.go(Routes.onboardingKyc)`.
- The `onboardingKycPlaceholder*` and `onboardingBackToSteps` ARB keys can go with it.

**Other notes**
- `onboardingHasAddressProvider` (`features/onboarding/hub/data/`) is `GET /me` → has an address. Invalidate it whenever the hub must refetch.
- `Routes.publicRoots` / `isPublicRoute()` list the routes reachable without a session. Add new public flows there.
- `test/features/onboarding/onboarding_test_app.dart` provides `pumpOnboarding()`: a GoRouter plus a stored session from the fake identity server, with `FakeOnboardingApi` behind `ApiClient`. Use its `settle()` to let fake-adapter requests finish.
