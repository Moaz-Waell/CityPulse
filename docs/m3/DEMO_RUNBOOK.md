# CityPulse demo runbook

Setting up, checking and rescuing the demo. The storyline (who clicks what, what to say) is in [`DEMO_SCRIPT.md`](DEMO_SCRIPT.md).

**Demo day uses the main checkout on the demo laptop** (the folder named `CityPulse`, the one with the team's `.env` and secrets), never the rehearsal clone. All checkouts share one Docker project, `citypulse`, so they also share containers, ports and **data volumes**: run the stack from one checkout at a time, and delete the volumes (`docker compose down -v`) before switching to a checkout that has other keys.

Commands are for **Git Bash** in the repository root unless a step says otherwise.

## 1. Roles and devices

| Device | Who | Used for |
|---|---|---|
| Demo laptop (Windows 11, 32 GB) | Moaz | Runs the whole stack (`make demo`); browser window 1 = Dina (dispatcher), window 2 (private window) = Mona (manager) |
| Backup laptop (Windows 11, 32 GB) | Shahd | Same checkout and secrets, images already built, stack **stopped** (section 7) |
| Demo phone (Android, SIM with an SMS bundle) | the citizen presenter; Moaz owns it | Debug build of the app (Sara, later Ali) **and** the "SMS Gateway for Android" app, which sends the OTP codes. Keep it on a charger |
| Crew phone, or the emulator | the crew presenter | Debug build of the app: Omar |
| Hotspot phone (an iPhone worked) or a pocket router | Moaz | Only the network for all other devices. Keep it on a charger, mobile data on. It can also receive the OTP of a live sign-up |

- **Demo-day network: the hotspot of a separate phone, or a pocket router**, with a strong password that only the team knows. The laptop, the demo phone and the crew phone join it. Nobody else can reach the stack, and devices can talk to each other; university Wi-Fi often blocks that. Map tiles, push and the SMS gateway use its internet. On Windows set this network to **Private** (Settings → Network → Wi-Fi → properties) and check that it stays so.
- **Never use the demo phone as the hotspot.** Everything works except the call: on the hotspot phone WebRTC gets only the mobile data path, not its own hotspot, so the laptop and the phone find no direct path and the call ends as "Call failed" after 15 to 26 s. In the rehearsal of 14 Dec 2026 it failed twice this way, and connected twice with a separate hotspot phone.
- The WebRTC call needs the laptop and the phone on the same network, even when the phone is also on USB.
- **The laptop's IP address changes with the network.** On every new network repeat T-1 h step 2: `STORAGE_PUBLIC_ENDPOINT` in `.env`, the address in the app's `demo.json`, then `make demo` and a new app build.
- Use the dispatcher console **on the demo laptop, at `http://localhost:8080`**. A browser gives the microphone only to `localhost` or HTTPS, so a console opened at `http://<LAN IP>:8080` cannot call.

## 2. Checklists

### T-24 h

1. Main checkout on the commit to be shown: `git fetch origin && git switch dev && git pull`.
2. Secrets: `make keys` (creates only what is missing). Copy the real Firebase service account to `infra/secrets/fcm-service-account.json`: `make keys` writes only an empty placeholder, with which no push is sent. Copy `google-services.json` to `frontend/mobile/android/app/` (both from the offline team folder).
3. Put the live-provider values in `.env` (from the offline secrets file; never commit it):

   | Variable | Value |
   |---|---|
   | `SMS_GATEWAY_URL`, `SMS_GATEWAY_USERNAME`, `SMS_GATEWAY_PASSWORD` | from the SMS gateway app |
   | `NOMINATIM_CONTACT_EMAIL` | the team contact address |
   | `STORAGE_PUBLIC_ENDPOINT` | `http://<LAN IP>:9000` for phones on Wi-Fi, or `http://localhost:9000` when every phone is on USB |
   | `SEED_USER_PASSWORD` | a private value, **always required** (section 5) |

   Without a private `SEED_USER_PASSWORD`, `make demo` and `make tunnel` refuse to start. Section 5 says why and how to choose it.

   Leave `APP_ENV`, `SMS_PROVIDER`, `VOICE_PROVIDER` and `PUSH_PROVIDER` alone: `make demo` sets them.
4. Build and start: `make demo`, then `make smoke`.
5. Build the app for the phones. Keep the LAN address out of git:

   ```bash
   mkdir -p local && cp frontend/mobile/env/demo.json local/demo.json      # local/ is gitignored
   # edit local/demo.json: replace 192.168.x.x with the laptop's LAN IP, in both URLs
   cd frontend/mobile
   flutter pub get && dart run build_runner build --delete-conflicting-outputs
   flutter build apk --debug --dart-define-from-file=../../local/demo.json
   adb install -r build/app/outputs/flutter-apk/app-debug.apk
   ```

   It must be a **debug** build: release builds refuse plain HTTP. For a phone on USB build with `env/local.json` instead.
6. Windows Firewall: allow inbound TCP 8080 and 9000 on private networks, and set the Wi-Fi to "Private". Check from the phone's browser: `http://<LAN IP>:8080/healthz` shows `{"status":"ok"}`.
7. Do the whole T-1 h list once, and rehearse the script.

### T-1 h

1. Laptop on the charger; sleep, screen lock and Windows Update restarts off; Docker Desktop running; nothing heavy open.
2. LAN IP: `ipconfig`, the IPv4 address under "Wi-Fi" (ignore VirtualBox, WSL and other virtual adapters). **If it changed**, update `STORAGE_PUBLIC_ENDPOINT` in `.env` and `local/demo.json`, then repeat steps 4 and 5 of T-24 h.
3. Fresh data, if wanted (section 5), then `make demo` and `make smoke`. Smoke must end with `smoke: done`.
4. Phones on USB or the emulator: `make android-ports`. Repeat after every reconnect or emulator restart.
5. **Test OTP SMS:** in the app choose sign-up with a team member's own number. The SMS arrives within about 30 s. (Limit: 5 codes per phone per hour, and 3 requests a minute from one network.)
6. **Notification permission on the demo phone.** The app asks for it only on the e-KYC status screen and when an SOS starts tracking, so Sara, who is already verified, may never be asked. Set it and check it:

   ```bash
   adb shell pm grant com.citypulse android.permission.POST_NOTIFICATIONS
   adb shell dumpsys package com.citypulse | grep POST_NOTIFICATIONS     # … granted=true
   ```

   Without USB: Settings → Apps → CityPulse → Notifications → on. Turn "Do not disturb" off.
7. **Test push:** send a report as Sara and put the app in the background. "Report accepted" arrives within seconds.
8. **Test call:** Ali sends an SOS; Dina opens the alert and calls; answer on the phone; talk both ways; hang up; close the alert. Allow the microphone in the browser and on the phone now, so no prompt appears on stage.
9. Pre-load the maps (section 3).
10. Optional, only if a device cannot join the Wi-Fi: `make tunnel` prints a temporary `https://….trycloudflare.com` address. It carries the API, the WebSockets and the console, **not** photo upload or display (storage has its own port), and it has no uptime promise.

    Its address is open to the whole internet, so `make tunnel` also refuses without a private `SEED_USER_PASSWORD`. Stop the tunnel right after use.

### T-10 min

1. `make smoke` → `smoke: done`.
2. Dina and Mona signed in, in separate windows. Sign in slowly: the gateway allows 10 logins a minute from one network.
3. Dina's console shows the live map and no old alert. Close or cancel leftovers.
4. Phones: signed in, location on, over 50 % battery, volume up, screen timeout long.
5. SMS gateway app on the demo phone: open and online. Hotspot phone: charging, hotspot on, all devices joined.
6. Backup laptop: awake, stack stopped, checkout on the same commit.

## 3. Map tiles (OpenFreeMap)

Tiles come from a free public service without an uptime promise. Now and then a tile is missing: a grey square, or an area without streets.

- **Before the demo**, pan and zoom slowly over **Downtown, Zamalek, Garden City and Dokki**, from the whole-city view down to street level, on every client: Dina's live map, Mona's civic map and heatmap, Sara's and Ali's phones. The browser and the app then keep those tiles in their cache. Do not clear caches or use a fresh private window afterwards.
- **If tiles are missing on stage:** zoom one step in or out and go on. Say: *"The background map is a free public service, and one tile did not load. The pins, positions and alerts come from our own system and are not affected."* That is true: they are drawn over the tiles from our own API.

## 4. Accounts

Password for all seeded accounts: the private `SEED_USER_PASSWORD` from `.env` (section 5). Phone numbers (the login names) are in `infra/seed/seed_manifest.json`; keep them off the slides.

| Name | Role | Used for |
|---|---|---|
| Mona Manager | Manager (console) | Triage, assignment, disputes, admin, analytics |
| Dina Dispatcher | Dispatcher (console) | SOS alerts, live tracking, the call |
| Karim Dispatcher | Dispatcher (console) | Second console: shows that both see the alert |
| Omar Roads Worker | Field crew (app) | Roads work order: travel, start, completion photo |
| Hassan, Youssef, Mahmoud, Tarek | Field crew (app) | Lighting, water, waste, parks crews |
| Sara Citizen | Citizen, verified (app) | Civic report, confirmation and rating |
| Nour Citizen | Citizen, verified (app) | Second citizen: upvote of Sara's report |
| Ali Citizen | Citizen, **not** verified (app) | SOS without e-KYC; e-KYC demo |

## 5. Data

- **A private `SEED_USER_PASSWORD` in `.env` is required for `make demo`, on every network.** The default is in this public repository, and the gateway answers everyone on the same network, so anyone there could sign in to every seeded account, Mona's manager account included. `make demo` refuses an empty or default value, and so does the seed job.
  - 8 characters or more with a letter and a digit (the seed job refuses less, and nobody can then sign in), and **no `$`**: Docker Compose would expand it and could print part of the password in a warning.
  - Keep it in the offline secrets file and use the **same value on the backup laptop**. Tell the presenters in person, never in a chat or on a slide.
  - After a change run `make demo` again: the seed job stores it.
- `make demo` migrates and seeds on every start, and keeps existing data. The seed is idempotent.
- Reset when old test tickets or alerts would confuse the audience: the evening before, or at T-1 h at the latest. Never in the last 30 minutes.

  ```bash
  docker compose down -v      # DELETES all local data
  make demo && make smoke
  ```

  (`make reset` deletes the same data but starts the **development** stack; follow it with `make demo`.)
- Time needed: see [`qa/clean-clone/results.md`](qa/clean-clone/results.md) for a first build. With images already built, see the note there.
- **After any load test on this laptop** delete the data as above before `make demo`: `make load-qa51` creates up to 20 extra citizens, with the password the local stack had then (the public default, unless `.env` has a private one). They stay in the volume.
- **The test targets refuse to run on the demo stack:** `make security`, `e2e`, `resilience`, `probe-analytics` and the two load tests stop before they send anything when the running worker does not use the console SMS provider in a local environment. Started directly, without `make`, the scripts have no such check. Do not request codes for the seeded accounts in the app: their numbers are placeholders, and with the SMS gateway on the code could reach a stranger.
- **After the demo, set `STORAGE_PUBLIC_ENDPOINT` back to `http://localhost:9000` in `.env` before running any test target**, and start the local stack again (`make down`, then `make up`). With the LAN address the tests that upload or open photos fail.
- Keep `infra/secrets/` as it is while the volumes exist: new database passwords do not match an old volume, and without its KMS key MinIO cannot read the stored ID photos.

## 6. Failure playbook

First look, always: `make ps`, then `make logs s=<service>`.

| Symptom | Check | Fix |
|---|---|---|
| A container is unhealthy or restarts | `make ps`, `make logs s=<service>` | `docker compose -f compose.yaml -f compose.demo.yaml up -d <service>`. Still bad after a minute: `make demo`. Still bad: section 7 |
| "password authentication failed" for a database login | The volume is from another set of keys (another checkout, or regenerated secrets) | Bring back the old `infra/secrets/`, or section 5 reset |
| MinIO does not start; services wait for it | `docker compose logs minio` says `minio_kms_secret_key is missing or empty` | `make keys`, then `make demo` |
| OTP SMS does not arrive | SMS gateway app on the demo phone: online? SIM has credit? `make logs s=worker`: `sms sent` means the gateway took the message | Reopen the gateway app and request a new code after 60 s. Otherwise read the code from the worker log (below). Or use a seeded account, which needs no OTP |
| Push does not arrive | Permission (T-1 h step 6). `make logs s=worker`: `push rejected by fcm`, or push disabled? Real service account file in place? Signed in on this phone? | Grant the permission; sign out and in again (registers the device). On stage: pull to refresh, the app shows the new state without the push |
| The call rings but has no sound, or ends as "Call failed" | Is the demo phone itself the hotspot? Phone and laptop on the same network? Console opened at `localhost`? Microphone allowed on both? | Put both on the hotspot of a separate phone and call again. `WEBRTC_ICE_SERVERS` (`.env`) must be a JSON list; after a change, `make demo`. On stage: go on without the call; the alert flow does not depend on it |
| The call does not ring | The app must show the SOS status screen with a live connection | Reopen the app (it re-attaches to the active alert) and call again |
| The console shows no new alert | Top bar: connected? | A socket closed with `1013` reconnects by itself (0.5 s, growing to 30 s) and reloads the active alerts. Last resort: reload the page |
| A new report is not on the console map or in its table | The app pins the phone's **real** position, and the table lists only tickets inside the map view | Zoom the console map out until the ticket appears. Plan it: stand inside a seeded zone (Downtown, Zamalek, Garden City, Dokki), move the pin there in the app, or tell the audience you zoom out to find it |
| The app cannot reach the laptop | Phone browser: `http://<LAN IP>:8080/healthz` | USB or emulator: `make android-ports`. Wi-Fi: same network, firewall, unchanged LAN IP (T-1 h step 2) |
| Photos do not upload or show, the rest works | `STORAGE_PUBLIC_ENDPOINT` must be reachable from that device | Correct it in `.env`, then `make demo` |
| "Too many requests" (`429`) | Many logins or OTP requests from one network | Wait for the time in `Retry-After` (login 6 s, OTP 20 s, otherwise 1 s), then try **once** |
| `503 Service unavailable` | `make ps`: the service behind that address is down | As the first row. The app retries by itself after `Retry-After` |
| SOS answers "unavailable" for a few seconds | Redis was restarted | Wait 5 s and send again. The app shows the direct-dial numbers meanwhile, by design |

**OTP codes from the worker log.** `make demo` hides the codes, so restart only the worker with two settings changed. Everything else (push, data, consumers) stays the same; it takes about 10 seconds. Tested in the rehearsal of 14 Dec 2026.

```bash
docker compose -f compose.yaml -f compose.demo.yaml -f - up -d --no-deps worker <<'YAML'
services: {worker: {environment: {APP_ENV: local, SMS_PROVIDER: console}}}
YAML
# request a new code in the app, then (not on the projector):
docker compose logs --no-log-prefix --since 2m worker | grep "OTP for"
# back to real SMS:
docker compose -f compose.yaml -f compose.demo.yaml up -d --no-deps worker
```

## 7. Switching to the backup laptop

Prepared at T-24 h on the backup laptop: same commit, the same offline secrets and `.env` values (with **its own** LAN IP), `make demo` and `make smoke` passed once, then `docker compose stop`.

When the demo laptop fails (decide within two minutes):

1. Backup laptop: join the same Wi-Fi, run `make demo`, then `make smoke`.
2. Phones: the app has the laptop's address built in. Install the APK prepared on the backup laptop (`adb install -r …`), or use USB with the `env/local.json` build and `make android-ports`.
3. Open the console at `http://localhost:8080` on the backup laptop and sign in again.
4. Data does not move: the backup starts from its own seed. Begin again at the last step of the script that stands on its own.
5. The SMS gateway app needs no change in cloud mode. In local mode it must be on the same network.

## 8. Storyline

[`DEMO_SCRIPT.md`](DEMO_SCRIPT.md): steps, presenters, time budget and what to say. Each fallback there points to a row of section 6.
