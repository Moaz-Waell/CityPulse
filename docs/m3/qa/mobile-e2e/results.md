# Mobile end-to-end results: the Flutter app on the emulator (P7-05)

**Result: PASS.** Three Flutter `integration_test` flows drive the real app on the Android emulator. **Civic report** and **SOS** run against the live local stack and passed **3 of 3** at commit `6e47466`. **Onboarding** runs on in-process fakes. It passed **3 of 3 in a row** at commit `d6ebcc7`, after a fix to the test's timing. Before that fix, at `6e47466`, it was 2 of 3: one run failed (section 4).

- **Civic report:** submit → `ACCEPTED` on the receipt took median **1.30 s**, max 1.46 s (limit 30 s).
- **SOS:** the app's own `POST /sos` → `201` took median **311 ms**, max 319 ms (QA 5.1: < 500 ms).
- **SOS on screen:** hold complete → `RECEIVED` on the screen took median **895 ms**, max 990 ms.

## 1. Run header

| | |
|---|---|
| Date and time (UTC) | 2026-12-15, 12:39 to 13:15 |
| Commits | `6e47466`: civic report × 3, SOS × 3, onboarding × 3 (1 failed). `d6ebcc7` (the onboarding test waits for the enabled hub button): onboarding × 3. Each JSON records its own commit |
| Laptop | Backup demo laptop (Shahd): 12th Gen Intel Core i7-1265U, 32 GB RAM, Windows 11 Pro |
| Docker | Engine 29.10.1, Compose 5.8.1, limits 4 CPU / 7.8 GiB |
| Stack | `docker compose up -d --build` defaults (`APP_ENV=local`, console SMS, fake voice, log push), reached from the emulator through `make android-ports` (adb reverse 8080 + 9000). The onboarding flow does not use the stack |
| Emulator | AVD `citypulse_pixel`: `sdk_gphone64_x86_64`, Android 17 (API 37), Google image `CE2A.260420.051.A2` |
| Tools | Flutter 3.50.1 (stable), Dart 3.14, `integration_test` from the Flutter SDK; graph: `uv run --with matplotlib python docs/m3/qa/mobile-e2e/plot_mobile_e2e.py` |
| Command | `bash integration_test/support/run_flows.sh <flow> 3` in `frontend/mobile` (section 7). It runs `flutter test integration_test/<flow>_test.dart -d emulator-5554 --dart-define-from-file=env/local.json` once per run |
| Quiet laptop | No load test, e2e suite or other emulator session ran during the runs |

## 2. The scenarios

| Part | Civic report (FR-03, FR-04, FR-05; QA 5.2 seen from the phone) | SOS (FR-06, FR-07; QA 5.1 seen from the phone) |
|---|---|---|
| Source | Sara, a citizen with a verified ID | Ali, a citizen **without** a verified ID (SOS is allowed before KYC, D6-3) |
| Stimulus | A new report: category, one photo, a pin, submit | A panic hold (1 s) on the SOS screen |
| Artifact | App, gateway, civic service, `civic.intake` stream, worker, PostgreSQL/PostGIS, MinIO | App, gateway, emergency service, Redis, track WebSocket |
| Environment | Normal operation, local stack, emulator on the same laptop | Same |
| Response | The receipt shows `QUEUED`, then `ACCEPTED` as a new ticket; the ticket is in *My reports* | The status screen shows `RECEIVED`; cancel → `CANCELLED` |
| Response measure | `ACCEPTED` within 30 s | `201` < 500 ms (QA 5.1 p95) |

Onboarding (FR-01, FR-02) checks the app side only. Every server answer comes from the fakes, so it measures no time.

## 3. Method

| Flow (file) | What it proves | Backend | FR |
|---|---|---|---|
| `civic_report_flow_test.dart` | Sign in → *Report a problem* → category *Roads & pavement* → one photo → pin → nearby check (no match) → submit → receipt `QUEUED` then `ACCEPTED` as a new ticket (not merged) → the ticket's `CP-` reference is listed in *My reports* | Live stack | FR-03, FR-04, FR-05 |
| `sos_flow_test.dart` | Sign in (UNVERIFIED) → the SOS bar on the onboarding screen → panic hold → status screen `RECEIVED` (no direct-dial fallback) → *Cancel SOS* → confirm → `CANCELLED` | Live stack, real GPS | FR-06, FR-07, D6-3 |
| `onboarding_flow_test.dart` | *Create account* → phone → OTP (the resend time of R5 is shown) → name + password → hub → home address (pin at a fixed fix, fake reverse geocoding) → ID front → ID back → blink selfie → *Upload and submit* → `PENDING` → `VERIFIED` → citizen home | In-process fakes | FR-01, FR-02 |

- **Real app, real screens.** Each test starts `CityPulseApp`, the root widget `main.dart` starts, with Riverpod overrides of **existing providers only**. No production code was added for the tests.
- **Overrides (civic report):** `locationServiceProvider` returns one fixed fix, so the pin starts there. `captureCameraFactoryProvider` returns a camera whose still is a drawn road picture (`integration_test/support/report_photo_fixture.dart`, made by `make_fixture.py`: no person, no ID card, no real place). The real compressor, presigned upload, intake and worker handle it.
- **Overrides (onboarding):** the KYC fakes the widget tests use (`test/features/onboarding/kyc/`: repository, uploader, temp store, face analyzer, still decoder, compressor, camera), `FakeIdentity` behind `authDioProvider` and `FakeOnboardingApi` behind `apiClientProvider`. A small subclass makes `GET /me` return the saved address, as the real server does. The blink is synthetic camera frames with scripted eye values. Only the address map is real (MapLibre + OpenFreeMap tiles).
- **Overrides (all):** the session store is in memory, so every run starts signed out. Push is not started.
- **No override (SOS):** location is the emulator's GPS (`adb emu geo fix 31.2357 30.0444`). Without a fix or the permission, the test fails with a message saying what to run.
- **Data:** the report goes to a random point in the seeded Downtown zone that has no open ticket within 30 m. The test asks `GET /tickets/nearby` before it starts (the method of `backend/tests/e2e`). Before the SOS, a leftover active alert of Ali's is ended through the API (as `clear_active_alert`).
- **Timings:**
  - `submit_to_accepted_s` runs from the tap on *Submit* to the first frame showing `ACCEPTED`. It includes the photo upload.
  - `panic_to_received_ms` runs from the moment the 1 s hold completes to the first frame of the `RECEIVED` badge. It includes the app's fresh GPS fix (up to 2 s by design), the request and the screen change.
  - `app_post_sos_ms` is the app's own log line `sos: RECEIVED answer in N ms`: request → response of `POST /sos`, the QA 5.1 measure.
  - All three are read on the emulator's clock.
- **QUEUED is checked on every frame.** The receipt screen shows `QUEUED` until its first poll answers, and that poll can already say `ACCEPTED`. So `QUEUED` may last a single frame, and the test checks the order of the states on every frame.
- **No retries.** A failed run is kept and reported (section 4).

## 4. Results

| Measure | Target | Measured | Pass |
|---|---|---|---|
| Civic report: runs in a row (`6e47466`) | 3 | 3 of 3 | yes |
| SOS: runs in a row (`6e47466`) | 3 | 3 of 3 | yes |
| Onboarding: runs in a row (`d6ebcc7`) | 3 | 3 of 3 | yes |
| Civic report: submit → `ACCEPTED` | ≤ 30 s | median 1.30 s, max 1.46 s | yes |
| Civic report: receipt states in order | `QUEUED` → `ACCEPTED` | `QUEUED` → `ACCEPTED` in 3 of 3, never `MERGED` or `FAILED` | yes |
| SOS: app `POST /sos` → `201` | < 500 ms (QA 5.1 p95) | median 311 ms, max 319 ms | yes (n = 3, not a p95) |
| SOS: hold complete → `RECEIVED` on screen | (no target) | median 895 ms, max 990 ms | — |

**Every run** (`runs.csv`):

| Flow | Run (UTC stamp) | Commit | Result | Run time | Timing |
|---|---|---|---|---|---|
| Civic report | 20261215T123902Z | `6e47466` | passed | 16 s | 1.30 s |
| Civic report | 20261215T124013Z | `6e47466` | passed | 15 s | 1.46 s |
| Civic report | 20261215T124119Z | `6e47466` | passed | 14 s | 1.15 s |
| SOS | 20261215T124207Z | `6e47466` | passed | 21 s | screen 895 ms, `201` 308 ms |
| SOS | 20261215T124340Z | `6e47466` | passed | 18 s | screen 990 ms, `201` 319 ms |
| SOS | 20261215T124501Z | `6e47466` | passed | 18 s | screen 852 ms, `201` 311 ms |
| Onboarding | 20261215T124558Z | `6e47466` | **failed** | 30 s | — |
| Onboarding | 20261215T124734Z | `6e47466` | passed | 20 s | — |
| Onboarding | 20261215T124851Z | `6e47466` | passed | 19 s | — |
| Onboarding | 20261215T131023Z | `d6ebcc7` | passed | 27 s | — |
| Onboarding | 20261215T131206Z | `d6ebcc7` | passed | 39 s | — |
| Onboarding | 20261215T131328Z | `d6ebcc7` | passed | 32 s | — |

Run time is the `flutter test` clock for the test itself; building and installing the APK (about 1 min) is not counted.

**The failed onboarding run (20261215T124558Z): a timing bug in the test, not in the app.**
- **What happened:** the test tapped *Next* on the onboarding hub, the app stayed on the hub, and after 20 s the test failed waiting for the address screen.
- **Cause:** while the hub loads the profile (`GET /me`), it shows a progress bar and keeps `hub.next` disabled (`onboarding_hub_screen.dart`: `onPressed: hasAddress.isLoading ? null : …`). The test tapped as soon as the button appeared. When the fake `/me` had not answered yet, the tap landed on a disabled button. Runs 2 and 3 were just faster.
- **Fix (`d6ebcc7`, test only):** before each of its two taps on `hub.next`, the test waits until the button is enabled and the progress bar is gone. Then three new runs were made in a row, and all passed.
- **Correction:** an earlier development run (not counted) failed with the same message. At the time I put it down to the lazy address form, which builds fields below the map only when scrolled to. That was wrong: it was this race. The test does scroll the form, because the *Save* button is below the fold, but that was not the cause of either failure.

## 5. Graphs and screenshots

| File | Caption |
|---|---|
| [`graphs/mobile-e2e-timings.png`](graphs/mobile-e2e-timings.png) | Left: civic report, submit → `ACCEPTED` per counted run, with the 30 s limit. Right: SOS, hold complete → `RECEIVED` on screen and the app's `POST /sos` → `201`, per run, with the QA 5.1 500 ms line |
| [`screenshots/r1-receipt-accepted.png`](screenshots/r1-receipt-accepted.png) | The receipt after `ACCEPTED`: the report's `CP-` reference and the receipt id (last counted run) |
| [`screenshots/r2-sos-cancelled.png`](screenshots/r2-sos-cancelled.png) | Ali's SOS status screen after the cancel: `Received` and `Cancelled` with their times, location sharing stopped |
| [`screenshots/r3-verified-home.png`](screenshots/r3-verified-home.png) | The citizen home right after the fake `VERIFIED`, with the "Home address saved." toast still showing |

The screenshots show no phone number, token or face. The names in the flows are seed or fake names.

## 6. Interpretation

- **The app's two main paths work end to end on a device.** The civic report reaches a ticket through the whole two-step intake (ADR-003): `202` + receipt, the stream, the worker's 30 m recheck in PostGIS, and the insert. The photo goes directly to storage with a presigned URL (ADR-005), and the app learns the result by polling the receipt.
- **The SOS answers fast enough from the phone.** The `201` took about 0.3 s over the emulator → adb reverse → gateway path. That is inside the QA 5.1 target. The server itself answers in about 16 ms (p95 in [`../qa51/results.md`](../qa51/results.md): separate process, ADR-001; Redis only, ADR-006). Most of the 0.3 s is therefore the emulator → adb reverse → gateway path and the app's HTTP client, not the server.
- **"On screen" is about 0.9 s and not a QA 5.1 number.** It adds what a citizen waits for: a fresh GPS fix (the send flow waits up to 2 s for one, by design) and the screen change.
- **SOS before KYC works (D6-3).** Ali is UNVERIFIED and reaches SOS from the onboarding screen.
- **Onboarding proves the app's wiring, not the server.** Every screen, route guard and token refresh of FR-01/FR-02 runs in order. The server side is covered by the identity tests and [`../qa54/results.md`](../qa54/results.md) (an automated API walkthrough, not a usability study).

**Limits and threats to validity:**
- Three runs per flow is a small sample. The SOS `201` figure is a median of 3, not a p95.
- The emulator runs on the same laptop as the stack, so the network is a loopback through adb, not Wi-Fi.
- The civic photo is a fixture through a fake camera, so the real camera plug-in is not exercised here.
- The SOS uses a fixed emulator location. Its tracking WebSocket opened, but this test does not judge the tracking (FR-07 tracking is checked in `backend/tests/e2e` E3).
- The onboarding fakes answer at once, so real OTP SMS, OCR and face matching are not part of it.

## 7. How to run

From `frontend/mobile`, with the stack up (`docker compose up -d --build`, `make smoke` green) and the emulator running:

```bash
make -C ../.. android-ports                 # adb reverse 8080 + 9000; again after every emulator restart
adb emu geo fix 31.2357 30.0444             # a GPS fix for the SOS flow (lng lat)

# One run, by hand:
flutter test integration_test/civic_report_flow_test.dart -d emulator-5554 --dart-define-from-file=env/local.json
bash integration_test/support/grant_permissions.sh emulator-5554 &   # SOS only, start just before the test
flutter test integration_test/sos_flow_test.dart -d emulator-5554 --dart-define-from-file=env/local.json
flutter test integration_test/onboarding_flow_test.dart -d emulator-5554 --dart-define-from-file=env/local.json   # no stack needed

# Counted runs with evidence (what this folder holds):
bash integration_test/support/run_flows.sh civic_report_flow 3
bash integration_test/support/run_flows.sh sos_flow 3
bash integration_test/support/run_flows.sh onboarding_flow 3
uv run --with matplotlib python ../../docs/m3/qa/mobile-e2e/plot_mobile_e2e.py
```

Two helpers exist because of how `flutter test` runs on Android:

- **`integration_test/support/grant_permissions.sh` (SOS):** `flutter test` installs a fresh app for every run, and a test cannot answer Android's system permission dialog. The script waits until the app is installed, then grants location, notifications and microphone with `adb shell pm grant`. `run_flows.sh` starts it for the SOS flow. Without it, the test stops with "location permission not granted".
- **Screenshots through the log:** `flutter test` uninstalls the app after the run, so a file saved on the device cannot be pulled. Each test prints its one screenshot as numbered base64 lines (`P7-05 SHOT …`). `integration_test/support/extract_screenshots.py <log> <dir>` rebuilds the PNG, and `run_flows.sh` does this for a passed run. On Android the screenshot turns the Flutter surface into an image until the test ends, so each test takes exactly one, after the map.

`run_flows.sh` keeps the full logs in `build/integration_test_logs/` (gitignored: they hold the screenshot data). It writes `mobile-e2e-<flow>-<stamp>.json` here with the measurements only (no ids, tokens, phone numbers or URLs) and never retries a failed run. The live tests sign in with the local seed password from `compose.yaml`; if your local stack uses a private one, add `--dart-define=SEED_USER_PASSWORD=…` to the `flutter test` command. These tests are for a local stack only, never the demo stack (P7-08). They are not part of mobile CI (they need an emulator); `flutter analyze` covers them.

## 8. For the M3 PDF

| Scenario | Method | Stimulus | Measure | Target | Result | Pass |
|---|---|---|---|---|---|---|
| Civic report from the phone (FR-03–05) | Flutter `integration_test` on the emulator, live stack, 3 runs | Report with one photo, submit | Submit → `ACCEPTED` | ≤ 30 s | median 1.30 s, max 1.46 s | ✅ |
| SOS from the phone (QA 5.1, FR-06) | Same | Panic hold, UNVERIFIED citizen | `POST /sos` → `201` (app) | < 500 ms | median 311 ms, max 319 ms | ✅ |
| | | | Hold → `RECEIVED` on screen | — | median 895 ms, max 990 ms | — |
| Onboarding UI (FR-01, FR-02) | Same, in-process fakes | Sign-up to VERIFIED | Flow completes | 3 in a row | 3 of 3 (`d6ebcc7`); 1 earlier run failed on a test timing bug, fixed | ✅ |

Graph: `mobile-e2e-timings.png`. Screenshots: `r1-receipt-accepted.png`, `r2-sos-cancelled.png`, `r3-verified-home.png`.

## 9. For M4 (ATAM)

| Number | Value | Unit |
|---|---|---|
| On-device civic report, submit → `ACCEPTED` (median / max of 3) | 1.30 / 1.46 | s |
| On-device SOS, `POST /sos` → `201` (median / max of 3) | 311 / 319 | ms |
| On-device SOS, hold complete → `RECEIVED` on screen (median / max of 3) | 895 / 990 | ms |
