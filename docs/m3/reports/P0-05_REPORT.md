# P0-05 — Completion Report

| Field | Value |
|---|---|
| Task | P0-05 — Flutter app scaffold (one role-based app), Design System widgets, MapLibre, Firebase-optional build and mobile CI |
| Member | David Atif (`david-atef26`) |
| Agent / model | Claude Code — Claude Opus 5.5 (`claude-opus-5-5`) |
| Branch | `feat/P0-05-mobile-scaffold`: code `b4955d9`, report `27aaf71`, SDK-constraint follow-up (latest commit) |
| PR | not opened yet (the member opens it) |
| Rebased on `origin/dev` at | `225c92e` (P0-04 web console, #8) |
| Overall status | ⚠️ Complete with open issues. All ACs are met; the open items are in §6, and two are Design-System doc gaps for the architect |

## 1. Summary
- `frontend/mobile` is now a Flutter 3.50.1 / Dart 3.14.0 app: `citypulse_mobile`, Android `applicationId` and `namespace` = `com.citypulse`, iOS bundle id `com.citypulse`, label "CityPulse", minSdk 24. Material comes from the decoupled **`material_ui`** package.
- The R4 clean-architecture tree is in place. There is a `go_router` role guard over a stub Riverpod `SessionState`, with tests for every rule, including `/sos` for unverified citizens (D6-3). l10n ships English and Arabic with the same keys, and Arabic renders right-to-left.
- `CpTheme` builds light and dark themes **only** from `tokens.g.dart`, via `CpSemanticColors` and `CpStatusColors` theme extensions. Eight `Cp*` widgets plus `CpMap` (MapLibre + OpenFreeMap `liberty`, Cairo, attribution). `/dev/kit` is debug-only. IBM Plex Sans, Sans Arabic and Mono are bundled.
- Firebase is optional at build time. The Gradle plugin is applied only if `google-services.json` exists, and the app logs `push disabled` once when it is missing. Both cases are built **and run** on the emulator.
- `tool/check_layers.sh` checks that `domain/` is pure Dart. `.github/workflows/mobile.yml` has one job, `mobile`, and runs format before codegen.
- **One R2 package does not work on Flutter 3.50:** `phosphor_flutter` 2.1.0 fails to compile. It is replaced by `phosphoricons_flutter` 1.1.1, which uses the same Phosphor fonts and class names (§5 #1).

## 2. Files created / edited
| Path | Action | What changed |
|---|---|---|
| `frontend/mobile/**` (`flutter create` output) | created | Android and iOS runners, `.metadata`, launcher icons |
| `frontend/mobile/pubspec.yaml`, `pubspec.lock` | created | Exact pins (§10), fonts, `generate: true` |
| `frontend/mobile/analysis_options.yaml` | created | `very_good_analysis` 11.1.0, strict-casts/inference/raw-types, `formatter: page_width: 140`, generated files excluded |
| `frontend/mobile/l10n.yaml`, `dart_test.yaml`, `.gitignore` | created | gen-l10n into `lib/core/l10n/gen/`; `golden` tag; generated files ignored except `tokens.g.dart`; Firebase files, `/android/.kotlin/`, golden `failures/` ignored |
| `frontend/mobile/env/{local,lan,demo}.json` | created | `APP_FLAVOR`, `API_BASE_URL`, `WS_BASE_URL`, `MAP_STYLE_URL`. No secrets; LAN IP is a placeholder |
| `frontend/mobile/android/settings.gradle.kts` | edited | `com.google.gms.google-services` 4.6.0 declared with `apply false` |
| `frontend/mobile/android/app/build.gradle.kts` | edited | Plugin applied only if `google-services.json` exists; `namespace`/`applicationId` = `com.citypulse`; `minSdk = 24`; `compileSdk = 37` (§5 #3) |
| `frontend/mobile/android/app/src/main/AndroidManifest.xml` | edited | R9 permissions, label "CityPulse", `usesCleartextTraffic="false"`, `tel:` DIAL query; no `CALL_PHONE` |
| `frontend/mobile/android/app/src/debug/AndroidManifest.xml` + `res/xml/network_security_config.xml` | edited / created | Debug-only cleartext (localhost, 127.0.0.1, 10.0.2.2, LAN) |
| `frontend/mobile/android/app/src/main/kotlin/com/citypulse/MainActivity.kt` | moved | Was `com/citypulse_mobile/`; package `com.citypulse` |
| `frontend/mobile/ios/Runner/Info.plist`, `ios/Runner.xcodeproj/project.pbxproj` | edited | Usage strings (location when-in-use and always, camera, microphone), display name, bundle id `com.citypulse` |
| `frontend/mobile/assets/fonts/*` | created | IBM Plex Sans / Sans Arabic / Mono at 400/500/600 (official IBM releases) + `OFL.txt` |
| `frontend/mobile/lib/main.dart`, `lib/app/**` | created | Bootstrap, `app.dart`, `app_settings.dart` (theme mode, locale), `router/{app_router,role_guard,routes}.dart`, `env/env.dart` |
| `frontend/mobile/lib/core/design_system/{cp_theme,cp_status_colors}.dart`, `components/*`, `dev_kit/dev_kit_screen.dart` | created | Theme, status vocabulary, 8 `Cp*` widgets + `CpMap`, `/dev/kit` |
| `frontend/mobile/lib/core/{auth,notifications,utils,l10n}/*` | created | Stub `SessionState`/`SessionController`, `push_bootstrap.dart`, `AppLog`, ARB files |
| `frontend/mobile/lib/features/*/presentation/screens/*` | created | Placeholder screens: login (stub sessions), onboarding, citizen home (with `CpSosBar`), SOS (panic button), crew, staff-use-web |
| `frontend/mobile/lib/**/.gitkeep`, `test/**/.gitkeep`, `integration_test/.gitkeep` | created | R4 folders that have no code yet |
| `frontend/mobile/test/**` | created | 127 tests incl. 4 goldens (`test/core/design_system/components/goldens/*.png`); `flutter_test_config.dart` loads the bundled fonts |
| `frontend/mobile/tool/check_layers.sh` | created | Fails if `lib/features/*/domain/**` imports flutter, material_ui, dio, riverpod, flutter_webrtc or maplibre |
| `frontend/mobile/README.md` | created | Run commands, flavours, `make android-ports`, Firebase file location, "run build_runner after every pull", goldens |
| `.github/workflows/mobile.yml` | created | Job `mobile` (R10) |
| `frontend/mobile/lib/core/design_system/tokens.g.dart` | **unchanged** | `git check-ignore` prints nothing, so it is still tracked (§4) |
| `docs/m3/reports/P0-05_REPORT.md`, `docs/m3/reports/assets/P0-05-*.png` | created | This report and the screenshots |

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| none in the repo | `git diff --name-only origin/dev...HEAD` lists only `frontend/mobile/**` and `.github/workflows/mobile.yml` (plus this report and its assets) |
| Local toolchain (not in the repo) | Installed Android **NDK 28.2.13676358** into `C:\Android\Sdk`, because no NDK was installed and the build needs it. The `android-37.0` platform was already present (Gradle fetched it). See §5 #4 and §7 |

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ | `flutter analyze`: **No issues found**. Format on all tracked Dart files: **0 changed**; in a clean checkout (CI order, before codegen) `dart format --set-exit-if-changed .` exits **0**. `flutter test`: **+127, all passed**. `check_layers.sh`: `LAYERS_OK`; with `import 'package:dio/dio.dart';` in `lib/features/civic_report/domain/_violation_probe.dart` it prints `Layer violation …` and exits 1; after the probe was deleted, `LAYERS_OK` again (§4). Generated `*.g.dart` files are not 140-formatted; see §6 #1 |
| AC2 | ✅ | **Without** `google-services.json` (clean `git worktree` of the commit, file `ABSENT`): `✓ Built build\app\outputs\flutter-apk\app-debug.apk`. Installed and launched; logcat: `[CityPulse] push disabled (google-services.json not configured)`, no crash. **With** the member's file (main tree, Gradle task graph contains `processDebugGoogleServices`): `✓ Built …app-debug.apk`; `flutter run` logcat: `[CityPulse] push enabled` |
| AC3 | ✅ | `grep` shows `namespace = "com.citypulse"` and `applicationId = "com.citypulse"`. The with-file build succeeds with the Google Services plugin applied, so the `package_name` matches |
| AC4 | ✅ | Run on emulator `Medium_Phone` (API 36.1, Google Play image). `assets/P0-05-kit-light.png` + `P0-05-kit-light-2.png`, `P0-05-kit-dark.png` + `P0-05-kit-dark-2.png` (all widgets, two scroll positions per mode), `P0-05-map.png` (OpenFreeMap `liberty`, Cairo at zoom 12, visible "© OpenFreeMap © OpenStreetMap contributors" + MapLibre ⓘ button) |
| AC5 | ✅ | `test/app/router/role_guard_test.dart`: no session → `/login` (all routes); `WORKER` → `/crew`; `DISPATCHER`/`MANAGER` → `/staff-use-web`; `CITIZEN` with KYC UNVERIFIED/PENDING/REJECTED/null → `/onboarding` **but `/sos` allowed** (incl. sub-routes); `VERIFIED` → `/home` and `/sos`; `/dev/kit` only when `devKitEnabled`; segment-aware prefix. `test/app/router/app_router_test.dart` runs the real `GoRouter` end to end, incl. a deep link to `/sos` for an unverified citizen |
| AC6 | ✅ | `assets/P0-05-rtl.png` (Arabic, mirrored layout, Plex Sans Arabic). Test `l10n_test.dart › Arabic locale renders right-to-left` |
| AC7 | ✅ | `no_raw_colors_test.dart` scans `lib/` for `Color(0x`, `Color.fromARGB(` and `Color.fromRGBO(` outside `*.g.dart`: passes. The same file checks that 9 font files are registered in `pubspec.yaml`, exist on disk, and that `OFL.txt` ships with them |
| AC8 | ➖ n/a | Not required on Windows. **Note for P7-06:** run `flutter build ios --simulator --no-codesign` on a Mac. The bundle id is set and the `Info.plist` usage strings are in place, but no iOS build has been attempted |
| AC9 | ✅ | §4. Every command was run; deviations are explained there |

## 4. Verification commands — real results
After the rebase onto `225c92e`, in `frontend/mobile` (main tree; the member's `google-services.json` is present locally):
```text
$ flutter --version
Flutter 3.50.1 • channel stable • Framework revision ae9b586f34 (2026-11-18) • Dart 3.14.0 • DevTools 2.61.0

$ flutter pub get
Got dependencies (6 transitive packages have newer, incompatible versions; all direct deps are latest)

$ dart run build_runner build --delete-conflicting-outputs
Built with build_runner/aot; wrote 6 outputs (riverpod_generator)

$ flutter analyze
No issues found!

$ dart format --set-exit-if-changed .
Local Windows tree: run with --output=none (per instructions, generated files must not be rewritten).
  - `dart format .` crashes walking build/ (Gradle transform paths exceed the Windows path limit):
    PathNotFoundException: Directory listing failed, path = '.\build\flutter_image_compress_common\.transforms\…'
  - tracked Dart files:              Formatted 44 files (0 changed)   exit=0
  - lib test integration_test tool:  Changed lib\app\app_settings.g.dart, lib\app\router\app_router.g.dart,
                                     lib\core\auth\session_controller.g.dart  → exit=1   (gitignored build_runner output, §6 #1)
Clean checkout in CI order (format BEFORE build_runner, no build/ folder):
  Formatted 47 files (0 changed)   fmt_exit=0

$ flutter test
00:23 +127: All tests passed!
$ flutter test --exclude-tags golden          # what CI runs
00:23 +123: All tests passed!

$ bash tool/check_layers.sh && echo LAYERS_OK
check_layers: OK (0 domain files checked)
LAYERS_OK
# deliberate violation (lib/features/civic_report/domain/_violation_probe.dart: import 'package:dio/dio.dart';)
Layer violation: domain/ must be pure Dart (no flutter, dio, riverpod, flutter_webrtc, maplibre):
lib/features/civic_report/domain/_violation_probe.dart:1:import 'package:dio/dio.dart';
exit=1
# probe removed
check_layers: OK (0 domain files checked)
LAYERS_OK_AFTER_REVERT

$ grep -rn "applicationId\|namespace" android/app/build.gradle*
18:    namespace = "com.citypulse"
29:        applicationId = "com.citypulse"

$ flutter build apk --debug --dart-define-from-file=env/local.json      # WITHOUT google-services.json
Clean `git worktree` of the P0-05 commit (the gitignored file cannot exist there; check printed ABSENT),
full CI sequence: pub get → format (exit 0) → build_runner → analyze (No issues) → LAYERS_OK → test +123 → 
✓ Built build\app\outputs\flutter-apk\app-debug.apk        build_exit=0
installed on emulator → logcat: I flutter : [CityPulse] push disabled (google-services.json not configured)

$ flutter build apk --debug --dart-define-from-file=env/local.json      # WITH google-services.json (placed by the member, never read)
✓ Built build\app\outputs\flutter-apk\app-debug.apk
./gradlew :app:tasks --all | grep -c processDebugGoogleServices  → 1   (plugin applied)
flutter run → logcat: I/flutter: [CityPulse] push enabled

$ git status --short | grep google-services || echo "NOT_TRACKED_OK"
NOT_TRACKED_OK

$ git check-ignore lib/core/design_system/tokens.g.dart
(no output, exit 1)  → the token file is still tracked
$ git diff --stat origin/dev -- frontend/mobile/lib/core/design_system/tokens.g.dart
(no output)
$ git log --oneline origin/dev..HEAD -- frontend/mobile/lib/core/design_system/tokens.g.dart
(no output)  → tokens.g.dart is byte-identical to dev

$ flutter emulators --launch Medium_Phone        # citypulse_pixel does not exist on this laptop; Medium_Phone approved
$ flutter run -d emulator-5554 --dart-define-from-file=env/local.json --route /dev/kit
Screenshots via `adb exec-out screencap -p` → docs/m3/reports/assets/P0-05-{kit-light,kit-light-2,kit-dark,kit-dark-2,map,rtl}.png
```
The post-rebase reruns are listed at the end of §10.

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | Every test touching icons failed to compile: `The class 'IconData' can't be extended outside of its library because it's a final class` / `marked with '@RecordUse'` | `phosphor_flutter` 2.1.0 (latest, May 2024) subclasses `IconData`, which Flutter 3.50 made `final` + `@RecordUse`. `flutter analyze` does not analyse dependency code, so analyze looked clean | Replaced with **`phosphoricons_flutter` 1.1.1**: verified publisher, MIT, about 35k downloads/30 days, plain `const IconData`, same Phosphor fonts and the same `PhosphorIconsRegular`/`PhosphorIconsFill` class names. Every icon the Design System names was checked to exist. Recorded in `pubspec.yaml` |
| 2 | `ar` locale: "A MaterialLocalizations delegate that supports the ar locale was not found" | gen-l10n's `localizationsDelegates` use `flutter_localizations`' Material delegates; `material_ui` widgets look up **its own** `MaterialLocalizations` | Per the `material_ui` migration guide step 2: `localizationsDelegates: [AppLocalizations.delegate, ...GlobalMaterialLocalizations.delegates]` (from `material_ui`). No dependency imports `flutter/material.dart`, so `MaterialUiCompatibilityBridge` is not needed |
| 3 | APK build: "Dependency ':permission_handler_android' requires … compileSdk of at least 37" | Flutter 3.50's `flutter.compileSdkVersion` is lower | `compileSdk = 37` in `app/build.gradle.kts` (commented). targetSdk stays `flutter.targetSdkVersion` |
| 4 | Gradle: "Android sdkmanager did not install NDK 28.2.13676358" | No NDK on the laptop. `sdkmanager` (cmdline-tools 23) now forwards to the new `android` CLI, which rejects `ndk;<ver>` | Installed with `android --sdk=C:\Android\Sdk sdk install ndk/28.2.13676358`. A first attempt without `--sdk` installed into `%LOCALAPPDATA%\Android\Sdk`; deleting that stray copy was blocked by the session's permission guard (§7) |
| 5 | Many `unnecessary_type_name_in_constructor` / `unnecessary_const_in_enum_constructor` infos | Dart 3.14 constructor syntax (`const new(...)`) + `very_good_analysis` 11 | `dart fix --apply`: the code uses `const new(...)` constructors |
| 6 | Panic-button test saw progress 0.0 after 500 ms | The first frame after `forward()` only starts the ticker | Test pumps one frame before advancing time. The widget behaviour itself is correct |
| 7 | `flutter run --route /dev/kit` from Git Bash opened `C:/Program Files/Git/dev/kit` | MSYS path conversion | `MSYS_NO_PATHCONV=1` |
| 8 | `AppLog` lines were invisible in `flutter run` / logcat | `dart:developer` `log()` only reaches DevTools | `AppLog` also calls `debugPrint('[CityPulse] …')`. No PII is ever logged |
| 9 | Git wanted to add `android/.kotlin/sessions/*.salive` | Kotlin daemon session files | `/android/.kotlin/` added to `frontend/mobile/.gitignore` |
| 10 | `environment: flutter: 3.50.1` is enforced as an **exact** version: a test with `3.49.0` failed with "requires Flutter SDK version 3.49.0, version solving failed" | CI installs `3.50.x`; a 3.50.2+ runner would have failed `pub get` | Changed to `flutter: ">=3.50.1"` (follow-up commit) |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | `build_runner` output (`*.g.dart` from riverpod_generator) is formatted at the default width, not the project's 140, so `dart format --set-exit-if-changed .` **after** codegen reports 3 changed files | None in CI: format runs before codegen (as instructed). Locally the command must run before `build_runner` or only on tracked files. Generated files were **not** reformatted | Accept, or add a `build.yaml` formatter option if riverpod_generator/source_gen gains page-width support |
| 2 | **Doc conflict:** `DESIGN_SYSTEM.md` §7 says basemaps are "Mapbox `light-v11` / `dark-v11`"; ADR-012 says OpenFreeMap | Followed **ADR-012** (higher in the source-of-truth order). DESIGN_SYSTEM.md not edited | Architect updates DESIGN_SYSTEM §7 (§9 below) |
| 3 | **Doc conflict:** Kickoff Plan §2.2 tree is garbled around `featcall/ webrtc_call.dart · incoming_call_sheet` and repeats `utils/` | Followed **CLAUDE.md §7.2**: `lib/core/call/` (placeholder only) | Architect fixes the Kickoff tree |
| 4 | **Token gap:** `CpStatusReceipt` has only light pairs | Dark mode **reuses the light receipt colours** (as instructed). They are readable but visually loud on the dark background (see `P0-05-kit-dark.png`). Covered by a test. Tokens not edited | Add `queuedDark/acceptedDark/mergedDark/failedDark` to `design-tokens.json` (tokens owner) |
| 5 | DESIGN_SYSTEM §3 gives no icons for the 4 receipt states | Chosen: QUEUED `hourglass-medium`, ACCEPTED `check-circle`, MERGED `arrow-fat-up`, FAILED `warning-circle` | Confirm or replace in DESIGN_SYSTEM §3 |
| 6 | Guard interpretation: "`/sos` always allowed" is applied to **signed-in citizens** of any KYC status (SAD "KYC gate" row: "SOS works for any signed-in citizen"; also the `emergencies` data-view row). Signed-out → `/login`; `WORKER`/staff hitting `/sos` → their home | Matches the SAD; a signed-out user cannot SOS (the API needs a JWT anyway). The direct-dial fallback is a later SOS task | Confirm in the review |
| 7 | Plugins still apply the Kotlin Gradle Plugin: `flutter_image_compress_common`, `flutter_webrtc` (Flutter warns future versions will fail). Gradle also warns that the `android {}` DSL is deprecated (template has `android.newDsl=false`) | Builds fine today | Re-check when those plugins release Built-in Kotlin versions; revisit `newDsl` with the next Flutter template |
| 8 | `compileSdk = 37` is hard-coded (permission_handler requirement) | Must be bumped by hand later | Revert to `flutter.compileSdkVersion` once Flutter's default ≥ 37 |
| 9 | Debug network-security config uses `base-config cleartextTrafficPermitted="true"`, because Android cannot match LAN IP ranges | Debug builds only; release has cleartext off (main manifest) | Fine for M3; HTTPS through the tunnel profile for the demo if needed |
| 10 | MapLibre: first map render in a **debug** build on the emulator takes ~30 s (class verification); log warns "Unexpected platform view context … consider Hybrid Composition". The attribution chip on the full-screen map tab sits under the gesture bar | Map renders correctly (screenshot); cosmetic | Phase 1 map screens: wrap `CpMap` overlays in `SafeArea`; check in a profile/release build before choosing Hybrid Composition |
| 11 | Goldens are platform-specific (Windows-generated) | CI runs `--exclude-tags golden`; goldens are a local check only | Regenerate with `flutter test --update-goldens --tags golden` after intended visual changes |
| 12 | **`mobile.yml` has never run on GitHub.** Every step was run locally on Windows, incl. the full sequence in a clean checkout, but not on `ubuntu-latest` | Possible first-run failures: (a) Gradle must auto-fetch **NDK 28.2.13676358** and the **`android-37`** platform on the runner (the local auto-install failed, but because of the Windows cmdline-tools/`android` CLI wrapper, which may not apply to the runner's SDK); (b) `subosito/flutter-action` `3.50.x` must resolve to ≥ 3.50.1 (fixed by §5 #10) | Watch the first PR run. If (a) fails, add a step `sdkmanager "ndk;28.2.13676358" "platforms;android-37"` before the build |
| 13 | Crew "light by default" (DESIGN_SYSTEM §2.3) is not applied yet; theme mode defaults to `system` | Crew shell is a placeholder | Apply when the crew shell is built |

## 7. Manual human steps needed
- [ ] **Delete the stray NDK copy** this run created by mistake (2.2 GB, only `.sdk/`, `licenses/`, `ndk/`): `C:\Users\<you>\AppData\Local\Android\Sdk`. The real SDK is `C:\Android\Sdk` and is untouched apart from the new NDK. In PowerShell, use the long-path prefix because Explorer may fail: `Remove-Item -LiteralPath "\\?\$env:LOCALAPPDATA\Android" -Recurse -Force`.
- [ ] Every member: install NDK 28.2.13676358 once (`<sdk>\cmdline-tools\latest\bin\android --sdk=<sdk> sdk install ndk/28.2.13676358`) and the `android-37` platform if Gradle doesn't fetch it.
- [ ] Every member: after each `git pull`, run `dart run build_runner build --delete-conflicting-outputs` in `frontend/mobile` (README).
- [ ] Keep `google-services.json` at `frontend/mobile/android/app/` locally (never commit it; verified `NOT_TRACKED_OK`).
- [ ] For `env/lan.json` / `demo.json`, put the laptop's LAN IP in locally (placeholder `192.168.x.x` is committed).
- [ ] `make android-ports` before testing against the local stack (not needed for `/dev/kit`).
- [ ] P7-06 (Mac): `flutter build ios --simulator --no-codesign`.

## 8. Contract & architecture checks
- [x] Endpoints / fields / error codes: none added. Role and KYC values are exactly SAD's (`CITIZEN|DISPATCHER|WORKER|MANAGER`, `UNVERIFIED|PENDING|VERIFIED|REJECTED`)
- [x] Mobile layer check passes and is proven to fail on a violation. `domain/` folders contain only placeholders
- [x] No secrets or PII in code, logs, fixtures or commits. `google-services.json` was never read, printed, copied or committed. The env files hold only public URLs. `AppLog` documents the no-PII rule
- [x] OpenAPI: n/a (no routes)
- [x] Design System tokens only: no `Color(0x…)` outside `tokens.g.dart` (scan test); spacing, radius, type and sizes from `CpSpace`/`CpRadius`/`CpType`/`CpSize`. One literal: badge icon 14 px, quoted from DESIGN_SYSTEM §3 (no token exists). `EdgeInsetsDirectional` throughout; touch targets ≥ 48 dp (tested)

## 9. Proposed design changes (for the architect → ADR / doc updates)
| Proposal | Reason | Affected docs |
|---|---|---|
| Icons package: `phosphoricons_flutter` instead of `phosphor_flutter` | `phosphor_flutter` 2.1.0 does not compile on Flutter 3.50 (§5 #1); same icon set and weights | CLAUDE.md §7.1 / DESIGN_SYSTEM §1, §9 ("`phosphor_flutter`") |
| Basemap row → OpenFreeMap `liberty` via MapLibre (light; dark style TBD) | ADR-012 superseded Mapbox | DESIGN_SYSTEM §7 |
| Add dark receipt pairs + receipt icons | Token gap (§6 #4, #5) | `design-tokens.json`, DESIGN_SYSTEM §3.1 |
| Flutter check order: `dart format` **before** `build_runner`; CI uses `flutter test --exclude-tags golden` | Generated files aren't formatted at width 140; goldens are platform-specific | CLAUDE.md §8 Flutter row |
| Note the `material_ui` localization delegates (`...GlobalMaterialLocalizations.delegates` from `material_ui`) | Needed for Arabic with the decoupled Material package | CLAUDE.md §7.2 |
| Fix the Kickoff §2.2 mobile tree (`featcall/` line, duplicate `utils/`) | Garbled text | `docs/m3/M3_Kickoff_Plan.md` |

## 10. Notes for the next task / reviewer
**R3, Material in 3.50:** every file uses `import 'package:material_ui/material_ui.dart';` (the decoupled Material package that `flutter create` itself emits in 3.50). Localizations: `GlobalMaterialLocalizations.delegates` from `material_ui`.

**R6, MapLibre package chosen: `maplibre_gl` 0.28.1.** The alternative, `maplibre` 0.4.1, is pre-1.0, FFI-based (`maplibre_native_ffi`), and adding it would hold back 10 packages. `maplibre_gl` is the mature MapLibre Flutter plugin (minSdk 24) and is proven here to build and render the OpenFreeMap `liberty` style on an **API 36.1 Google Play emulator** with Flutter 3.50.1 (`P0-05-map.png`).

**Final pinned versions (R2), all exact, all latest compatible at time of writing:**

| Package | Version | | Package | Version |
|---|---|---|---|---|
| flutter_riverpod | 3.5.0 | | flutter_foreground_task | 11.0.3 |
| riverpod_annotation | 4.0.8 | | record | 7.2.0 |
| riverpod_generator (dev) | 4.0.10 | | permission_handler | 13.0.2 |
| build_runner (dev) | 2.17.1 | | url_launcher | 6.3.3 |
| go_router | 18.1.5 | | flutter_webrtc | 1.7.0 |
| dio | 5.11.1 | | **phosphoricons_flutter** (replaces phosphor_flutter 2.1.0, §5 #1) | 1.1.1 |
| freezed_annotation | 3.1.0 | | intl | 0.20.3 |
| json_annotation | 4.12.0 | | flutter_localizations | sdk |
| freezed (dev) | 4.0.3 | | **maplibre_gl** (R6) | 0.28.1 |
| json_serializable (dev) | 6.15.2 | | material_ui (R3) | 1.12.0 |
| flutter_secure_storage | 11.2.0 | | meta (for `@immutable` in pure-Dart `SessionState`) | 1.19.0 |
| geolocator | 14.1.2 | | flutter_test (dev) | sdk |
| camera | 0.12.2 | | mocktail (dev) | 1.0.5 |
| flutter_image_compress | 2.5.1 | | very_good_analysis (dev) | 11.1.0 |
| web_socket_channel | 3.0.3 | | Gradle plugin com.google.gms.google-services | 4.6.0 |
| firebase_core | 5.2.0 | | Android minSdk / compileSdk / NDK | 24 / 37 / 28.2.13676358 |
| firebase_messaging | 17.1.0 | | | |
| google_mlkit_face_detection | 1.0.3 | | | |

**For Phase 1 tasks:**
- Real sign-in (P1-05) replaces only the body of `SessionController`. `SessionState` and `roleRedirect` stay as they are; keep `role_guard_test.dart` green.
- Status labels and branch names go through l10n (English text = token labels, asserted by a test). Use `CpStatus.label(l10n)`.
- `/dev/kit` is reachable from the stub login screen in debug builds. Add every new `Cp*` widget there.
- `CpPanicButton` hold and haptics are tested; it only calls back and never touches the network.

**Post-rebase rerun (`b4955d9` on `225c92e`):**
```text
flutter pub get                                   ok
dart run build_runner build --delete-conflicting-outputs   wrote 6 outputs
flutter analyze                                   No issues found!
dart format (tracked Dart files)                  Formatted 44 files (0 changed)  exit=0
flutter test                                      +127: All tests passed!
bash tool/check_layers.sh                         LAYERS_OK
flutter build apk --debug --dart-define-from-file=env/local.json   ✓ Built …app-debug.apk   (with google-services.json; processDebugGoogleServices tasks: 1)
git status --short | grep google-services || echo NOT_TRACKED_OK   NOT_TRACKED_OK
git diff --name-only origin/dev...HEAD            only frontend/mobile/** and .github/workflows/mobile.yml
```
The without-file build and the CI sequence were run on the same P0-05 code before the rebase. The rebase only brought in `frontend/web/**`, `web.yml` and `tokens.yml` from P0-04, which `frontend/mobile` does not read.
