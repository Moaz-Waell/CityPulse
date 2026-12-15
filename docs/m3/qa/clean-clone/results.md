# Clean-clone rehearsal (P7-01 R12, P7-05)

A fresh `git clone` in a new folder, brought to a running stack, then the main flows tried by hand.

| Laptop | Branch / commit | Mode | Clone → healthy (min:s) | Smoke | Live checks | Notes |
|---|---|---|---|---|---|---|
| Demo laptop (Moaz) | `feat/P7-01-qa51-demo` / `d107c90` | `make demo` (live providers) | **0:43, cached build** | ✅ `smoke: done` | Report, OTP SMS, push, SOS ✅; voice call ✅ 2/2 connected on a separate hotspot phone (0/2 with the demo phone as the hotspot, cause below) | Docker reused 66 cached layers; not a first-time number |
| Backup laptop (Shahd) | `feat/P7-05-mobile-e2e-docs` / `706c64a` | `docker compose up -d --build` from the README only (local providers) | **0:57, cached build** | ✅ `smoke: done` | Console: Dina and Mona ✅; app: Sara report → `ACCEPTED` ✅; `make e2e` 4/4 ✅; `make security` 13 passed, 2 skipped (no demo card) | `COMPOSE_PROJECT_NAME=citypulse-cc` (own volumes); three README fixes, see [P7-05](#p7-05-backup-laptop-readme-only) |

## 1. Run header

| | |
|---|---|
| Date and time (UTC) | 2026-12-14, 16:51 (timed start) to 17:25 |
| Laptop | Intel Core i9-11950H @ 2.60 GHz, 32 GB RAM, Windows 11 Pro (10.0.26300) |
| Docker Desktop | Engine 29.10.1, limits 4 CPUs / 7.76 GiB |
| Stack mode | `make demo`: built images, SMS gateway, Firebase push, WebRTC call, Nominatim |
| Start state | No CityPulse containers, networks or volumes (`docker compose down -v`) |
| Phone | Android 16, debug build made in the clone, on Wi-Fi; USB only to operate it |
| Tools | Flutter 3.50, Playwright (Chromium) for the console, adb for the phone |

## 2. Time to healthy

| Step | Time |
|---|---|
| `git clone -b feat/P7-01-qa51-demo` | 9.5 s |
| `make keys` + `make demo` → all 8 services healthy, all 6 jobs exited 0 | 33 s |
| **Clone → healthy** | **43 s** |
| `make smoke` green | 7 s later |
| App for the phone (dependencies, code generation, APK), not part of the total | 319 s |

**How to read 43 s.** The images had been built on this laptop earlier the same day, so Docker took almost every layer from its cache. The number shows keys, start-up, migrations and seeding. It does not show base image downloads, package installs or the web build. An uncached build was not run because the laptop was on mobile data. Shahd's run in P7-05 gives the first-time number.

The time between the clone and `make keys`, when the secrets were copied by hand, is not counted.

**Not tested: the `.env` step.** `.env`, the Firebase service account and `google-services.json` were copied from the main checkout; `.env` was not built by following the runbook (T-24 h step 3). P7-05 should do that step from scratch.

**The runbook changed after the cloned commit `d107c90`,** mostly because of this rehearsal: the missing `local/` folder, a private seed password on shared networks, the separate hotspot phone, the OTP fallback and the map zoom note. P7-05 rehearses the final text.

## 3. Live checks

| Check | Result | Measured |
|---|---|---|
| Dispatcher signs in on the console | ✅ | Live map open |
| Civic report from the phone (camera photo) shows on the console | ✅ | Accepted at once. The phone was 15 km from the map centre, so the map had to be zoomed out |
| Push notification | ✅ | Permission granted; shown 1.3 s after the manager's action, app in the background |
| OTP SMS | ✅ | Delivered, code entered by hand; the server accepted it and created the account. Delivery time not measured |
| OTP SMS on the second network | ✅ | Password reset code; the SMS gateway reports it as delivered |
| Address lookup (Nominatim) | ✅ | Two lookups answered, 0.31 s and 0.56 s |
| SOS → alert on the console | ✅ | **Under 0.1 s** from the service receiving the SOS to the frame in the browser. The clocks of browser, laptop and Docker differ by about 40 ms, so a smaller figure would not be honest; `qa51/` has the exact measurement. A phone-to-laptop round trip adds about 10 ms |
| SOS handled to Closed | ✅ | Acknowledge, dispatch, on scene, close; the phone showed every step |
| Voice note with the SOS | ✅ uploaded | The console shows the player; playback not checked |
| **Voice call, demo phone = hotspot** | ❌ 0/2 connected | Rang and was answered, then `FAILED` 19 to 26 s after the dispatcher started the call |
| **Voice call, separate hotspot phone** | ✅ 2/2 connected on a separate hotspot phone | `connectionState` and `iceConnectionState` = `connected`; the timer ran on the phone; 26 ms round trip; 1 of 3580 packets lost in the first call, which lasted 72 s |
| Audio of the call, heard by a person | ✅ | Both directions, clear (first call) |
| OTP codes from the worker log (fallback) | ✅ | Only `APP_ENV` and `SMS_PROVIDER` differ in the worker; same image, mounts, consumers and timers; a code from the log created an account on the repository's spare test number, and no SMS was sent to it; switching back restored the demo settings |

**Why the first two calls failed.** ICE candidate types (no addresses):

| | Phone offers | Laptop offers | Result |
|---|---|---|---|
| Demo phone is the hotspot | host on **mobile data**, public (STUN) | host on the hotspot network, public (STUN), two virtual adapters | No pair connects |
| Both are clients of another phone | host on the **hotspot network**, host and public (STUN) on mobile data | the same | hotspot ↔ hotspot, direct |

The phone's own WebRTC log listed only the loopback and the mobile data network in the first case. An Android phone does not give apps its own hotspot interface, so there is no direct path to the laptop. The runbook now asks for a separate hotspot phone or a pocket router.

**Warnings.** `make demo` printed none. The only warnings in the service logs came when the stack was recreated for the second network: the emergency service asked for the signing keys twice before identity had started, then got them.

## 4. For M4 (ATAM)

| Number | Value | Unit |
|---|---|---|
| #10: clone → healthy, demo laptop, **cached build** | 0:43 | min:s |
| #10: clone → healthy, backup laptop, **cached build** (README only) | 0:57 | min:s |
| #10: clone → healthy, first build (no Docker cache) | not measured (team decision, 15 Dec 2026) | min:s |

After the rehearsal the clone's volumes were deleted, with the two accounts made in it, and the main checkout was reset (`make reset`, smoke green).

## P7-05: backup laptop, README only

| | |
|---|---|
| Date and time (UTC) | 2026-12-15, 14:05 (timed start) to 14:35 |
| Laptop | 12th Gen Intel Core i7-1265U, 32 GB RAM, Windows 11 Pro |
| Docker Desktop | Engine 29.10.1, Compose 5.8.1, limits 4 CPUs / 7.76 GiB |
| Start state | New empty folder; the main CityPulse stack stopped (`docker compose down`, data kept); Docker image and build cache warm from the same day |
| Followed | Only the root `README.md` of the cloned commit; no `.env`, no copied files |
| Deviation | `COMPOSE_PROJECT_NAME=citypulse-cc` in the shell, so the clone got its own Docker volumes (see "First attempt") |

| Step | Time |
|---|---|
| `git clone -b feat/P7-05-mobile-e2e-docs` | 20.7 s |
| `make keys` | 1.7 s |
| `docker compose up -d --build` (returns when the services are started) | 22.9 s |
| Wait loop from the README until every service is `healthy` | 12.1 s |
| **Clone → healthy** | **57.4 s** |
| `make smoke` green | 6.4 s later |
| App: `flutter pub get` + `build_runner` (not part of the total) | 203 s |

**Live checks on the clone's stack**

| Check | Result |
|---|---|
| Console sign-in as Dina (dispatcher) | ✅ live SOS console, empty queue, map tiles shown |
| Console sign-in as Mona (manager) | ✅ civic map, triage, disputes, analytics, admin in the menu |
| App sign-in as Sara on the emulator (`citypulse_pixel`), the README's mobile steps | ✅ report with a photo → receipt `ACCEPTED` in 4.6 s (`integration_test/civic_report_flow_test.dart`, run from the clone) |
| `make e2e` | ✅ 4 passed (E1–E4) |
| `make security` | ✅ 13 passed, 2 skipped (the two checks that need the gitignored demo ID card) |

**First attempt (failed, kept here).** The first clone used a folder named `CityPulse-cc` to keep it apart from the main checkout. `compose.yaml` pins `name: citypulse`, so the folder name changes nothing: the clone's stack started on the main checkout's volumes with its own new secrets, and the three `migrate-*` jobs exited 1 before any service started. The stack was stopped at once. The main stack was checked afterwards: every service healthy, `make smoke` green, MinIO readable with its own secrets. Nothing was lost.

**README fixes from this rehearsal** (all in this branch):
1. `docker compose up --wait` exits 1 on a fresh start when the one-shot `seed-identity` job finishes (no service depends on it), although the stack is fine. The Quick start now starts the stack, waits with a loop until every service is `healthy`, then runs `make smoke`.
2. A new clone reuses the volumes of an older checkout on the same machine (fixed project name). The README says so and tells the reader to run `docker compose down -v` in the old checkout first.
3. In a fresh clone the backend suites and `make e2e` / `security` stopped with `ModuleNotFoundError` (`alembic`, `websockets`): `uv run` installs only the workspace root. The README now has the one-time `cd backend && uv sync --all-packages --frozen` that CI runs.

**Not rehearsed in P7-05:** the demo path (`make demo` with a private `SEED_USER_PASSWORD`, live providers), the `.env` step from scratch, the final runbook text and a first-build time. This run covers the local README path only.

After the rehearsal the clone's stack was removed with its own volumes (`docker compose down -v` with `COMPOSE_PROJECT_NAME=citypulse-cc`); the main checkout's data was not touched.

