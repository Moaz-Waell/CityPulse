# CityPulse mobile (`citypulse_mobile`)

One Flutter app for **Citizens** and **Field Crew**. The UI switches on the JWT `role`. SOS works for every signed-in citizen, even before KYC is verified (D6-3).

- Flutter **3.50.x** stable, Dart **3.14**. Material comes from the decoupled `material_ui` package: `import 'package:material_ui/material_ui.dart';`. Do not use `package:flutter/material.dart`.
- Android is the main target: `applicationId` / `namespace` = `com.citypulse`, minSdk 24. iOS bundle id is `com.citypulse`.
- Architecture rules: `CLAUDE.md` §7.2. Design System: `docs/design/DESIGN_SYSTEM.md`.

## First run

```bash
cd frontend/mobile
flutter pub get
dart run build_runner build --delete-conflicting-outputs   # run this after EVERY pull
flutter run --dart-define-from-file=env/local.json
```

Generated files (`*.g.dart`, `*.freezed.dart`, `lib/core/l10n/gen/`) are **gitignored**. After every `git pull`, and after changing a Riverpod or freezed class, run:

```bash
dart run build_runner build --delete-conflicting-outputs
```

The only generated file that is committed is `lib/core/design_system/tokens.g.dart`. It comes from `frontend/design-tokens/build_tokens.py`, so never edit it by hand.

## Flavours (`env/*.json`, passed with `--dart-define-from-file`)

| File | `API_BASE_URL` / `WS_BASE_URL` | Use |
|---|---|---|
| `env/local.json` | `http://localhost:8080` / `ws://localhost:8080` | Emulator or USB phone, after `make android-ports` |
| `env/lan.json` | `http://192.168.x.x:8080` (placeholder) | A phone on the same Wi-Fi. Put in your laptop's LAN IP **locally** and don't commit it |
| `env/demo.json` | same as lan | Demo laptop (`compose.demo.yaml`) |

`MAP_STYLE_URL` = OpenFreeMap `liberty` (ADR-012). It is public, there are no map tokens and no secrets.

### Reaching the laptop stack from the emulator or a USB phone

```bash
docker compose up -d          # repo root
make android-ports            # adb reverse tcp:8080 + tcp:9000; re-run after every emulator restart
flutter run --dart-define-from-file=env/local.json
```

Debug builds allow plain HTTP (via a debug-only network-security config). Release builds do not.

## Firebase / push (optional)

`google-services.json` is **never committed** (it's gitignored). Each member copies the team file (Firebase project `citypulse-18e16`, Android app `com.citypulse`) to:

```
frontend/mobile/android/app/google-services.json
```

- **With the file:** Gradle applies `com.google.gms.google-services`, and `Firebase.initializeApp()` succeeds, so push is on.
- **Without it:** Gradle prints `google-services.json not found: building without Firebase`. The app starts normally and logs `push disabled` once. CI builds this way.

Check it is not tracked: `git status --short | grep google-services || echo NOT_TRACKED_OK`.

## Checks (same as CI, `.github/workflows/mobile.yml`)

```bash
flutter pub get
dart format --set-exit-if-changed .        # before build_runner: generated files are not format-checked
dart run build_runner build --delete-conflicting-outputs
flutter analyze
flutter test --exclude-tags golden
bash tool/check_layers.sh                  # lib/features/*/domain/** must be pure Dart
flutter build apk --debug --dart-define-from-file=env/local.json
```

### Golden tests

Goldens (`test/**/goldens/*.png`, tag `golden`) depend on font rasterisation, so they are skipped in CI. Run or regenerate them locally:

```bash
flutter test --tags golden                     # compare
flutter test --update-goldens --tags golden    # regenerate after an intended visual change
```

## Dev kit

In debug builds, open **Sign in → Design kit** (route `/dev/kit`). It shows every `Cp*` widget with light/dark and Arabic (RTL) toggles. The **Map** tab shows the OpenFreeMap map of Cairo.

## Structure

```
lib/
  main.dart                  bootstrap: optional Firebase, ProviderScope
  app/                       app.dart · app_settings.dart · router/{app_router,role_guard,routes}.dart · env/env.dart
  core/                      design_system · network · auth · realtime · location · media · notifications · call · l10n · utils
  features/<feature>/        data · domain (pure Dart) · presentation
test/                        mirrors lib/ (+ helpers/, flutter_test_config.dart loads the bundled fonts)
integration_test/
```

Fonts: IBM Plex Sans / Sans Arabic / Mono, bundled in `assets/fonts/` (SIL OFL 1.1, see `assets/fonts/OFL.txt`).
