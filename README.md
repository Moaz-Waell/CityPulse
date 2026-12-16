# CityPulse

CityPulse is a civic platform for Egyptian cities. **Citizens** report street problems (potholes, broken lights, leaks) with a photo and a map pin, follow the repair, and send an emergency **SOS** that a dispatcher sees live on a map. **Field crews** get work orders on their phone and prove a repair with an on-site photo. **Dispatchers** handle SOS alerts, track the caller and can call them in the app. **Managers** triage reports, assign crews, decide disputes, change the configuration and read analytics. Citizens verify their identity once (e-KYC) when they sign up.

Course project for CSE4203 Software Architecture, Group 7SE2, Milestone 3: a working prototype of all 14 functional requirements (FR-01 to FR-14), started with one command.

## Architecture at a glance

![CityPulse containers (C4 Level 2)](docs/diagrams/png/Container%20view%20(C4%20Level%202).png)

**Style:** service-based with event-driven paths (ADR-001). Three services and one background worker sit behind one gateway. Workflows use REST; the emergency path uses Redis Pub/Sub and WebSockets for speed, and slow jobs go through Redis Streams (ADR-002).

| Container | What it does |
|---|---|
| API gateway (Nginx 1.30) | One entry point: routes `/api/*` and `/ws/*`, rate limits, size limits, serves the web console (ADR-007) |
| Identity & e-KYC service (FastAPI) | Sign-up, OTP, address, login and JWTs, KYC submission; the only owner of personal data (ADR-004, ADR-008) |
| Civic workflow service (FastAPI) | Reports with the 30 m duplicate check, tickets, work orders, proof photos, ratings, disputes, configuration, analytics |
| Emergency realtime service (FastAPI + WebSockets) | SOS intake, live GPS, dispatcher feed, in-app call signalling; writes only Redis |
| Background worker | Report intake, ID check (OCR, digit classifier, face match), SMS and push, emergency archive, timers |
| PostgreSQL 18 + PostGIS 3.6 | `identity_db` and `citypulse_db` (schemas `civic`, `emergency`), one login per owner |
| Redis 8.10 | Streams, Pub/Sub, live positions, receipts, caches |
| MinIO (S3 API) | Buckets `kyc-private` (encrypted ID photos) and `media`; clients upload with presigned URLs (ADR-005) |
| Web console (React 19.3, MapLibre) | Dispatcher and manager screens |
| Mobile app (Flutter 3.50) | Citizen and field-crew app, one app with role-based screens |

Main tactics: a separate emergency process that never waits for PostgreSQL (ADR-001, ADR-006); two-step civic intake, `202` first and the 30 m check in the worker (ADR-003); direct-to-storage uploads (ADR-005); local JWT checks in every service (ADR-008); configuration as data (ADR-009). ADR-001 to ADR-009 are in [`docs/project/SAD.md`](docs/project/SAD.md) Section 5; the M3 decisions are in [`docs/adr/`](docs/adr/). All views (C4, deployment, sequences, data) are in [`docs/diagrams/`](docs/diagrams/).

## Quick start (one command)

**You need:** Docker Desktop with at least 6 GB of memory and 4 CPUs for Docker, Git, and Git Bash on Windows (it brings `bash` and `openssl`). `make` is optional: every target is a script in `infra/scripts/`.

```bash
git clone https://github.com/Moaz-Waell/CityPulse.git
cd CityPulse
make keys                     # once: secrets into infra/secrets/ (no make: bash infra/scripts/gen-keys.sh)
docker compose up -d --build  # the one command: builds, migrates, seeds and starts everything
until ! docker compose ps --format '{{.Health}}' | grep -qv '^healthy$'; do sleep 3; done   # wait until healthy
make smoke                    # health, APIs, web console, worker (no make: bash infra/scripts/smoke.sh)
```

- **Healthy** means `docker compose ps` shows `identity`, `civic`, `emergency`, `worker`, `gateway`, `postgres`, `redis` and `minio` as `healthy`, the one-shot jobs (`minio-init`, `migrate-*`, `seed`, `seed-identity`) as exited with code 0, and `make smoke` ends with `smoke: done`.
- **Open the console:** http://localhost:8080
- **Time:** about one minute from `git clone` to a healthy stack when Docker already has the images cached (57 s on the backup laptop, 43 s on the demo laptop). A first build on a new machine also downloads the base images and builds every image; that time was not measured ([`docs/m3/qa/clean-clone/results.md`](docs/m3/qa/clean-clone/results.md)).
- **No `.env` file is needed** for a local stack: every setting has a local default (console SMS, push to the log, fake voice, fake geocoder unless `NOMINATIM_CONTACT_EMAIL` is set).
- If `docker compose up` ran before `make keys`, Docker created empty folders in `infra/secrets/`; run `make keys` again (it removes them).
- Do not use `docker compose up --wait`: it reports an error when the one-shot `seed-identity` job finishes, although the stack is fine.
- **Ran CityPulse on this machine before?** The Compose project is always named `citypulse`, so a new clone reuses the Docker volumes of an older checkout, and its new secrets do not match them (the `migrate-*` jobs then exit 1). Run `docker compose down -v` in the old checkout first (it deletes that local data).
- Stop with `docker compose down` (keeps data). `make reset` deletes all local data and starts fresh (it asks first).

## Demo accounts

Local stacks only. Password for every seeded account: **`CityPulse-dev-2026`** (the local default of `SEED_USER_PASSWORD` in `compose.yaml`). The phone numbers are the `+2010000000NN` placeholders in [`infra/seed/seed_manifest.json`](infra/seed/seed_manifest.json).

| Role | Name | What to try |
|---|---|---|
| Manager | Mona | Console: civic map, triage and assignment, disputes, analytics, admin (departments, categories, zones, crews, staff) |
| Dispatcher | Dina, Karim | Console: live SOS map, acknowledge → dispatch → on scene → close, in-app call |
| Field crew | Omar, Hassan, Youssef, Mahmoud, Tarek | App: work orders, start travel and work, completion photo within 50 m |
| Citizen, verified | Sara, Nour | App: report a problem, my reports, confirm or dispute a repair, SOS |
| Citizen, not verified | Ali | App: SOS works before e-KYC (D6-3); reporting needs the ID check |

The demo stack never uses this password: `make demo` refuses to start unless `.env` holds a private `SEED_USER_PASSWORD` (see [Demo day](#demo-day)).

## Mobile app

Details: [`frontend/mobile/README.md`](frontend/mobile/README.md). With the stack up and an Android emulator or USB phone:

```bash
make android-ports                     # adb reverse 8080 + 9000; again after every emulator restart
cd frontend/mobile
flutter pub get
dart run build_runner build --delete-conflicting-outputs
flutter run --dart-define-from-file=env/local.json
```

## Running the tests

Once after cloning, install the backend workspace with every package and its test tools (as CI does). Without it, the backend suites and `make e2e`, `security` and `contract` stop with `ModuleNotFoundError`:

```bash
cd backend && uv sync --all-packages --frozen && cd ..
```

| Suite | Command | Needs |
|---|---|---|
| Backend unit + API | `cd backend && uv run pytest -q -m "not integration"` | uv (it installs Python 3.15) |
| Backend static checks | `cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy packages && uv run lint-imports` | uv |
| Integration (testcontainers) | `make test-integration` | Docker |
| Contract: SAD routes vs OpenAPI, role matrix | `make contract` | uv, no Docker |
| Architecture conformance | `uv run python tests/conformance/check_conformance.py` | uv |
| Security, QA 5.3 live checks | `make security` | stack up, best right after `make reset` (leftover test data such as reset codes for the seeded numbers fails the database check); the local demo ID card for two of the checks (see [`tests/security/README.md`](tests/security/README.md)) |
| End-to-end flows E1–E4 | `make e2e` | stack up |
| Fault injection F1–F4 | `make resilience` (about 20 min, deletes local data, asks first) | stack up; see results |
| Load, QA 5.1 SOS | `make load-qa51 ARGS="--mode normal"` | stack up, k6, quiet laptop; see results |
| Load, QA 5.2 civic spike | `make load-qa52 ARGS="--rate 300 --duration 5m --faults 60,90,100,170"` | stack up, k6, quiet laptop; see results |
| QA 5.5 config change under load | `make qa55` (human operator) or `make qa55 ARGS="--auto-go"` (automated console run, Playwright) | stack up, k6; see results |
| QA 5.4 sign-up statistics | `make qa54-stats ARGS="--since <UTC ISO time>"` | stack up (read-only) |
| Web unit + lint + build | `cd frontend/web && npm ci && npm run lint && npm run typecheck && npm test -- --run && npm run build` | Node (version in `frontend/web/.nvmrc`) |
| Web end-to-end (Playwright) | `make e2e-web` | stack up; `npx playwright install chromium` once |
| Mobile unit + layer check | `cd frontend/mobile && flutter analyze && flutter test --exclude-tags golden && bash tool/check_layers.sh` | Flutter 3.50 |
| Mobile integration | see [`frontend/mobile/README.md`](frontend/mobile/README.md#integration-tests-integration_test-p7-05) | stack up, emulator |

The test targets that change data (`security`, `e2e`, `resilience`, the load tests) refuse to run on the demo stack. "See results" = the full evidence runs take long; their results are in the next section.

## Quality-attribute evidence

Index of every results file: [`docs/m3/qa/README.md`](docs/m3/qa/README.md).

| Scenario | Target | Result | Evidence |
|---|---|---|---|
| QA 5.1 Performance, SOS | `201` p95 < 500 ms; on the console p95 < 1 s; nothing missing | **PASS:** `201` p95 15.8 ms, console 16.5 ms (normal); 9.9 / 11.2 ms with 300 reports/min running; 2,165 of 2,165 SOS answered `201` and seen on both consoles | [`qa51/results.md`](docs/m3/qa/qa51/results.md) |
| QA 5.2 Availability, civic spike | 0 lost reports, ≥ 99.9 % available, during faults | **PASS:** 3 of 3 runs + baseline; 6,004 reports accepted, 0 lost, 100 % availability; intake p95 305 ms with faults, 7.3 ms without | [`qa52/results.md`](docs/m3/qa/qa52/results.md) |
| QA 5.3 Security | every unauthorised access refused; no leaks | **PASS:** 15 of 15 live checks (storage, logs, database dump, gateway errors) | [`qa53/results.md`](docs/m3/qa/qa53/results.md) |
| QA 5.4 Usability, sign-up | ≥ 85 % first try, < 3 min | **PASS (automated pipeline):** 8 of 8 synthetic IDs verified on the first try (~1 s sign-up, 2.0 s median KYC decision), 8 of 8 spoof cutouts rejected; UI flow covered by 1,056 mobile tests + 3 mobile E2E flows. Live trials with first-time human users are an M4 / post-prototype item (protocol ready) | [`qa54/results.md`](docs/m3/qa/qa54/results.md) |
| QA 5.5 Modifiability, live config | new category visible ≤ 60 s, 0 restarts, < 2 h total | **PASS:** category visible in 48 s / 23 s; full Playwright console workflow (department → category → crew → accepted report) in 61 s / 40 s under 300 reports/min, 0 restarts on 14 containers, 100 % availability | [`qa55/results.md`](docs/m3/qa/qa55/results.md) |
| Fault injection F1–F4 | no lost work; fast failure; recovery | **PASS:** worker crash, PostgreSQL paused, Redis outage (after the P7-07 fix), poison message → dead letter | [`resilience/analysis.md`](docs/m3/qa/resilience/analysis.md) |
| End-to-end | flows work across services | API 4 of 4 (E1–E4); web console 3 runs in a row; mobile app 3 of 3 per flow | [`e2e/`](docs/m3/qa/e2e/results.md), [`web-e2e/`](docs/m3/qa/web-e2e/results.md), [`mobile-e2e/`](docs/m3/qa/mobile-e2e/results.md) |

## Architecture evaluation (M4)

A lightweight ATAM of the as-built system: utility tree ([`docs/diagrams/m4-utility-tree.mmd`](docs/diagrams/m4-utility-tree.mmd)), analysis of six top scenarios with the M3 numbers and F1–F4, 7 sensitivity points, 6 trade-offs, 8 risks, 8 non-risks, a prioritized debt list and a "user base ×10" evolution scenario. The report is in [`docs/Milestones/`](docs/Milestones/); the summary and debt list are in [`docs/project/architecture.md`](docs/project/architecture.md) §23.

## Architecture conformance

Every container and component of the views maps to a folder or module, and import-linter contracts, ESLint boundaries, a mobile layer check, separate database logins and contract tests stop the code from drifting away from the design. The table and the rules are in [`docs/m3/CONFORMANCE.md`](docs/m3/CONFORMANCE.md).

## Design changes since M2

| ADR | Change |
|---|---|
| [ADR-010](docs/adr/ADR-010-fr13-twilio-conference-bridge.md) | FR-13 call as a Twilio conference bridge. **Superseded** by ADR-011 |
| [ADR-011](docs/adr/ADR-011-fr13-inapp-webrtc-call.md) | FR-13 as an in-app WebRTC voice call; signalling over the existing emergency WebSockets |
| [ADR-012](docs/adr/ADR-012-zero-card-sms-maps-geocoding.md) | Free providers: SMS Gateway for Android (OTP), OpenFreeMap + MapLibre (maps), Nominatim (geocoding) |
| [ADR-013](docs/adr/ADR-013-laptop-hosted-environments.md) | No cloud VM: local and demo stacks on laptops, MinIO everywhere, optional Cloudflare Quick Tunnel |
| [ADR-014](docs/adr/ADR-014-national-id-digit-recognizer.md) | The National ID number is read by a digit classifier, not Tesseract (with amendment 1) |

Every change and its reason: the design-change log in [`docs/m3/progress_implementation.md`](docs/m3/progress_implementation.md#m3-design-change-log-feeds-the-m3-design-changes-section).

## Repository map

| Path | What is there |
|---|---|
| `compose.yaml`, `compose.override.yaml`, `compose.demo.yaml` | The stack; dev overrides (auto-loaded); demo providers |
| `Makefile` | Short commands for every script and test |
| `backend/` | uv workspace: `packages/common` (shared kernel), `identity`, `civic`, `emergency`, `worker`; `tests/` (integration, contract, security, e2e) |
| `frontend/mobile/` | Flutter app |
| `frontend/web/` | React console |
| `frontend/design-tokens/` | Design tokens and their generator |
| `infra/` | Nginx, PostgreSQL init, Redis, MinIO, seed data, scripts; `infra/secrets/` (generated, never committed) |
| `tests/` | Load tests (k6), QA 5.4 and 5.5 scripts, resilience, security, conformance |
| `docs/project/` | SAD, living architecture, project overview |
| `docs/adr/` | M3 architecture decisions |
| `docs/diagrams/` | All views (Mermaid and PlantUML) and their PNGs |
| `docs/api/` | Generated OpenAPI files |
| `docs/m3/` | Task prompts, reports, QA evidence, conformance |
| `docs/Milestones/` | Submitted milestone reports (M1 to M4 PDFs) |

## Demo day

- `make demo` starts the demo stack with live providers (SMS gateway phone, FCM push, WebRTC call, Nominatim).
- **A private `SEED_USER_PASSWORD` in `.env` is required.** The default is public in this repository, and the gateway answers everyone on the same network. `make demo` and the seed job refuse an empty or default value.
  - 8 characters or more, with a letter and a digit, and **no `$`** (Docker Compose would expand it).
  - Use the same value on the backup laptop. Share it in person, never in a chat or on a slide.
  - After changing it, run `make demo` again: the seed job stores it.
- The local test targets (`make security`, `e2e`, `resilience`, `probe-analytics`, the load tests) refuse to run on the demo stack. Do not request OTP codes for the seeded accounts: their numbers are placeholders, and with the SMS gateway on a code could reach a stranger.
- **After the demo,** set `STORAGE_PUBLIC_ENDPOINT` back to `http://localhost:9000` in `.env` before running any test target, then `make down` and `make up`.
- Keep `infra/secrets/` while the volumes exist: new database passwords do not match an old volume, and MinIO needs its KMS key to read the stored ID photos.
- **On a laptop that ran load tests, delete the local data first:** the load-test users keep the default password.

  ```bash
  docker compose down -v      # DELETES all local data
  make demo && make smoke
  ```

## Team and contributions

| Member | GitHub |
|---|---|
| Moaz Wael | [`Moaz-Waell`](https://github.com/Moaz-Waell) |
| Shahd Osama | [`shahd-soud`](https://github.com/shahd-soud) |
| Youstina Mamdouh | [`YoustinaM`](https://github.com/YoustinaM) |
| Zeyad Mohamed | [`zeyadx911`](https://github.com/zeyadx911) |
| David Atif | [`david-atef26`](https://github.com/david-atef26) |

Every member worked across backend, frontend and tests; Moaz and Shahd also carried the infrastructure and reviewed and merged every pull request. Each task has a prompt in `docs/m3/tasks/` and a report in `docs/m3/reports/`. To see who wrote what:

```bash
git shortlog -sne origin/main
```

## Known limits

- **One laptop hosts everything** (ADR-013): no cloud, no second machine, one copy of each service.
- **No TLS locally:** plain HTTP on port 8080; HTTPS only through the optional Cloudflare Quick Tunnel.
- **Zero-cost providers:** OTP SMS from one team phone (SMS Gateway for Android), public Nominatim (1 request per second), public OpenFreeMap tiles; any of them can be slow or down.
- **No iOS push:** FCM on Android only (Apple push needs a paid account).
- **Live user trials still to do:** QA 5.4 with first-time human users (M4 debt #3).
- Technical debt, prioritized in M4: [`docs/project/architecture.md`](docs/project/architecture.md) §23.1 (source lists §19.13, §20.10, §21.6, §22.11).
