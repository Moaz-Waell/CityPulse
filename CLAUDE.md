# CLAUDE.md — CityPulse Implementation Rules (Milestone 3)

> **Who reads this:** every AI coding agent working in this repo (Claude Code, Cursor, Antigravity).
> `AGENTS.md` is an exact copy of this file (`make sync-agent-docs`; CI fails if they differ). Cursor also loads `.cursor/rules/00-citypulse.mdc`, which only says "Follow CLAUDE.md".
> **Source of truth order** (higher wins): your **Task Prompt** → this file → `docs/project/architecture.md` → `docs/project/SAD.md` (M2 final text) → `docs/project/project_overview.md` → `docs/design/DESIGN_SYSTEM.md`.
> If two sources disagree, **stop and report it** in your `<TASK_ID>_REPORT.md` instead of guessing.

---

## 0. What CityPulse is (60-second version)

Civic defect reporting + real-time emergency SOS for Egyptian cities. Course project CSE4203 (Group 7SE2). M3 = working prototype of **all 14 FRs** (FR-01..FR-14), started with **one command: `docker compose up`**.

- **Style:** Service-based + event-driven. Nginx gateway → 3 FastAPI services (**identity**, **civic**, **emergency**) + 1 **worker** (Redis Streams consumers + timers).
- **Clients:** one Flutter app (Citizen + Field Crew, role-switched by JWT) and one React web console (Dispatcher + Manager).
- **Data:** PostgreSQL 18 + PostGIS 3.6 (`identity_db`; `citypulse_db` with schemas `civic`, `emergency`), Redis 8.10 (streams, pub/sub, GEO, TTL keys), S3-compatible storage (MinIO locally; buckets `kyc-private`, `media`).
- **Externals:** Mapbox (tiles + reverse geocoding), Twilio (SMS OTP, Voice for FR-13), Firebase Cloud Messaging (push).

---

## 1. Hard rules (breaking any of these fails review)

1. **Stay inside your task scope.** Only create/edit files listed or clearly implied by your Task Prompt. If you must touch anything else, list it under "Out-of-scope edits" in your report with the reason.
2. **Never push to `main` or `dev`.** Work only on the branch named in your Task Prompt. Never force-push a shared branch. Never rewrite history that is already pushed.
3. **Never edit these files** (propose changes in your report instead): `CLAUDE.md`, `AGENTS.md`, `docs/project/*`, `docs/m3/progress_implementation.md`, `docs/design/DESIGN_SYSTEM.md`, `frontend/design-tokens/design-tokens.json`, existing Alembic revision files, anything in `docs/diagrams/`.
4. **Never commit secrets.** No keys, tokens, passwords, `.env`, `google-services.json`, service-account JSON, or files in `infra/secrets/`. Use `.env.example` with placeholder values.
5. **Never log PII.** Phone numbers, National ID, OCR fields, names on ID, tokens, OTP codes (except the dev `ConsoleSmsSender`, §9), presigned URLs, and passwords never appear in logs, errors, or API responses where the SAD says they must not (e.g., `reporter_phone` is **never** returned by any API).
6. **No cross-service imports, no cross-service database access.** A service reads/writes only its own store (§4). Services talk via REST or Redis Streams/Pub-Sub only.
7. **No new architectural elements** (new container, queue technology, database, external SaaS, framework) without an ADR. If your task seems to need one, stop and say so in your report.
8. **Do not invent endpoints, fields, states, or error codes.** Use the exact names from SAD Section 4 (Tables 4.3–4.11), the Data View (Tables 3.13–3.19) and the state tables (1.3 civic, 1.4 emergency). If something is genuinely missing, add it to "Unresolved issues" in your report.
9. **Verify before claiming done.** Run every Verification Command in your Task Prompt and paste the real output summary in your report. "Should work" is not evidence.
10. **Always finish by writing `docs/m3/reports/<TASK_ID>_REPORT.md`** using `docs/templates/AGENT_REPORT_TEMPLATE.md`.

---

## 2. Pinned technology versions (do not upgrade/downgrade without an ADR)

| Area | Version / package | Notes |
|---|---|---|
| PostgreSQL + PostGIS | `postgis/postgis:18-3.6` | PostGIS only in `citypulse_db` |
| Redis | `redis:8.10` | AOF `appendfsync everysec`, `requirepass` |
| Python | `python:3.15-slim` (services) | **Worker + identity may use `python:3.14-slim`** if the P0 CV spike shows `dlib`/`face_recognition`/`opencv` wheels fail on 3.15 (decision recorded in ADR-010+) |
| FastAPI | `fastapi[standard]==0.163.*` | Pydantic v2 |
| Python tooling | `uv` workspace, `ruff`, `mypy --strict` (domain packages), `pytest`, `import-linter` | |
| Nginx | `nginx:1.30` | Stable branch |
| Storage | `minio/minio` (local/shared dev) · Supabase Storage (demo) | S3 API via `boto3` (signing only) |
| Flutter / Dart | Flutter **3.50** stable / Dart **3.14** | Built-in `material.dart` is deprecated in 3.50 → use the decoupled Material package per the official migration guide |
| React | `react@19.3`, `react-dom@19.3`, Vite, TypeScript strict | Static build served by the gateway (D8-2) |
| Load testing | k6 | QA 5.1 / 5.2 evidence |

**Before adding or using any library API, look up current docs** (Context7 MCP: `use context7`, or the Dart/Flutter MCP server). Our versions are newer than most training data. Pin exact versions in lockfiles (`uv.lock`, `pubspec.lock`, `package-lock.json`).

---

## 3. Repository map

```
CityPulse/
├── CLAUDE.md · AGENTS.md · README.md
├── compose.yaml                 # full stack — `docker compose up`
├── compose.override.yaml        # dev only: hot reload, debug ports bound to 127.0.0.1
├── compose.shared.yaml          # shared dev VM overrides
├── compose.demo.yaml            # demo VM: HTTPS, Supabase Storage
├── .env.example · Makefile · .gitattributes (*.sh eol=lf)
├── backend/                     # uv workspace
│   ├── pyproject.toml · uv.lock · .importlinter
│   ├── packages/
│   │   ├── common/   src/citypulse_common/   # shared kernel: problems, auth verify, streams envelope, logging, settings, presign
│   │   ├── identity/ src/identity/  migrations/  tests/  Dockerfile
│   │   ├── civic/    src/civic/     migrations/  tests/  Dockerfile
│   │   ├── emergency/src/emergency/ migrations/  tests/  Dockerfile
│   │   └── worker/   src/worker/{runtime,civic,identity,emergency}/  tests/  Dockerfile
│   └── tests/integration/       # cross-boundary tests (testcontainers)
├── frontend/
│   ├── design-tokens/           # design-tokens.json + build_tokens.py
│   ├── mobile/                  # Flutter app (citypulse_mobile)
│   └── web/                     # React console (citypulse-web)
├── infra/ nginx/ postgres/init/ redis/ minio/ scripts/ secrets/(gitignored)
├── tests/load/                  # k6 scripts (qa-5-1-sos.js, qa-5-2-civic-spike.js)
└── docs/
    ├── project/ (architecture.md, project_overview.md, progress.md, SAD.md, milestones_requirements.md)
    ├── design/DESIGN_SYSTEM.md · diagrams/ · api/ (generated OpenAPI) · adr/ (ADR-010+)
    ├── m3/ progress_implementation.md · tasks/<TASK_ID>.md · reports/<TASK_ID>_REPORT.md
    ├── templates/ TASK_PROMPT_TEMPLATE.md · AGENT_REPORT_TEMPLATE.md
    └── Milestones/ (M1 PDF, M2 PDF, draw.io)
```

---

## 4. Backend architecture rules

### 4.1 Layering inside every service (SAD §3.3, D5-5)
```
src/<service>/
├── main.py          # composition root: builds app, wires adapters into domain ports (only place that knows everything)
├── config.py        # pydantic-settings; reads env + /run/secrets/*
├── api/             # Router & Auth Guard + Controllers (thin FastAPI routers, ONE OpenAPI tag each) + schemas/ (Pydantic DTOs)
├── domain/          # entities, state machines, rules, ports (typing.Protocol), use-case services — pure Python
└── adapters/        # the ONLY code that touches PostgreSQL, Redis, storage signing, or an external API
```
- Controllers: parse/validate → call a domain use case → map result/exception to response. No SQL, no Redis, no business rules.
- Domain: no `fastapi`, `starlette`, `sqlalchemy`, `asyncpg`, `redis`, `boto3`, `httpx`, `twilio`, `firebase_admin`. Use dataclasses + Protocols. State machines live here (`ticket_state_machine.py`, `emergency_state_machine.py`).
- Adapters implement domain ports. SQLAlchemy 2.x (async) Core/ORM for PostgreSQL, `redis.asyncio` for Redis.
- Controller ↔ OpenAPI tag mapping (must match SAD Tables 3.4–3.6 / 4.3–4.5):
  - identity: `Onboarding`, `Address`, `Session`, `Profile`
  - civic: `Intake`, `Workflow`, `Feedback`, `Admin & Analytics`, `Media`
  - emergency: `SOS Intake`, `Lifecycle`, `Call` (+ WebSocket handlers `Live Tracking`, `Dispatcher Feed` — not in OpenAPI)

### 4.2 import-linter contracts (`backend/.importlinter`, CI fails on violation)
1. **Independence:** `identity`, `civic`, `emergency` never import each other.
2. **Layers per service:** `main` → (`api` | `adapters`) → `domain`. `api` and `adapters` do not import each other.
3. **Forbidden for `*.api`:** `sqlalchemy`, `asyncpg`, `redis`.
4. **Forbidden for `*.domain`:** `fastapi`, `starlette`, `sqlalchemy`, `asyncpg`, `redis`, `boto3`, `httpx`, `twilio`, `firebase_admin`.
5. **Worker modules:** `worker.civic` imports only `civic.domain`, `civic.adapters`, `citypulse_common`, `worker.runtime`; same pattern for `worker.identity` → `identity.*` and `worker.emergency` → `emergency.*`.
6. **`citypulse_common`** imports no service package and contains **no business rules** (only cross-cutting plumbing).

Run: `cd backend && uv run lint-imports`.

### 4.3 Data ownership & DB logins
| Store | Owner | Runtime login | Notes |
|---|---|---|---|
| `identity_db` | identity service + `worker.identity` | `identity_svc` | No PostGIS. KYC fields AES-256-GCM encrypted by the worker only |
| `citypulse_db.civic` | civic service + `worker.civic` | `civic_svc` | PostGIS `geography(Point/Polygon, 4326)` |
| `citypulse_db.emergency` | emergency service (read) + `worker.emergency` (write) | `emergency_svc` = **SELECT only**; `emergency_archive` = read/write, **only** for the archive consumer and the 90-day purge timer | **The emergency service never writes PostgreSQL** (D4-6) |
| Redis keys/streams | per SAD Table 3.18 | one password | Key prefixes `civic:*`, `emergency:*`; streams `civic.intake`, `kyc.verify`, `emergency.archive`, `notify.outbound` (+ `.dlq`) |
| Bucket `kyc-private` | identity | — | Keys `{user_id}/{kyc_record_id}/id_front.jpg` etc. |
| Bucket `media` | civic (`civic-media/`), emergency (`emergency-media/`) | — | Keys embed uploader/alert id |

Cross-store user references are **logical** (UUID from JWT `sub`), never foreign keys.

### 4.4 Migrations
- **Alembic per owner:** `packages/identity/migrations` (→ `identity_db`), `packages/civic/migrations` (→ schema `civic`, `version_table_schema=civic`), `packages/emergency/migrations` (→ schema `emergency`, `version_table_schema=emergency`).
- Migrations run as the admin login in one-shot compose jobs (`migrate-identity`, `migrate-civic`, `migrate-emergency`) before services start. Services never run DDL.
- Roles, databases, extensions, schemas and default grants come from `infra/postgres/init/` (first boot only).
- **One new revision per PR**, created *after* rebasing on `dev`. CI runs `alembic heads` per package and fails on multiple heads. Never edit a merged revision — add a new one.
- Types: UUID PKs (`gen_random_uuid()`), `TIMESTAMPTZ` (UTC), PostgreSQL enums for states, GiST indexes on geography columns, partial unique indexes exactly as SAD Tables 3.13–3.17.

### 4.5 Streams & events
- Envelope fields: `type`, `v`, `producer`, `trace_id`, `occurred_at`, `data` (JSON). Use `citypulse_common.streams`.
- Consumers are **idempotent** and `XACK` **only after the DB commit**. After 5 failed deliveries → move to `<stream>.dlq` (7 days, `MAXLEN ~10000`). Use `XAUTOCLAIM` for stuck messages.
- Consumer groups are created idempotently at worker start (`XGROUP CREATE … MKSTREAM`, ignore `BUSYGROUP`).
- Emergency archive events always carry `seq` + alert snapshot; upsert parent with `WHERE last_event_seq < :seq` (D4-6).
- SOS intake writes in **one `MULTI … EXEC`** (D7-1).

---

## 5. API contract rules (SAD Section 4)

- **Base paths (no version segment, D6-1):** `/api/identity/*`, `/api/civic/*`, `/api/emergency/*`, WebSockets `/ws/emergency/{id}/track` and `/ws/emergency/console`. Breaking change → `/api/v2/...` + ADR.
- **JSON:** `snake_case`; ids = UUID strings; times = UTC ISO 8601 with `Z`; coordinates = `{ "lat": 30.0444, "lng": 31.2357 }`.
- **Auth:** `Authorization: Bearer <access JWT>` (RS256). Access 15 min, refresh 30 days rotating; refresh reuse revokes all (D6-2). Services verify locally with cached JWKS from `GET /api/identity/.well-known/jwks.json` (ADR-008). Claims: `sub`, `role` (CITIZEN | DISPATCHER | WORKER | MANAGER), `kyc_status`, `phone`.
- **Status codes:** `401` missing/invalid token · `403` wrong role · `404` · `409` illegal state transition / duplicates · `422` validation & business rule (e.g., `OUTSIDE_GEOFENCE`) · `202` async intake · `429` rate limit · `503` dependency down (SOS app → direct-dial screen).
- **Idempotency:** `Idempotency-Key` header required on `POST /api/civic/tickets` and `POST /api/emergency/sos`. Redis value `{receipt_id|emergency_id, body_hash}`; same key + different body → `422` (D6-10).
- **WebSockets:** first frame must be `{"type":"auth","token":"…"}` within 5 s, never a token in the URL (D6-5).
- **Errors = RFC 9457 `application/problem+json`** everywhere, including Nginx errors (D6-4):
  ```json
  {
    "type": "https://citypulse.local/problems/outside-geofence",
    "title": "Photo taken outside the work site",
    "status": 422,
    "detail": "The completion photo was taken 63.4 m from the ticket location (limit 50 m).",
    "instance": "/api/civic/work-orders/7b1c…/completion",
    "code": "OUTSIDE_GEOFENCE",
    "trace_id": "4f9e2c…",
    "retryable": false,
    "distance_m": 63.4
  }
  ```
  `code` values come from SAD Tables 4.10–4.11 (e.g., `ACTIVE_WORK_ORDER_EXISTS`, `CREW_INACTIVE`, `NOT_ASSIGNED_CREW`, `PHOTO_TOO_OLD`, `DISPUTE_EXISTS`, `DISPUTE_ALREADY_DECIDED`). Use `citypulse_common.problems` — never return FastAPI's default `{"detail": …}`.
- **OpenAPI:** each service serves OpenAPI 3.1 at `/api/<service>/openapi.json`. `make openapi` exports to `docs/api/openapi-<service>.json`; CI fails if the committed file is stale. Every route has `summary`, `tags`, response models, and documented error responses.
- **Health:** `GET /healthz` on port 8000 inside each container (not routed by the gateway).

---

## 6. Security rules
- Secrets come from Docker secrets files (`/run/secrets/<name>`) or env; generated by `make keys` into `infra/secrets/` (gitignored).
- JWT private key → identity only. AES-256 + HMAC keys → worker only. Twilio creds → emergency + worker. Storage creds → identity, civic, emergency, worker.
- Presigned URLs: 15 min, signed **locally** (no network call), key prefix must embed the caller's `sub` (or alert id) and be re-checked when the key is submitted (ADR-005). Sign with `STORAGE_PUBLIC_ENDPOINT` (what the phone/browser can reach), not the internal Docker hostname.
- Every presigned GET of a KYC document writes `identity_db.audit_log`.
- Twilio callbacks: validate `X-Twilio-Signature`.
- Validate every input with Pydantic; SOS body < 10 KB (reject larger with 413/422 per SAD).

---

## 7. Frontend rules

### 7.1 Shared
- **Design System is mandatory:** `docs/design/DESIGN_SYSTEM.md`. Use generated tokens only — no raw hex colours, no ad-hoc font sizes, no spacing outside the 4-pt scale. Status badges must use the shared status vocabulary (icon + label + colour).
- Icons: Phosphor only. Fonts: bundled IBM Plex Sans / Sans Arabic / Mono.
- Show problem+json `title`/`detail` to users in plain language; offer retry only if `retryable: true`.
- Directional layout (RTL-safe). All user-visible strings go through l10n (`intl` ARB / i18n JSON), English first.

### 7.2 Flutter (`frontend/mobile`) — one app, role-based
- Structure: `lib/app/` (app, router, env) · `lib/core/` (design_system, network, auth, realtime, location, media, notifications, l10n, utils) · `lib/features/<feature>/{data,domain,presentation}`.
- Dependency rule: `presentation → domain ← data`. `domain` is pure Dart (no `flutter`, `dio`, `riverpod` imports). Checked by `tool/check_layers.sh` in CI.
- State: Riverpod (code-gen notifiers). Routing: `go_router` with a redirect guard:
  - no session → `/login`; `WORKER` → `/crew`; `CITIZEN` + `kyc_status != VERIFIED` → `/onboarding` **but `/sos` is always reachable** (D6-3); `DISPATCHER`/`MANAGER` → "Use the web console" screen.
- HTTP: `dio` + auth interceptor (refresh on 401 once, then logout). DTOs: `freezed` + `json_serializable`, field names identical to `docs/api/*.json`.
- Config via `--dart-define-from-file=env/<flavor>.json` (`API_BASE_URL`, `WS_BASE_URL`, `MAPBOX_PUBLIC_TOKEN`). Never hard-code URLs or tokens.
- Media: compress to max 1920×1080, quality 80 (~400 KB) before upload; upload with presigned `PUT`; completion/dispute photos from the **in-app camera only** (no gallery).
- Location: SOS tracking uses a foreground service, 3 s interval, reconnect with `gps_batch`. Reject mock locations where Android reports them (R-11).

### 7.3 React (`frontend/web`)
- Structure: `src/app` (providers, router, layouts) · `src/pages` · `src/features/<feature>/{api,model,ui,index.ts}` · `src/entities` · `src/shared/{design-system,api,realtime,auth,map,lib}`.
- Import direction: `app → pages → features → entities → shared`. Features never import other features (compose them in pages). Enforced by `eslint-plugin-boundaries`.
- Server state: TanStack Query. Live emergency state: a small Zustand store fed by `/ws/emergency/console` (apply `alert.updated` only if `seq` is newer).
- API types generated from `docs/api/openapi-*.json` with `openapi-typescript` (`npm run gen:api`); never hand-write response types.
- Maps: Mapbox GL JS via `react-map-gl`. Styling: Tailwind v4 with the token CSS variables; headless primitives (Radix) restyled to the Design System.
- Dev server proxies `/api` and `/ws` to the gateway (`http://localhost:8080`).

---

## 8. Testing & verification (every task)

| Layer | Must have | Command |
|---|---|---|
| Backend unit | Domain rules & state machines (pure, fast) | `cd backend && uv run pytest packages/<pkg>/tests -q` |
| Backend API | Controllers with test client, problem+json shape, auth 401/403 | same |
| Integration (cross-boundary) | API → Redis Stream → worker → PostgreSQL with testcontainers | `cd backend && uv run pytest tests/integration -q` |
| Static | `uv run ruff check . && uv run ruff format --check . && uv run mypy packages && uv run lint-imports` | |
| Flutter | `flutter analyze && dart format --set-exit-if-changed . && flutter test && tool/check_layers.sh` | in `frontend/mobile` |
| Web | `npm run lint && npm run typecheck && npm test -- --run && npm run build` | in `frontend/web` |
| Stack | `docker compose up -d --build && make smoke` (health + one request per service) | repo root |

Write tests in the same PR as the code. Do not delete or skip failing tests to get green; report them.

---

## 9. External services in development (provider switches)

| Env var | Values | Default (local) | Notes |
|---|---|---|---|
| `SMS_PROVIDER` | `console` \| `twilio` | `console` | `console` logs `OTP for +20…: 123456` from the worker **only when `APP_ENV=local`** |
| `VOICE_PROVIDER` | `fake` \| `twilio` | `fake` | `fake` emits `CALL_STATUS` RINGING → IN_PROGRESS → COMPLETED on timers. `twilio` uses a **two-leg conference bridge** (`<Dial><Conference>`), because `<Dial><Number>` is blocked on trial accounts |
| `PUSH_PROVIDER` | `log` \| `fcm` | `log` | |
| `GEOCODER_PROVIDER` | `fake` \| `mapbox` | `mapbox` if token set, else `fake` | 2 s timeout, 1 retry, circuit breaker |
| `STORAGE_PUBLIC_ENDPOINT` | e.g. `http://localhost:9000` | `http://localhost:9000` | Use `adb reverse tcp:9000 tcp:9000` for Android |
| `PUBLIC_BASE_URL` | tunnel/VM URL | empty | Needed only for real Twilio status callbacks |

Never call a paid/live external service from automated tests. Use fakes or Twilio **test credentials** (magic numbers).

---

## 10. Git rules for agents
- Branch: exactly the one in the Task Prompt (`feat/<TASK_ID>-<slug>`). Create it from the latest `origin/dev` if it doesn't exist.
- Commits: **Conventional Commits** with task id: `feat(civic): add nearby duplicate check [P3-01]`. Types: `feat fix test refactor docs chore build ci perf`. Scopes: `identity civic emergency worker common gateway infra db mobile web tokens docs load`.
- Small commits (one logical change each). The human member commits with **their own git identity** — never change `user.name`/`user.email`.
- Before finishing: `git fetch origin && git rebase origin/dev`, rerun verification, then stop. The human opens the PR.

---

## 11. Task protocol (follow in order)
1. Read your Task Prompt fully, then the files it references. Summarise the plan (≤ 10 bullets) before writing code.
2. Look up current library docs for anything version-sensitive (Context7 / Dart MCP).
3. Implement in small steps with tests (TDD where practical: domain rules, state machines, geofence, dedup).
4. Run all Verification Commands; fix until green or document why not.
5. Write `docs/m3/reports/<TASK_ID>_REPORT.md` (template in `docs/templates/`). Be honest: list problems, workarounds, unresolved items, and manual human steps.
6. If you discovered a needed design change, describe it under "Proposed design changes" (the architect turns it into an ADR). Do not apply it silently.
