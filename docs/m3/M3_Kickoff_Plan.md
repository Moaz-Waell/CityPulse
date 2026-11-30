# CityPulse — Milestone 3 Implementation Kickoff Plan

> **Repo path:** `docs/m3/M3_Kickoff_Plan.md` · Date: 29 Nov 2026 · Prepared by: Lead Architect (Claude Project) for Group 7SE2
> **Status:** **G0 passed 29 Nov 2026** (D-M3-1 amended, D-M3-2..8 approved — see `progress_implementation.md`). Next: Human Setup H-01..H-05 (`docs/m3/M3_Human_Setup_Guide.md`), then Phase 0 prompts.
> Companion files: `CLAUDE.md` · `docs/m3/progress_implementation.md` · `docs/templates/TASK_PROMPT_TEMPLATE.md` · `docs/templates/AGENT_REPORT_TEMPLATE.md` · `docs/design/DESIGN_SYSTEM.md` · `frontend/design-tokens/design-tokens.json` + `build_tokens.py`

**Time reality check:** 10 days to 9 Dec, and M4 (ATAM) is due the same day. Plan = 8 short phases, 5 parallel tasks per phase, one gate per phase. Phases 2 and 3 do not depend on each other, so if a phase finishes early the next one starts early.

---

## 1. Technical setup decisions (practical)

### 1.1 PostgreSQL + PostGIS and Redis — in code, not by hand

**Decision: everything is code.** Nobody creates tables, users, or buckets by clicking in a dashboard. A fresh clone + `docker compose up` must build the whole thing from zero, every time. That is also what the M3 rubric checks.

| What | Where it lives | When it runs |
|---|---|---|
| Databases `identity_db`, `citypulse_db`; logins `identity_svc`, `civic_svc`, `emergency_svc` (SELECT only), `emergency_archive`; schemas `civic`, `emergency`; extensions `postgis`, `pgcrypto`; default grants | `infra/postgres/init/00-dbs-roles.sh` + `01-extensions.sql` (mounted into `/docker-entrypoint-initdb.d/`) | Automatically, **only on the first start** of an empty `pgdata` volume |
| Tables, enums, indexes, partial uniques, materialized views | Alembic migrations, one chain per owner: `backend/packages/identity/migrations`, `…/civic/migrations`, `…/emergency/migrations` | One-shot compose jobs `migrate-identity`, `migrate-civic`, `migrate-emergency` on every `up` (they no-op when already at head) |
| Departments, 5 categories, test zones, crews, demo users | `infra/seed/seed_manifest.json` (fixed UUIDs) + `make seed` / one-shot `seed` job | Once after migrations; idempotent (upserts) |
| Redis settings (AOF `everysec`, password, `maxmemory-policy noeviction`) | `infra/redis/redis.conf` | Container start |
| Redis streams + consumer groups | Created by the worker at start-up (`XGROUP CREATE … MKSTREAM`, ignore `BUSYGROUP`) | Worker start |
| Buckets `kyc-private`, `media` (private), CORS for PUT from apps | `infra/minio/init.sh` in a one-shot `minio-init` job using `mc` | Every `up` (idempotent) |
| Keys (JWT RS256 pair, AES-256, HMAC, DB passwords) | `make keys` → `infra/secrets/` (gitignored) | Once per machine/environment |

**Rule for later schema changes:** new Alembic revision in your PR, created after rebasing on `dev`. CI fails if a package has two heads. Never edit a merged migration.

### 1.2 Shared data for 5 teammates — without breaking `docker compose up`

You asked for one online DB + Redis that all 5 people share. A shared database is a good idea for *integration and demos*, but a bad idea as the *only* database during feature work, because:

- **Migrations collide.** If Zeyad applies his branch's migration to the shared DB, everyone else's code (still on `dev`) breaks.
- **Redis Streams collide.** Every laptop runs a worker. Five workers in the same consumer group on a shared Redis will **steal each other's messages** — Shahd's half-finished worker would process Youstina's test report.
- **Managed free tiers don't match our pinned stack** (PostgreSQL 18 + PostGIS 3.6, Redis 8.10, two databases, four logins), and free projects pause when idle.

**Decision (D-M3-2): two environments, one compose file.**

| Environment | Who uses it | Data | How it runs |
|---|---|---|---|
| **Local** (default) | Every member while coding | Own copy, built from the **same seed manifest** → everyone starts with identical users, categories, zones, crews (same UUIDs) | `docker compose up` on the laptop |
| **Shared dev** ("dev-shared") | Everyone for integration testing; mobile/web members who don't want to run the backend; phase demos to the team | Real shared data that persists between days | Same `compose.yaml` + `compose.shared.yaml` on **one cloud VM** (Azure for Students, per SAD D8-1). Redeployed **only from the `dev` branch** (GitHub Action on push to `dev`, or `make deploy-shared` by Moaz until CI is ready). Migrations run there only from `dev`. |

How teammates use the shared env:
- **Apps:** point at it with config only — mobile `env/shared.json` (`API_BASE_URL=https://cp-dev.<ip>.sslip.io`), web `VITE_API_BASE=…`. No code change.
- **Look at the shared DB/Redis:** Postgres and Redis are **not** exposed to the internet. Each member gets an SSH key on the VM and opens a tunnel:
  `ssh -N -L 15432:localhost:5432 -L 16379:localhost:6379 cp@<vm-ip>` → connect DBeaver/pgAdmin to `localhost:15432`, RedisInsight to `localhost:16379`. (In `compose.shared.yaml` these ports are bound to the VM's `127.0.0.1` only.)
- **Copy shared data to your laptop:** `make pull-shared-db` (pg_dump over the tunnel → restore into local). Useful to reproduce a bug someone found on shared.
- **Never** point a laptop service or worker at the shared Redis/DB. Laptops consume only their own local Redis.

Final M3 demo: the same compose files on the demo VM (`compose.demo.yaml` adds HTTPS + Supabase Storage). The graders' path stays `git clone … && docker compose up` on any machine with Docker.

### 1.3 Docker — how it actually works for us

**What runs** (`compose.yaml`):

| Compose service | Image / build | Port inside | Published on laptop | Talks to |
|---|---|---|---|---|
| `gateway` | `nginx:1.30` + `infra/nginx/` + web build | 80 | **`8080` → 80** (only public entry point) | identity, civic, emergency (HTTP + WS) |
| `identity` | `backend/packages/identity/Dockerfile` | 8000 | none | postgres (`identity_db`), redis, Mapbox, storage signing |
| `civic` | `…/civic/Dockerfile` | 8000 | none | postgres (`civic` schema), redis |
| `emergency` | `…/emergency/Dockerfile` | 8000 | none | redis, postgres (read only), Twilio |
| `worker` | `…/worker/Dockerfile` (CV libs) | — | none | redis, postgres (one pool per module), minio, Twilio, FCM |
| `postgres` | `postgis/postgis:18-3.6` | 5432 | dev override only: `127.0.0.1:5432` | — |
| `redis` | `redis:8.10` | 6379 | dev override only: `127.0.0.1:6379` | — |
| `minio` | `minio/minio` | 9000 / 9001 | `9000` (S3 API for presigned uploads), `9001` (console) | — |
| `minio-init`, `migrate-identity`, `migrate-civic`, `migrate-emergency`, `seed` | one-shot jobs | — | — | exit 0 when done |

**How they find each other:** Docker gives every service a DNS name on the internal network. Code connects to `postgres:5432`, `redis:6379`, `minio:9000`, `http://civic:8000` — never `localhost`. All of this comes from env vars (`DATABASE_URL`, `REDIS_URL`, …), so the same image runs locally, on shared dev, and on the demo VM.

**Start order:** `postgres` and `redis` have health checks (`pg_isready`, `redis-cli ping`) → `migrate-*` jobs run with `depends_on: {postgres: {condition: service_healthy}}` → services start with `depends_on: {migrate-identity: {condition: service_completed_successfully}}` → `gateway` waits for services' `/healthz`. If anything dies, `restart: unless-stopped` brings it back.

**Networks:** `edge` (gateway only) and `backend` (everything) — same as the Deployment View (D8-3).

**The two "localhost" traps (read this, it will save you a day):**
1. **Presigned URLs.** A service signs an upload URL for MinIO. If it signs `http://minio:9000/...`, a phone cannot reach that host. So services sign with `STORAGE_PUBLIC_ENDPOINT` (default `http://localhost:9000`), and for Android we forward that port (below). Signing is offline, so the internal hostname is never needed for signing.
2. **Android emulator / phone → laptop.** Use `adb reverse tcp:8080 tcp:8080` and `adb reverse tcp:9000 tcp:9000`. Then the app uses `http://localhost:8080` for the API and `http://localhost:9000` for uploads — **the same config works on the emulator and on a USB phone.** (Re-run after every emulator restart; `make android-ports` does both.)

**Dev comfort:** `compose.override.yaml` (auto-loaded locally) bind-mounts `backend/packages/*/src` and runs `uvicorn --reload`, so code changes apply without rebuilding. The web console in dev runs on Vite (`npm run dev`, port 5173) and proxies `/api` and `/ws` to `localhost:8080`; in the final stack the gateway serves the built console.

**Daily commands** (Makefile wrappers):
| Command | Does |
|---|---|
| `make keys` | Generate secrets into `infra/secrets/` (first time only) |
| `make up` / `docker compose up -d --build` | Build + start everything |
| `make ps` / `make logs s=civic` | Status / follow one service's logs |
| `make smoke` | Health of all services + one real request each |
| `make seed` | Re-apply seed data |
| `make reset` | `docker compose down -v` (deletes local data!) + up + seed |
| `make openapi` | Export `docs/api/openapi-*.json` |
| `make android-ports` | Both `adb reverse` rules |

**What we set up now vs later**

| Now (Phase 0–1) | During feature phases | End (Phase 7) |
|---|---|---|
| All containers present (services start as skeletons with `/healthz`), networks, volumes, health checks, init SQL, MinIO buckets, secrets scripts, Nginx routing + WS upgrade + problem+json error pages, migrations for **all** tables, seed, CI | Real endpoints, consumers and timers inside the existing containers; only env vars added to compose | `compose.demo.yaml` (HTTPS, Supabase Storage, Docker secrets), clean-clone test, load tests |

**Machine requirements:** Docker Desktop with **≥ 6 GB RAM, 4 CPUs** (WSL2 backend on Windows). Running the full stack *and* an Android emulator needs ~12 GB system RAM; if your laptop struggles, run only the frontend and point it at shared dev. Windows users: keep `.gitattributes` (`*.sh text eol=lf`) — CRLF line endings break shell scripts inside Linux containers.

### 1.4 Twilio — verified constraints and our plan

Checked against Twilio's current docs (29 Nov 2026):

| Constraint (trial account) | Effect on CityPulse |
|---|---|
| Trial expires after **30 days**; free units ≈ **100 SMS** and **75 voice minutes** | Enough for demos only, not for daily dev. Create it on 30 Nov → valid through the 9 Dec defense |
| Can only text/call **verified numbers**; **max 5 verified recipients per account**, shared across SMS + Voice | Exactly our 5 phones. One shared account (Moaz), all 5 numbers verified. Separate accounts per member are not needed |
| SMS and voice **restricted to the sign-up country**; calls only within your country | Sign up with an **Egyptian** number |
| **`<Dial><Number>` is blocked** on trial (replaced by a "not available" message). `<Dial><Conference>` works, but the room name is forced to the account SID; 10-min call limit; caller ID must be verified; max 5 concurrent calls | **The FR-13 "ring dispatcher, then bridge to citizen" design must use a Conference**, not Dial-Number (see below) |
| Test credentials never deliver messages and **do not trigger status callbacks**; only magic numbers work as `From` (e.g., `+15005550006`) | Use test credentials in automated tests only |
| Egyptian operators filter SMS from **unregistered alphanumeric sender IDs**; registration needs company documents | Live OTP delivery to Egyptian phones may be unreliable — not something students can fix |

**Plan (no teammate is ever blocked by Twilio):**
1. **Provider switches** (`CLAUDE.md` §9): `SMS_PROVIDER=console` and `VOICE_PROVIDER=fake` are the defaults for all 5 laptops and CI. The console SMS sender prints the OTP in the worker log (D8-7); the fake voice provider emits `CALL_STATUS` events on timers. Nobody needs Twilio to build or test any flow.
2. **FR-13 implementation = two-leg conference bridge (ADR-010, D-M3-4).** `POST /api/emergency/{id}/call` → Emergency service creates call leg A to the dispatcher's line and leg B to the citizen (`reporter_phone` from Redis), both with inline TwiML `<Dial><Conference>cp-{call_id}</Conference></Dial>`. Works on trial (one bridged call at a time, ≤ 10 min) and unchanged after an upgrade. Citizen's number still never reaches the console. Architecture impact: Emergency "Call (Twilio)" controller and Figure 8 note only; no container/interface change.
3. **Status callbacks** need a public HTTPS URL: shared/demo VM has one; locally run `cloudflared tunnel --url http://localhost:8080` and set `PUBLIC_BASE_URL`. Callbacks are signature-validated.
4. **Live Twilio only in shared dev + demo**, with the 100 SMS / 75 min budget reserved for gate demos and the final defense.
5. **If live delivery fails in Egypt** (filtering, country limits): (a) demo OTP with `SMS_PROVIDER=console` and show the worker log on screen, plus the Twilio test-credential contract test as evidence that the integration code is correct; (b) demo FR-13 with the fake provider live and a recorded video of a successful real call taken earlier; (c) if the team agrees to spend ~$20, upgrading removes the verified-number and Dial restrictions (code unchanged).

Sources: twilio.com/docs/usage/trials · twilio.com/docs/usage/trials/try-out-voice · twilio.com/docs/iam/test-credentials · twilio.com/en-us/guidelines/eg/sms

### 1.5 Other accounts (H-02, Moaz)
- **Mapbox:** one account; three public tokens — `citypulse-web` (URL-restricted), `citypulse-mobile`, and `citypulse-geocoding-server` (server only, used by identity for reverse geocoding; no `sk.` token needed). `GEOCODER_PROVIDER=fake` works without it.
- **Firebase:** one project, Android app `com.group7se2.citypulse`; `google-services.json` and the FCM service-account JSON shared privately (never committed). `PUSH_PROVIDER=log` works without it.
- **Secrets sharing:** a shared password-manager vault (e.g., Bitwarden free organisation) — not WhatsApp or the repo.

---

## 2. Repository & Clean Architecture structure

### 2.1 Full repository tree
```
CityPulse/
├── CLAUDE.md                     # agent rules (source of truth)
├── AGENTS.md                     # identical copy for Cursor / Antigravity (make sync-agent-docs)
├── README.md                     # architecture summary, setup, demo credentials (P7-05)
├── compose.yaml                  # full stack — the one command
├── compose.override.yaml         # dev: hot reload, 127.0.0.1 debug ports
├── compose.shared.yaml           # shared dev VM
├── compose.demo.yaml             # demo VM: HTTPS, Supabase Storage, Docker secrets
├── Makefile · .env.example · .gitignore · .gitattributes · .editorconfig
├── .cursor/rules/00-citypulse.mdc   # "Follow CLAUDE.md" (alwaysApply)
├── .claude/ · .agents/              # project-scope skills (committed), settings.json
├── .github/
│   ├── workflows/ backend.yml · web.yml · mobile.yml · tokens.yml · deploy-shared.yml
│   ├── pull_request_template.md · CODEOWNERS
├── backend/
│   ├── pyproject.toml            # uv workspace root (members = packages/*), ruff, mypy, pytest
│   ├── uv.lock · .importlinter
│   ├── packages/
│   │   ├── common/src/citypulse_common/
│   │   │   ├── problems.py  errors.py  settings.py  logging.py (JSON + PII redaction)  health.py
│   │   │   ├── auth/ jwt_verifier.py  jwks_cache.py  roles.py  fastapi_deps.py
│   │   │   ├── streams/ envelope.py  producer.py
│   │   │   ├── idempotency.py  presign.py  time.py
│   │   ├── identity/
│   │   │   ├── Dockerfile · alembic.ini · migrations/{env.py, versions/}
│   │   │   ├── src/identity/
│   │   │   │   ├── main.py  config.py  cli.py (create-staff, seed-users)
│   │   │   │   ├── api/ router.py  auth_guard.py  schemas/  controllers/{onboarding,address,session,profile}.py
│   │   │   │   ├── domain/ models.py  ports.py  token_issuer.py  otp_policy.py  kyc.py  services/
│   │   │   │   └── adapters/ identity_repository.py  tables.py  geocoding_client.py  fake_geocoder.py  job_publisher.py  storage_signer.py
│   │   │   └── tests/{unit,api}/
│   │   ├── civic/
│   │   │   ├── … same shape …
│   │   │   ├── src/civic/api/controllers/{intake,workflow,feedback,admin_analytics,media}.py
│   │   │   ├── src/civic/domain/{ticket_state_machine,geo_rules,ports,models}.py  services/
│   │   │   └── src/civic/adapters/{civic_repository,tables,event_publisher,category_cache,storage_signer}.py
│   │   ├── emergency/
│   │   │   ├── src/emergency/api/controllers/{sos_intake,lifecycle,call}.py  ws/{live_tracking,dispatcher_feed}.py
│   │   │   ├── src/emergency/domain/{emergency_state_machine,models,ports}.py  services/
│   │   │   └── src/emergency/adapters/{realtime_gateway,history_reader,twilio_voice,fake_voice,storage_signer}.py
│   │   └── worker/
│   │       ├── Dockerfile            # tesseract-ocr(+ara), OpenCV, dlib/face_recognition
│   │       └── src/worker/
│   │           ├── main.py
│   │           ├── runtime/ consumer.py (XREADGROUP loop, retries, XAUTOCLAIM, DLQ)  scheduler.py  pools.py
│   │           ├── civic/ intake_consumer.py  timers.py (CLOSED_AUTO 72 h, MV refresh 5 min)
│   │           ├── identity/ kyc_consumer.py  notify_consumer.py  crypto_vault.py  ocr.py  face_match.py
│   │           │            sms/{console,twilio}.py  push/{log,fcm}.py
│   │           └── emergency/ archive_consumer.py  purge_timer.py (90-day phone purge)
│   └── tests/integration/        # API → stream → worker → DB with testcontainers
├── frontend/
│   ├── design-tokens/ design-tokens.json · build_tokens.py
│   ├── mobile/                   # §2.2
│   └── web/                      # §2.3
├── infra/
│   ├── nginx/ nginx.conf · conf.d/citypulse.conf · errors/*.json (problem+json) · snippets/
│   ├── postgres/init/ 00-dbs-roles.sh · 01-extensions.sql
│   ├── redis/redis.conf · minio/init.sh
│   ├── seed/ seed_manifest.json · zones.geojson · sample-images/ (synthetic ID cards for OCR tests)
│   ├── scripts/ gen-keys.sh · gen-keys.ps1 · pull-shared-db.sh · tunnel.sh
│   └── secrets/ .gitkeep · README.md      # generated, gitignored
├── tests/load/ qa-5-1-sos.js · qa-5-2-civic-spike.js · lib/
└── docs/
    ├── Milestones/ (M1 PDF, M2 PDF)
    ├── project/ architecture.md · project_overview.md · progress.md · milestones_requirements.md · SAD.md
    ├── design/ DESIGN_SYSTEM.md
    ├── diagrams/ *.mmd · *.puml · png/
    ├── reference/ CityPulse-Context-(C4level1)-Diagram.drawio.xml
    ├── api/ openapi-identity.json · openapi-civic.json · openapi-emergency.json   (generated)
    ├── adr/ ADR-010-*.md …                  # M3 design changes
    ├── m3/ M3_Kickoff_Plan.md · progress_implementation.md · tasks/ · reports/ · qa/ (results, graphs)
    └── templates/ TASK_PROMPT_TEMPLATE.md · AGENT_REPORT_TEMPLATE.md
```
Your current `docs/Milestones/` folder stays. Delete the `empty.txt` placeholders in P0.

### 2.2 Mobile — **one unified Flutter app** (decision)

**Recommendation: 1 app, UI switched by the JWT `role`.** Reasons:
1. **It is what the SAD says.** C4 Level 2 has one container, "Mobile App (Citizen & Field Crew)". Two apps would be an architecture change → new ADR + updates to Figures 4 and 12, Tables 2.3/3.2.
2. **~70 % of the code is shared:** login/session, API client, problem+json handling, map, camera, image compression, presigned upload, push, design system.
3. **The two hardest device features are needed by both roles:** in-app camera with GPS stamp (citizen dispute photo, crew completion photo) and location services.
4. **One build, one emulator, one APK** for the demo; one CI pipeline.
5. **Security is not weaker:** the server enforces roles on every endpoint; the app's role switch is only UX.

Routing guard (`go_router` redirect): no session → `/login` · `WORKER` → `/crew/*` · `CITIZEN` with `kyc_status ≠ VERIFIED` → `/onboarding/*`, **but `/sos` is always allowed** (D6-3) · `DISPATCHER`/`MANAGER` → "Please use the web console" screen.

```
frontend/mobile/
├── pubspec.yaml · analysis_options.yaml (strict) · l10n.yaml
├── env/ local.json · shared.json · demo.json        # --dart-define-from-file (no secrets except public Mapbox token)
├── assets/ fonts/ (IBM Plex Sans, Sans Arabic, Mono) · images/ · overlays/ (ID frame, selfie oval)
├── tool/ check_layers.sh                           # fails if domain/ imports flutter, dio, riverpod
├── lib/
│   ├── main.dart                                   # bootstrap: env, Firebase, ProviderScope
│   ├── app/
│   │   ├── app.dart                                # MaterialApp.router + CpTheme light/dark
│   │   ├── router/ app_router.dart · role_guard.dart · routes.dart
│   │   └── env/ env.dart
│   ├── core/
│   │   ├── design_system/ tokens.g.dart (generated) · cp_theme.dart · cp_status_colors.dart
│   │   │                  components/ cp_button.dart · cp_sos_bar.dart · cp_panic_button.dart · cp_status_badge.dart
│   │   │                              cp_branch_tile.dart · cp_photo_capture_tile.dart · cp_map_pin.dart
│   │   │                              cp_address_pin_picker.dart · cp_guided_camera_overlay.dart · cp_rating_stars.dart
│   │   │                              cp_before_after.dart · cp_receipt_tracker.dart · cp_empty_state.dart
│   │   ├── network/ dio_client.dart · auth_interceptor.dart · problem_details.dart · api_exception.dart · idempotency_key.dart
│   │   ├── auth/ session_store.dart (secure storage) · jwt_claims.dart · session_controller.dart
│   │   ├── realtime/ ws_client.dart (first-frame auth, backoff, ack)
│   │   ├── location/ location_service.dart · foreground_tracker.dart · mock_location_guard.dart
│   │   ├── media/ image_compressor.dart · presigned_uploader.dart · in_app_camera.dart
│   │   ├── notifications/ fcm_service.dart · deep_links.dart
│   │   ├── l10n/ app_en.arb · app_ar.arb
│   │   └── utils/ result.dart · clock.dart · logger.dart
│   └── features/
│       ├── auth/             data/ domain/ presentation/
│       ├── onboarding/       (sign-up, OTP, address pin, ID scan, selfie, KYC status)
│       ├── civic_report/     (category, photos, pin, nearby/upvote, submit + receipt)
│       ├── my_tickets/       (list, detail, confirm + rate, dispute)
│       ├── sos/              (panic, branch, sub-type, live tracking, audio, direct-dial fallback)
│       ├── crew_work_orders/ (list by distance, detail, status, completion camera)
│       ├── notifications/    (inbox)
│       └── profile/
│           # every feature:
│           # data/        dtos/ (freezed + json_serializable) · datasources/ (remote via dio) · repositories/ (impl)
│           # domain/      entities/ · repositories/ (abstract) · usecases/        ← pure Dart
│           # presentation/ controllers/ (Riverpod notifiers) · screens/ · widgets/
├── test/                    # mirrors lib/: unit (domain, controllers), widget, golden (Cp components)
└── integration_test/        # onboarding_flow · civic_report_flow · sos_flow
```
Key packages (versions pinned in P0-05 after checking pub.dev for Flutter 3.50 compatibility): `flutter_riverpod` + `riverpod_generator`, `go_router`, `dio`, `freezed` + `json_serializable`, `flutter_secure_storage`, `geolocator`, `camera`, `flutter_image_compress`, `flutter_map` + `latlong2` (Mapbox tiles), `web_socket_channel`, `firebase_messaging`, `google_mlkit_face_detection` (blink liveness on-device), `flutter_foreground_task` (SOS tracking), `record` (10 s audio), `permission_handler`, `url_launcher` (direct-dial), `phosphor_flutter`, `intl`.

### 2.3 Web — React console (Dispatcher + Manager)
```
frontend/web/
├── package.json · vite.config.ts (proxy /api, /ws → :8080) · tsconfig.json (strict) · eslint.config.js (boundaries) · .env.example
├── public/fonts/
└── src/
    ├── main.tsx
    ├── app/        App.tsx · providers.tsx (QueryClient, theme, session) · router.tsx (role-guarded) · layouts/ConsoleLayout.tsx
    ├── pages/      DispatcherConsolePage · CivicMapPage · TriagePage · DisputesPage · AnalyticsPage · AdminPage · LoginPage
    ├── features/
    │   ├── auth-login/
    │   ├── emergency-live/    LiveMap · AlertQueue · AlertDrawer · LifecycleActions · CallButton · store.ts (Zustand, seq-aware)
    │   ├── civic-map/         TicketMap · TicketTable · TicketDetail
    │   ├── civic-triage/      TriagePanel · AssignCrewDialog
    │   ├── disputes-review/
    │   ├── analytics/         HeatmapLayer · ResponseTimesChart · CrewRatingsTable · KpiRow
    │   └── admin-config/      Departments · Categories · Zones (polygon draw) · Crews · Members
    │       # each feature: api/ (TanStack Query hooks) · model/ (types, mappers, hooks) · ui/ · index.ts (public API only)
    ├── entities/   ticket.ts · emergency.ts · workOrder.ts · crew.ts · rating.ts   # domain types + pure helpers (state labels, transitions)
    └── shared/
        ├── design-system/ tokens.css (generated) · theme.ts · components/ (Button, StatusBadge, PriorityChip, BranchTag,
        │                  DataTable, Drawer, Dialog, Toast, KpiTile, EmptyState, Skeleton, MapContainer)
        ├── api/        http.ts (fetch + refresh) · problem.ts · generated/ (openapi-typescript output) · queryKeys.ts
        ├── realtime/   consoleSocket.ts (first-frame auth, reconnect, seq ordering)
        ├── auth/       session.ts · RequireRole.tsx
        ├── map/        mapbox.ts · layers.ts
        └── lib/        format.ts · geo.ts · logger.ts
```
Import direction enforced by `eslint-plugin-boundaries`: `app → pages → features → entities → shared`; features never import each other.

---

## 3. Flutter + Android emulator checklist (do this before any app code)

Run in a terminal (PowerShell on Windows, Terminal on macOS/Linux). Post the output of steps 1, 4 and 9 in the team chat (H-04).

**1. Check versions**
```bash
flutter --version            # expect Flutter 3.50.x • channel stable • Dart 3.14.x
dart --version
flutter channel              # must show * stable
flutter upgrade              # if below 3.50
```
**2. Full health check**
```bash
flutter doctor -v
```
Every line should be ✓ for: Flutter, Android toolchain, Android Studio, Connected device (after step 6), and (macOS only) Xcode. Fix anything with ✗ before continuing.

**3. Android SDK pieces** — Android Studio → *Settings → Languages & Frameworks → Android SDK*:
- *SDK Platforms:* the latest stable Android API level shown (and the one `flutter doctor` asks for)
- *SDK Tools:* Android SDK Build-Tools, **Android SDK Command-line Tools (latest)**, Android Emulator, Android SDK Platform-Tools
Then:
```bash
flutter doctor --android-licenses     # accept all
```
If doctor says the JDK is wrong: `flutter config --jdk-dir "<Android Studio>/jbr"`.

**4. Hardware acceleration**
```bash
# Windows / Linux
emulator -accel-check        # (from <sdk>/emulator) must say acceleration is usable (WHPX / KVM)
```
Windows: enable *Windows Hypervisor Platform* in "Turn Windows features on or off". Apple Silicon: use **arm64** system images.

**5. Create an emulator** (Android Studio → Device Manager → *Create device*): **Pixel 8**, latest stable API, **Google Play** image (needed for FCM + ML Kit), RAM 4 GB, internal storage 8 GB, *Camera back: VirtualScene*, *Camera front: Emulated* (or Webcam0 for real selfie testing). Name it `citypulse_pixel`. CLI alternative:
```bash
flutter emulators                         # list
flutter emulators --create --name citypulse_pixel
```
**6. Launch and list devices**
```bash
flutter emulators --launch citypulse_pixel
adb devices                               # expect: emulator-5554   device
flutter devices                           # emulator must appear
```
**7. Smoke-test with a throwaway app (outside the repo)**
```bash
cd ~ && flutter create cp_smoke && cd cp_smoke
flutter run -d emulator-5554              # counter app opens; press r = hot reload, q = quit
```
**8. Test the device features we depend on**
- **GPS:** emulator *⋯ → Location* → set a Cairo point, or `adb emu geo fix 31.2357 30.0444` (longitude first). For SOS "moving" tests: *Location → Routes* → load a GPX file and press play.
- **Camera:** open the Camera app on the emulator — back camera shows the virtual room.
- **Network to your laptop stack:** after the backend runs (`docker compose up`):
  ```bash
  adb reverse tcp:8080 tcp:8080 && adb reverse tcp:9000 tcp:9000
  adb shell "curl -s http://localhost:8080/api/identity/openapi.json | head -c 80"
  ```
**9. Physical phone (optional, best for camera/GPS/push):** enable *Developer options → USB debugging*, connect, accept the RSA prompt, `adb devices`, then the same `adb reverse` commands.

**10. iOS:** only possible on a Mac with Xcode. Android is the primary demo target; if any member has a Mac, P7-05 adds an iOS build check (Constraint 4).

Then delete `cp_smoke`. The real app is created by **P0-05** inside `frontend/mobile/`.

---

## 4. Agent skills & the unified Design System

### 4.1 Skills and MCP servers (install once, **project scope**, commit them — H-05)
Use the open `skills` CLI so the same skill files work in Claude Code, Cursor and Antigravity:
```bash
npx skills find <keyword>            # what "/find-skills" does: search skills.sh, e.g. npx skills find flutter
npx skills add <owner/repo> --skill <name> -a claude-code -a cursor -a antigravity
```
| Purpose | What to install / enable | Used in |
|---|---|---|
| **Up-to-date library docs** (most important — our versions are newer than model training) | **Context7 MCP** (`upstash/context7`) in all three tools | Every task ("use context7" for FastAPI 0.163, Flutter 3.50, React 19.3) |
| Flutter/Dart tooling | **Dart & Flutter MCP server** (`dart mcp-server`, ships with the Dart SDK) — analyze, run tests, pub search, hot reload | Mobile tasks |
| Distinctive UI, not generic AI look | `anthropics/skills` → **frontend-design** | Web + mobile UI tasks |
| Web UI quality & accessibility | `vercel-labs/agent-skills` → **web-design-guidelines**, **vercel-react-best-practices** (ignore Next.js-only rules) | Web tasks |
| Engineering discipline | `obra/superpowers` → **test-driven-development**, **systematic-debugging**, **verification-before-completion** | All tasks |
| Postgres/PostGIS quality | `supabase/agent-skills` → **supabase-postgres-best-practices** (indexing/query rules apply to any Postgres) | P1-01, P1-02, P3-02, P6-01 |
| Browser testing | **Playwright MCP** (`@playwright/mcp`) | P4-04, P5-05, P6-02, P7-04 |
| Flutter-specific patterns | Run `npx skills find flutter` and `npx skills find riverpod`; pick the most-installed skill that targets Riverpod + go_router + clean architecture; Zeyad lists the chosen one in H-05 | Mobile tasks |
| **Not for code** | `humanizer` — only for final M3/M4 PDF text (project rule) | Report writing |

Also: every Task Prompt names which skills to load. Agents must not install new skills or MCP servers on their own.

### 4.2 Design System
Full spec: **`docs/design/DESIGN_SYSTEM.md`**; tokens: **`frontend/design-tokens/design-tokens.json`**; generator `build_tokens.py` writes `tokens.css` (web) and `tokens.g.dart` (mobile) — both already generated and attached, so P0-04 and P0-05 can start in parallel. Headlines:
- **Civic Blue `#1D4F94`** = primary for everything civic. **Emergency Red `#B42318`** = SOS, live alerts, P1 and destructive confirms only. Disputes are **orange**, not red.
- **IBM Plex Sans / Sans Arabic / Mono**, 4-pt spacing, hairline borders, Phosphor icons.
- **Dispatcher console = dark by default**, everything else light (toggle available).
- One status vocabulary (icon + label + colour) for all 12 ticket states, 7 emergency states, receipts, priorities and branches — identical on mobile and web.
- All pairs pass WCAG AA in both modes (checked).
- Explicit anti-"AI-look" rules (no gradients/glass/emoji icons/hero cards).

---

## 5. GitHub workflow & branching

### 5.1 Branches
```
main ──────────●────────────●──────────── ● m3-submission (tag)
                \  (merge commit per phase, tag m3-phase-N)
dev  ───●───●───●───●───●───●───●───●───●
         \     /     \     /
feat/P2-01-onboarding-api   feat/P2-04-onboarding-account-address   …
```
| Branch | Rule |
|---|---|
| `main` | Protected. Only receives `dev` at each passed gate (merge commit + tag `m3-phase-N`). Graders see this. |
| `dev` | Protected integration branch. PR required, **1 approving review from Moaz or Shahd** (CODEOWNERS, D-M3-1), **CI green**, branch up to date. Auto-deploys to shared dev. |
| `feat/<TASK_ID>-<slug>` | One branch per task, from latest `origin/dev`, one owner. Deleted after merge. |
| `fix/<TASK_ID>-<slug>` | Fixes requested by architect review or found later. |
| `docs/<slug>` | Docs-only changes by the orchestrator (tracker updates, ADRs). |

### 5.2 Merge rules (D-M3-6)
- Feature → `dev`: **Squash and merge.** One clean commit per task on `dev`, titled `feat(scope): <title> [P2-01]`, credited to the PR author (the member). The PR keeps the detailed agent commits for review.
- `dev` → `main`: **merge commit** at each gate, so `main` shows the phase history.
- **Contribution evidence:** GitHub only credits commits whose email matches a verified email on the member's GitHub account. Each member runs `git config user.name` / `git config user.email` and checks it before the first commit (H-04).

### 5.3 Commits
Conventional Commits + task id: `type(scope): imperative summary [TASK_ID]`
Types `feat fix test refactor docs chore build ci perf` · Scopes `identity civic emergency worker common gateway infra db mobile web tokens docs load`.
Agents may add a `Co-Authored-By:` trailer; the author must be the member.

### 5.4 Avoiding merge conflicts (5 parallel tasks per phase)
1. **Scope fences:** every Task Prompt lists the exact files it owns and the files it must not touch.
2. **Front-load shared files:** P0 adds known dependencies (`pyproject`, `pubspec.yaml`, `package.json`) and all compose services; P1 creates **all** tables. Later tasks rarely touch these.
3. **Registration points are one line each:** routers are included in `main.py`, Flutter routes in `routes.dart`, web routes in `router.tsx` — conflicts there are trivial and resolved by the second PR.
4. **Lockfiles:** on conflict, take `dev`'s version and re-run `uv lock` / `flutter pub get` / `npm install`.
5. **Migrations:** after P1, at most one new revision per PR, generated after rebasing on `dev`; CI blocks multiple heads.
6. **Rebase daily:** `git fetch origin && git rebase origin/dev` every morning and before opening a PR.
7. **Tracker and reports:** agents never edit `progress_implementation.md`; each writes its own `reports/<TASK_ID>_REPORT.md` (unique file → no conflicts).
8. **Merge order inside a phase:** backend/DB tasks first, then worker, then clients (clients can code against the SAD contract meanwhile).

### 5.5 CI (GitHub Actions, built in P0)
| Workflow | Runs on change in | Checks |
|---|---|---|
| `backend.yml` | `backend/**` | ruff, format, mypy, `lint-imports`, `alembic heads` (one per package), pytest (unit + api), integration tests with service containers, OpenAPI export up to date |
| `web.yml` | `frontend/web/**` | eslint (boundaries), typecheck, vitest, build |
| `mobile.yml` | `frontend/mobile/**` | `flutter analyze`, format, `flutter test`, layer check, debug APK build |
| `tokens.yml` | `frontend/design-tokens/**` | `build_tokens.py --check` (generated files not stale) |
| `deploy-shared.yml` | push to `dev` | SSH to VM → `git pull && docker compose -f compose.yaml -f compose.shared.yaml up -d --build` |
| (all) | — | `AGENTS.md` identical to `CLAUDE.md` |

### 5.6 The loop for every task
1. Architect issues prompt → member saves `docs/m3/tasks/<ID>.md`, creates branch, runs agent.
2. Agent implements, verifies, writes `docs/m3/reports/<ID>_REPORT.md`.
3. Member reviews the diff themselves, runs the app, opens PR to `dev` (template links prompt + report).
4. Member pastes the report + PR link here → architect verifies against acceptance criteria → ✅ or "changes requested" with a fix prompt.
5. Moaz or Shahd approves the PR → squash merge → Moaz updates the tracker on `dev`.

---

## 6. Master files (attached with this plan)
| File | Put it at |
|---|---|
| `CLAUDE.md` (replaces the old project-instructions CLAUDE.md in the repo) | repo root (+ copy as `AGENTS.md`) |
| `progress_implementation.md` | `docs/m3/` |
| `TASK_PROMPT_TEMPLATE.md`, `AGENT_REPORT_TEMPLATE.md` | `docs/templates/` |
| `DESIGN_SYSTEM.md` | `docs/design/` |
| `design-tokens.json`, `build_tokens.py` | `frontend/design-tokens/` |
| `tokens.css` (generated) | `frontend/web/src/shared/design-system/` |
| `tokens.g.dart` (generated) | `frontend/mobile/lib/core/design_system/` |
| `M3_Kickoff_Plan.md` (this file) | `docs/m3/` |

---

## 7. Phased implementation roadmap

### 7.1 Dependency graph
```mermaid
flowchart LR
  G0([G0 plan confirmed]) --> P0[Phase 0<br/>Foundations & env<br/>29–30 Nov]
  P0 --> P1[Phase 1<br/>Platform core<br/>DB · auth · gateway · worker runtime<br/>1 Dec]
  P1 --> P2[Phase 2<br/>Identity & e-KYC<br/>FR-01, 02<br/>2 Dec]
  P1 --> P3[Phase 3<br/>Civic intake & 30 m dedup<br/>FR-03, 04, 05<br/>3 Dec]
  P1 --> P4[Phase 4<br/>SOS · live tracking · call<br/>FR-06, 07, 08, 13<br/>4–5 Dec]
  P3 --> P5[Phase 5<br/>Repair, proof, feedback<br/>FR-09..12<br/>5–6 Dec]
  P2 -.->|citizen push tokens| P5
  P5 --> P6[Phase 6<br/>Admin, analytics, hardening<br/>FR-14 · QA 5.3/5.5<br/>7 Dec]
  P4 --> P6
  P6 --> P7[Phase 7<br/>QA evidence · deploy · docs<br/>8 Dec]
  P7 --> S([Submit M3 + M4<br/>9 Dec])
```
Phases 2, 3 and 4 depend only on Phase 1. We still run them one after another (so each gets the whole team and a clean review), but **if a phase finishes early, the next prompts are released immediately**. Calendar slack: 9 Dec morning.

### 7.2 Phase summary
| Phase | Goal (gate demo) | Moaz | Shahd | Youstina | Zeyad | David |
|---|---|---|---|---|---|---|
| **0** Foundations | `docker compose up` all healthy; app shells run | Compose + infra **(infra)** | Backend skeleton, common, import-linter, CI **(backend)** | CV spike, worker image **(worker)** | React scaffold + tokens **(web)** | Flutter scaffold + tokens **(mobile)** |
| **1** Platform core | Login on mobile + web; worker consumes test stream | Gateway + worker runtime + test harness **(gateway/worker/tests)** | Migrations identity + emergency **(DB)** | Migrations civic + seed **(DB)** | Session/JWT + web login **(backend+web)** | Mobile core: network, session, guard **(mobile)** |
| **2** e-KYC | Full sign-up → VERIFIED | KYC endpoints + OCR/face worker **(backend+worker)** | OTP, sign-up, address, profile **(backend)** | Notify worker: SMS/push **(worker)** | ID scan + selfie + upload **(mobile)** | Sign-up, OTP, address pin **(mobile)** |
| **3** Civic intake | Report → dedup → upvote | Civic map console **(web)** | Intake worker + integration test **(worker+tests)** | Intake & media API **(backend)** | QA 5.2 k6 + dedup tests **(tests)** | Report flow **(mobile)** |
| **4** Emergency | SOS → live map → call → archive | SOS + lifecycle API **(backend)** | Archive worker + Twilio call **(worker+backend)** | SOS flow + GPS stream **(mobile)** | WebSockets track + console **(backend)** | Dispatcher console **(web)** |
| **5** Repair loop | Assign → fix → photo → confirm/dispute | Crew app **(mobile)** | Citizen feedback **(mobile)** | Feedback API + timers **(backend+worker)** | Workflow API **(backend)** | Triage + disputes UI **(web)** |
| **6** Analytics & hardening | Heatmap + admin; contract/security tests | Contract + security tests **(tests)** | Integration + resilience **(tests+worker)** | Admin config UI **(web)** | Analytics dashboard **(web)** | Admin + analytics API **(backend)** |
| **7** Evidence & release | QA results, README, deploy, tag | QA 5.1 k6 + demo deploy **(tests+infra)** | QA 5.2 run + fault injection **(tests)** | QA 5.5 + 5.4 **(tests)** | Web E2E + demo script **(tests)** | Mobile E2E + docs **(tests+docs)** |

Moaz and Shahd carry the heavier infrastructure (compose, gateway, worker runtime, migrations, archive/CV/Twilio work). Every member has backend, frontend and testing work (see the layer-coverage table in the tracker). Full task list with branches: `docs/m3/progress_implementation.md`.

### 7.3 M3 rubric coverage
| Rubric item | Where it is produced |
|---|---|
| ≥ 3 end-to-end use cases (we do all 14 FRs) | Phases 2–6 |
| Real boundaries + communication | Gateway + 3 services + worker + streams/WS from Phase 0–1 |
| ≥ 2 tactics (we implement the 17 in SAD Table 2.4) | e.g., queue-based load levelling, idempotency, presigned URLs, circuit breaker, DLQ, separate realtime path |
| One-command run | `docker compose up` (P0-01, verified on clean clone in P7-01) |
| QA evidence ≥ 2 scenarios (we target 5) | P3-05/P7-02 (5.2), P7-01 (5.1), P6-04 (5.3), P7-03 (5.4, 5.5) |
| Conformance table + erosion prevention | import-linter, eslint boundaries, Flutter layer check (P0) + table (P7-05) |
| Design changes as ADRs | ADR-010 (conference bridge) + any new ones (P7-05) |
| Unit tests + ≥ 1 integration test | Every task + P3-02, P6-05 |
| README, demo credentials, commits from all 5 | P7-05 + squash-merge attribution |

### 7.4 After code freeze (architect work in this Project)
- 5–8 Dec (in parallel): M4 ATAM draft (utility tree, sensitivity/trade-off points, risks/non-risks, tech debt, evolution scenario) using real numbers from Phase 7.
- 8 Dec: M3 PDF text (prototype summary, QA evidence, conformance table, design changes) — humanized per project rule.

---

## 8. Decisions to confirm before Phase 0 prompts (Gate G0)
| ID | Proposal | Your answer |
|---|---|---|
| D-M3-1 | Steward mapping in the tracker (adjust to your M2 contribution table if it differs) | |
| D-M3-2 | Local stack by default + one shared dev VM deployed from `dev` (no laptop ever connects its services to shared DB/Redis) | |
| D-M3-3 | Staff accounts (dispatcher, manager, crew) created by seed + identity admin CLI; no staff sign-up endpoint | |
| D-M3-4 | FR-13 via two-leg Twilio Conference (ADR-010) | |
| D-M3-5 | Mapbox for tiles (both clients) + reverse geocoding | |
| D-M3-6 | Squash-merge to `dev`, merge-commit to `main` per gate | |
| D-M3-7 | Web stack: Vite + React Router + TanStack Query + Zustand + Tailwind v4 + Radix | |
| D-M3-8 | Python 3.15 vs 3.14 for identity/worker decided by P0-03 | |
| — | Who in the team has a Mac (iOS build check)? Whose laptop has < 16 GB RAM? | |

**Note on Phase 0 vs Phase 1:** your message says "before Phase 1 coding". Phase 0 here is the setup/scaffolding phase (the repo is empty today), so after you confirm, the first prompts I issue are the **five Phase 0 prompts (P0-01..P0-05)** plus the human checklist H-01..H-05.

## 9. Sync notes (Project Knowledge)
- **Add to `progress.md` → Milestone 3 section:** "2026-11-29 — M3 kickoff plan drafted (`docs/m3/M3_Kickoff_Plan.md`); tracker moved to `docs/m3/progress_implementation.md`; awaiting G0." and a Decision-log row: `| 2026-11-29 | M3 kickoff: 8 phases, local + shared-dev environments, one Flutter app, Design System v1.0, FR-13 conference bridge proposed (ADR-010) | progress_implementation.md, CLAUDE.md, DESIGN_SYSTEM.md | Awaiting G0 |`
- **`architecture.md`:** no change until G0. After confirmation: §3.B FR-13 bullet → "two-leg conference bridge (ADR-010)"; §6 ADR register gains ADR-010; §8 gains the shared-dev environment row.
