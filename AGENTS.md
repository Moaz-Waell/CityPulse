# CLAUDE.md — CityPulse Implementation Rules (Milestone 3)

> **Who reads this:** every AI coding agent working in this repo (Claude Code, Cursor, Antigravity).
> `AGENTS.md` is an exact copy of this file (`make sync-agent-docs`; CI fails if they differ). Cursor also loads `.cursor/rules/00-citypulse.mdc`, which only says "Follow CLAUDE.md".
> **Source of truth order** (higher wins): your **Task Prompt** → this file → `docs/adr/ADR-0xx` (M3 design changes) → `docs/project/architecture.md` → `docs/project/SAD.md` (M2 final text) → `docs/project/project_overview.md` → `docs/design/DESIGN_SYSTEM.md`.
> If two sources disagree, **stop and report it** in your `<TASK_ID>_REPORT.md` instead of guessing.
> Last revised: 2026-12-14 (Phase 7 kickoff, D-M3-35) — §17 Phase 7 notes (evidence rules, Moaz + Shahd lanes, docs Phase 7 writes), rule 3 diagram exception for the task that owns them. 2026-12-13 (Phase 6 wrap-up, D-M3-34) — console feed-loss `1013` rule (§5), Phase 6 `make` targets (§8), §16 Phase 6 as-built notes. 2026-12-10 (Phase 5 wrap-up + Phase 6 kickoff) — §16 Phase 6 notes (D-M3-33: admin config writes, analytics, console admin routes, hardening tests); §15 Phase 5 as-built additions (D-M3-32: lost-response rule, lock order, template sets). 2026-12-08 (Phase 4 wrap-up + Phase 5 kickoff) — §15 Phase 5 civic workflow notes (D-M3-31); Phase 4 as-built (D-M3-30): WebSocket client rules (§5), early call frames + kernel call messages (§6), signal-sweep exception (§14), foreground-service and RTL-icon notes, 8 GB rule now covers Youstina (§11). 2026-12-07 (Phase 4 kickoff) — §14 Phase 4 emergency notes (D-M3-29), §13 Phase 3 as-built additions (D-M3-28: generated web types, `503` wait rule). 2026-12-07 (Phase 3 kickoff) — §13 Phase 3 civic notes (D-M3-27), §12 Phase 2 as-built (D-M3-26), `SERVICE_UNAVAILABLE` + `errors[].field` rule (§5), ADR-014 amendment (§2), client rules from Phase 2 (§7). 2026-12-06 (Phase 2 kickoff) — §11 8 GB live-check rule (D-M3-22), §12 Phase 2 notes (presign, identity Redis keys, KYC record life, templates), `STORAGE_ENDPOINT`, consumer groups start at `0`. 2026-12-06 — Phase 1 wrap-up (P1-06): §11 local setup notes. 2026-12-05 — Phase 1 kickoff: §10 git/commit/PR rules incl. **no AI attribution** (D-M3-17), shared auth codes (D-M3-18), migrations/seed as default-profile compose jobs. 2026-12-04 — Phase 0 wrap-up: as-built pins (MinIO `pgsty`, Python 3.15 everywhere, client packages), shared problem codes, ADR-014 (National ID digit recognizer), protected-docs CI check. Earlier: zero-cost provider stack (ADR-011, ADR-012, ADR-013); ADR-010 is superseded.

---

## 0. What CityPulse is (60-second version)

Civic defect reporting + real-time emergency SOS for Egyptian cities. Course project CSE4203 (Group 7SE2). M3 = working prototype of **all 14 FRs** (FR-01..FR-14), started with **one command: `docker compose up`**.

- **Style:** Service-based + event-driven. Nginx gateway → 3 FastAPI services (**identity**, **civic**, **emergency**) + 1 **worker** (Redis Streams consumers + timers).
- **Clients:** one Flutter app (Citizen + Field Crew, role-switched by JWT) and one React web console (Dispatcher + Manager).
- **Data:** PostgreSQL 18 + PostGIS 3.6 (`identity_db`; `citypulse_db` with schemas `civic`, `emergency`), Redis 8.10 (streams, pub/sub, GEO, TTL keys), S3-compatible storage (**MinIO in every environment**; buckets `kyc-private`, `media`).
- **Externals (all free, no payment card — ADR-012/011/013):** OpenFreeMap vector tiles rendered with MapLibre (both clients); OSM **Nominatim** reverse geocoding (identity); **SMS Gateway for Android** on one team phone for OTP SMS (worker); **Firebase Cloud Messaging** for push (worker); FR-13 voice = **in-app WebRTC** (browser ↔ app, signalling over our own WebSockets, public STUN). No Twilio, no Mapbox, no cloud VM.

---

## 1. Hard rules (breaking any of these fails review)

1. **Stay inside your task scope.** Only create/edit files listed or clearly implied by your Task Prompt. If you must touch anything else, list it under "Out-of-scope edits" in your report with the reason.
2. **Never push to `main` or `dev`.** Work only on the branch named in your Task Prompt. Never force-push a shared branch. Never rewrite history that is already pushed.
3. **Never edit these files** (propose changes in your report §9 instead): `CLAUDE.md`, `AGENTS.md`, `docs/project/*`, `docs/adr/*`, `docs/m3/progress_implementation.md`, `docs/m3/M3_*.md`, `docs/m3/tasks/*`, `docs/templates/*`, `docs/design/*`, `frontend/design-tokens/*` (token JSON + generator), `.github/workflows/repo.yml`, `.github/scripts/*`, `.claude/settings.json`, `.cursor/rules/*`, existing Alembic revision files, anything in `docs/diagrams/` (exception: a task prompt that names `docs/diagrams/**` in its scope fence, e.g. P7-05). The CI job `protected-docs` fails any non-`docs/*` branch that touches the doc/token paths; only the architect's wrap-up PR changes them (D-M3-16). Your own `docs/m3/reports/<TASK_ID>_REPORT.md` is always allowed.
4. **Never commit secrets.** No keys, tokens, passwords, `.env`, `google-services.json`, service-account JSON, the team secrets `.txt`, or files in `infra/secrets/`. Use `.env.example` with placeholder values. The repo is **public**.
5. **Never log PII.** Phone numbers, National ID, OCR fields, names on ID, tokens, OTP codes (except the dev `ConsoleSmsSender`, §9), presigned URLs, passwords, and WebRTC SDP/ICE payloads never appear in logs, errors, or API responses where the SAD says they must not (e.g., `reporter_phone` is **never** returned by any API).
6. **No cross-service imports, no cross-service database access.** A service reads/writes only its own store (§4). Services talk via REST or Redis Streams/Pub-Sub only.
7. **No new architectural elements** (new container, queue technology, database, external SaaS, framework) without an ADR. If your task seems to need one, stop and say so in your report.
8. **Do not invent endpoints, fields, states, or error codes.** Use the exact names from SAD Section 4 (Tables 4.3–4.11), the Data View (Tables 3.15 identity, 3.16 civic, 3.17 emergency, 3.18 Redis, 3.19 buckets — column-level detail in `architecture.md` §4 and the ERD `.puml` files), the state tables (1.3 civic, 1.4 emergency), and the M3 ADRs (ADR-011 adds the `call.*` WebSocket frames and removes the Twilio webhook). If something is genuinely missing, add it to "Unresolved issues" in your report.
9. **Verify before claiming done.** Run every Verification Command in your Task Prompt and paste the real output summary in your report. "Should work" is not evidence.
10. **Always finish by writing `docs/m3/reports/<TASK_ID>_REPORT.md`** using `docs/templates/AGENT_REPORT_TEMPLATE.md`.
11. **No AI attribution, ever** (§10): no `Co-Authored-By`/`Co-authored-by` trailer naming an AI tool, no "Generated with …" line, no session link, in any commit message or PR title/body.

---

## 2. Pinned technology versions (do not upgrade/downgrade without an ADR)

| Area | Version / package | Notes |
|---|---|---|
| PostgreSQL + PostGIS | `postgis/postgis:18-3.6` | PostGIS only in `citypulse_db` |
| Redis | `redis:8.10` | AOF `appendfsync everysec`, `requirepass` |
| Python | `python:3.15-slim` (**every** image, worker included — decided by the P0-03 spike, D-M3-8) | CV packages (`opencv-python-headless`, `dlib`, `face_recognition`, `pytesseract`) live only in the optional extra `citypulse-worker[cv]`, installed in the worker image, **never in CI**. Any module that uses them imports them lazily (inside the function) or the test skips when they are missing. Pin `setuptools>=81,<82` in that extra; import `face_recognition_models` before `face_recognition` |
| FastAPI | `fastapi[standard]==0.163.*` | Pydantic v2 |
| Python tooling | `uv` workspace, `ruff`, `mypy --strict` (domain packages), `pytest`, `import-linter` | |
| Nginx | `nginx:1.30` | Stable branch |
| Storage | `pgsty/minio` + `pgsty/mc` (pinned RELEASE tags, all environments, D-M3-13) | S3 API via `boto3` (signing only). `minio/minio` is no longer pullable |
| Flutter / Dart | Flutter **3.50** stable (≥ 3.50.1) / Dart **3.14** | Material = decoupled **`material_ui`** package: `import 'package:material_ui/material_ui.dart';` (never `package:flutter/material.dart`). Android: minSdk 24, compileSdk 37, NDK 28.2.13676358 |
| React | `react@19.3`, `react-dom@19.3`, Vite, TypeScript strict | Static build served by the gateway (D8-2) |
| Maps | Web: `maplibre-gl` + `react-map-gl/maplibre` · Mobile: **`maplibre_gl` 0.28.1** (chosen in P0-05) · Style `MAP_STYLE_URL` = OpenFreeMap `liberty` | ADR-012. No map tokens |
| Icons | Mobile **`phosphoricons_flutter`** (`phosphor_flutter` does not compile on Flutter 3.50) · Web `@phosphor-icons/react` | D-M3-15 |
| e-KYC OCR | National ID number: OpenCV glyph pipeline + Arabic-Indic digit classifier (HOG + pixels → PCA → k-NN on OpenCV core + numpy; `cv2.ml` is not in the OpenCV 5 wheel — ADR-014 amendment 1); Tesseract `ara`+`eng` only for name/address; `face_recognition` threshold 0.6 | **ADR-014** — never read the ID number with Tesseract |
| WebRTC | Browser native `RTCPeerConnection` · Flutter `flutter_webrtc` | ADR-011. Audio only (Opus) |
| Load testing | k6 | QA 5.1 / 5.2 evidence |

**Before adding or using any library API, look up current docs** (Context7 MCP: `use context7`, or the Dart/Flutter MCP server). Our versions are newer than most training data. Pin exact versions in lockfiles (`uv.lock`, `pubspec.lock`, `package-lock.json`).

---

## 3. Repository map

```
CityPulse/
├── CLAUDE.md · AGENTS.md · README.md
├── compose.yaml                 # full stack — `docker compose up`
├── compose.override.yaml        # dev only (auto-loaded): hot reload, debug ports bound to 127.0.0.1
├── compose.demo.yaml            # demo on the presenter's laptop: built images, live providers, optional `tunnel` profile (ADR-013)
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
│   ├── mobile/                  # Flutter app (citypulse_mobile); android/app/google-services.json is gitignored
│   └── web/                     # React console (citypulse-web)
├── infra/ nginx/ postgres/init/ redis/ minio/ seed/ scripts/ secrets/(gitignored)
├── tests/load/                  # k6 scripts (qa-5-1-sos.js, qa-5-2-civic-spike.js)
└── docs/
    ├── project/ (architecture.md, project_overview.md, progress.md, SAD.md, milestones_requirements.md)
    ├── adr/ (ADR-010 superseded, ADR-011..013 + later)
    ├── design/DESIGN_SYSTEM.md · diagrams/ · api/ (generated OpenAPI)
    ├── m3/ progress_implementation.md · tasks/<TASK_ID>.md · reports/<TASK_ID>_REPORT.md
    ├── templates/ TASK_PROMPT_TEMPLATE.md · AGENT_REPORT_TEMPLATE.md
    └── Milestones/ (M1, M2, M3 and M4 PDFs)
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
- Domain: no `fastapi`, `starlette`, `sqlalchemy`, `asyncpg`, `redis`, `boto3`, `httpx`, `firebase_admin`. Use dataclasses + Protocols. State machines live here (`ticket_state_machine.py`, `emergency_state_machine.py`, `call_state.py`).
- Adapters implement domain ports. SQLAlchemy 2.x (async) Core/ORM for PostgreSQL, `redis.asyncio` for Redis, `httpx` for HTTP providers (Nominatim, SMS gateway).
- Controller ↔ OpenAPI tag mapping (must match SAD Tables 3.4–3.6 / 4.3–4.5):
  - identity: `Onboarding`, `Address`, `Session`, `Profile`
  - civic: `Intake`, `Workflow`, `Feedback`, `Admin & Analytics`, `Media`
  - emergency: `SOS Intake`, `Lifecycle`, `Call` (+ WebSocket handlers `Live Tracking`, `Dispatcher Feed` — not in OpenAPI; they also relay `call.*` signalling frames, ADR-011)

### 4.2 import-linter contracts (`backend/.importlinter`, CI fails on violation)
1. **Independence:** `identity`, `civic`, `emergency` never import each other.
2. **Layers per service:** `main` → (`api` | `adapters`) → `domain`. `api` and `adapters` do not import each other.
3. **Forbidden for `*.api`:** `sqlalchemy`, `asyncpg`, `redis`.
4. **Forbidden for `*.domain`:** `fastapi`, `starlette`, `sqlalchemy`, `asyncpg`, `redis`, `boto3`, `httpx`, `firebase_admin`.
5. **Worker modules:** `worker.civic` imports only `civic.domain`, `civic.adapters`, `citypulse_common`, `worker.runtime`; same pattern for `worker.identity` → `identity.*` and `worker.emergency` → `emergency.*`.
6. **`citypulse_common`** imports no service package and contains **no business rules** (only cross-cutting plumbing).

Run: `cd backend && uv run lint-imports`. The 6 rules above are enforced as **9 contracts** (rule 5 = one contract per worker module + one keeping `worker.runtime` service-neutral); the linter therefore reports "9 kept".

### 4.3 Data ownership & DB logins
| Store | Owner | Runtime login | Notes |
|---|---|---|---|
| `identity_db` | identity service + `worker.identity` | `identity_svc` | No PostGIS. KYC fields AES-256-GCM encrypted by the worker only |
| `citypulse_db.civic` | civic service + `worker.civic` | `civic_svc` | PostGIS `geography(Point/Polygon, 4326)` |
| `citypulse_db.emergency` | emergency service (read) + `worker.emergency` (write) | `emergency_svc` = **SELECT only**; `emergency_archive` = read/write, **only** for the archive consumer and the 90-day purge timer | **The emergency service never writes PostgreSQL** (D4-6) |
| Redis keys/streams | per SAD Table 3.18 | one password | Key prefixes `civic:*`, `emergency:*`, `identity:geo:*` (Nominatim cache + 1 req/s bucket), `identity:notify:*` (notify dedupe, 24 h); streams `civic.intake`, `kyc.verify`, `emergency.archive`, `notify.outbound` (+ `.dlq`) |
| Bucket `kyc-private` | identity | — | Keys `{user_id}/{kyc_record_id}/id_front.jpg` etc. |
| Bucket `media` | civic (`civic-media/`), emergency (`emergency-media/`) | — | Keys embed uploader/alert id |

Cross-store user references are **logical** (UUID from JWT `sub`), never foreign keys.

### 4.4 Migrations
- **Alembic per owner:** `packages/identity/migrations` (→ `identity_db`), `packages/civic/migrations` (→ schema `civic`, `version_table_schema=civic`), `packages/emergency/migrations` (→ schema `emergency`, `version_table_schema=emergency`).
- Migrations run as the admin login in one-shot compose jobs (`migrate-identity`, `migrate-civic`, `migrate-emergency`) in the **default** profile; each service `depends_on` its job with `condition: service_completed_successfully`, so `docker compose up` migrates first. Seed jobs (`seed` for civic config, `seed-identity` for staff/demo users) are idempotent and also run on every `up`. Services never run DDL.
- Roles, databases, extensions, schemas and default grants come from `infra/postgres/init/` (first boot only).
- **One new revision per PR**, created *after* rebasing on `dev`. CI runs `alembic heads` per package and fails on multiple heads. Never edit a merged revision — add a new one.
- Types: UUID PKs (`gen_random_uuid()`), `TIMESTAMPTZ` (UTC), PostgreSQL enums for states, GiST indexes on geography columns, partial unique indexes exactly as `architecture.md` §4.1–4.3 (SAD Tables 3.15–3.17).

### 4.5 Streams & events
- Envelope fields: `type`, `v`, `producer`, `trace_id`, `occurred_at`, `data` (JSON). Use `citypulse_common.streams`.
- Consumers are **idempotent** and `XACK` **only after the DB commit**. After 5 failed deliveries → move to `<stream>.dlq` (7 days, `MAXLEN ~10000`). Use `XAUTOCLAIM` for stuck messages.
- Consumer groups are created idempotently at worker start (`XGROUP CREATE … 0 MKSTREAM`, start id `0`, ignore `BUSYGROUP`) — D-M3-24.
- Emergency archive events always carry `seq` + alert snapshot; upsert parent with `WHERE last_event_seq < :seq` (D4-6). `CALL_REQUESTED` / `CALL_STATUS` keep the SAD payloads; WebRTC adds nothing to the archive except `details.reason` on `NO_ANSWER`/`FAILED`.
- SOS intake writes in **one `MULTI … EXEC`** (D7-1).

---

## 5. API contract rules (SAD Section 4)

- **Base paths (no version segment, D6-1):** `/api/identity/*`, `/api/civic/*`, `/api/emergency/*`, WebSockets `/ws/emergency/{id}/track` and `/ws/emergency/console`. Breaking change → `/api/v2/...` + ADR.
- **JSON:** `snake_case`; ids = UUID strings; times = UTC ISO 8601 with `Z`; coordinates = `{ "lat": 30.0444, "lng": 31.2357 }`.
- **Auth:** `Authorization: Bearer <access JWT>` (RS256). Access 15 min, refresh 30 days rotating; refresh reuse revokes all (D6-2). Services verify locally with cached JWKS from `GET /api/identity/.well-known/jwks.json` (ADR-008). Claims: `sub`, `role` (CITIZEN | DISPATCHER | WORKER | MANAGER), `kyc_status`, `phone`, `iss=citypulse-identity`, `aud=citypulse`. Use `citypulse_common.auth` (`current_principal`, `require_roles`, `require_kyc_verified`). Guard error codes (D-M3-18): 401 `AUTH_REQUIRED` (no token, with `WWW-Authenticate: Bearer`), 401 `TOKEN_INVALID`, 401 `TOKEN_EXPIRED`, 401 `TOKEN_REVOKED` (refresh reuse), 403 `AUTH_ROLE_FORBIDDEN`, 403 `KYC_REQUIRED`.
- **Status codes:** `401` missing/invalid token · `403` wrong role · `404` · `409` illegal state transition / duplicates · `422` validation & business rule (e.g., `OUTSIDE_GEOFENCE`) · `202` async intake · `429` rate limit · `503` dependency down (SOS app → direct-dial screen).
- **Idempotency:** `Idempotency-Key` header required on `POST /api/civic/tickets` and `POST /api/emergency/sos`. Redis value `{receipt_id|emergency_id, body_hash}`; same key + different body → `422` (D6-10).
- **WebSockets:** first frame must be `{"type":"auth","token":"…"}` within 5 s, never a token in the URL (D6-5). Client rules (as built, Phase 4 — architecture §19.12):
  - `1013` = try again later (slow consumer, Redis down at connect, signing keys not loaded): reconnect with back-off, **never** sign out. `4401`: refresh the token once, then reconnect. `4403`/`4404`: stop; the app re-reads `GET /mine/active`. `4000`: alert final, stop tracking.
  - A gateway `429` on the WebSocket handshake is a network error: back off and retry.
  - `ack`: one per frame that crossed a multiple of 5, carrying that frame's newest `seq`; cut the buffer up to it.
  - Resend buffered GPS **only after `ready`**, as `gps_batch` chunks of ≤ 50 with `seq > ready.last_seq`; never resend on a live connection (the trail has no dedup). One invalid point drops the whole batch, so clean points before buffering (`acc` 0–10 000 or absent, valid lat/lng, `ts` UTC with `Z`).
  - **Console feed (P6-07):** when the emergency service loses its `emergency:dispatch` subscription it closes every console socket once with `1013` ("dispatch feed lost"), and while the subscription is down it closes any new console socket with `1013` right after auth. Consoles treat this like any `1013`: reconnect with back-off and call `GET /active` once the socket is open, de-duplicating by alert id. The back-off resets only after a socket has stayed open about 5 s, so repeated refusals grow 0.5 s → 1 s → 2 s … up to 30 s.
  - Track sockets are **not** closed on a feed loss (P7 candidate).
- **FR-13 call (ADR-011):** `POST /api/emergency/{id}/call` → `202 {call_id}`. Signalling frames, all carrying `call_id`: server→citizen `call.incoming`; dispatcher→server→citizen `call.offer {sdp}`; citizen→server→dispatcher `call.answer {sdp}` or `call.reject`; both ways `call.ice {candidate}` and `call.hangup`; peers report `call.connected`; server→console `call.updated {status}`. ICE config is returned to both peers from `WEBRTC_ICE_SERVERS`. **There is no Twilio webhook.**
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
  `code` values come from SAD Tables 4.10–4.11 (e.g., `ACTIVE_WORK_ORDER_EXISTS`, `CREW_INACTIVE`, `NOT_ASSIGNED_CREW`, `PHOTO_TOO_OLD`, `DISPUTE_EXISTS`, `DISPUTE_ALREADY_DECIDED`). Shared codes (D-M3-14, D-M3-26): `VALIDATION_FAILED` (request validation — not `VALIDATION_ERROR`), `NOT_FOUND`, `METHOD_NOT_ALLOWED`, `HTTP_ERROR` (framework errors), `INTERNAL_ERROR` (500, never shows internals), `SERVICE_UNAVAILABLE` (503, `retryable: true`, e.g. a stream publish failed). `errors[].field` is the bare field path, parts joined with `.` (`password`, `home.lat`, `Idempotency-Key`); `errors[].code` may name a field-level reason (`ALREADY_USED`). `type` = `https://citypulse.local/problems/<kebab-code>`. Use `citypulse_common.problems` — never return FastAPI's default `{"detail": …}`.
- **OpenAPI:** each service serves OpenAPI 3.1 at `/api/<service>/openapi.json`. `make openapi` exports to `docs/api/openapi-<service>.json`; CI fails if the committed file is stale. Every route has `summary`, `tags`, response models, and documented error responses.
- **Health:** `GET /healthz` on port 8000 inside each container (not routed by the gateway).

---

## 6. Security rules
- Secrets come from Docker secrets files (`/run/secrets/<name>`) or env; generated by `make keys` into `infra/secrets/` (gitignored). Team-shared secrets live in a private `.txt` file kept **outside** the repo folder.
- JWT private key → identity only. AES-256 + HMAC keys → worker only. SMS gateway credentials → worker only. FCM service account (`infra/secrets/fcm-service-account.json`, mounted as secret `fcm_service_account`) → worker only. Storage creds → identity, civic, emergency, worker.
- Presigned URLs: 15 min, signed **locally** (no network call), key prefix must embed the caller's `sub` (or alert id) and be re-checked when the key is submitted (ADR-005). Sign with `STORAGE_PUBLIC_ENDPOINT` (what the phone/browser can reach), not the internal Docker hostname.
- Every presigned GET of a KYC document writes `identity_db.audit_log`.
- **Call signalling (ADR-011):** relay a `call.*` frame only if its `call_id` belongs to that alert, the console sender is the dispatcher who started the call, and the app sender is the alert's reporter. Never log SDP or ICE candidates (they contain IP addresses). Frame size limit 16 KB.
- **Call frames as built (Phase 4, architecture §19.12):** the server can push `call.updated` / `call.reject` / `call.hangup` for a new call **before** the `202` of `POST /{id}/call` reaches the console. The console buffers frames for that alert while the POST is in flight and replays them once the `202` names the call; a call that already ended sends no offer, no ICE, no hangup, and releases the mic. A relayed `call.reject` counts as the citizen's hangup; every other terminal status sends `call.hangup {reason}` to each side that did not end the call (kernel `call_state` from P4-06). The RINGING deadline (30 s) counts from `call_requested_at`. With `VOICE_PROVIDER=fake` the app gets **no** `call.incoming`; consoles only see the `call.updated` timeline. An incoming call opens the app's status screen from any tab.
- **Nominatim (ADR-012):** send `User-Agent: CityPulse-7SE2/<version> (<contact email>)`, max 1 request/second for the whole app, cache results; never send user ids or phone numbers.
- Validate every input with Pydantic; SOS body < 10 KB (reject larger with 413/422 per SAD).

---

## 7. Frontend rules

### 7.1 Shared
- **Design System is mandatory:** `docs/design/DESIGN_SYSTEM.md`. Use generated tokens only — no raw hex colours, no ad-hoc font sizes, no spacing outside the 4-pt scale. Status badges must use the shared status vocabulary (icon + label + colour).
- Icons: Phosphor only (`phosphoricons_flutter` / `@phosphor-icons/react`). Fonts: bundled IBM Plex Sans / Sans Arabic / Mono (Flutter `assets/fonts/`; web via `@fontsource`).
- Show problem+json `title`/`detail` to users in plain language; offer retry only if `retryable: true`. Honour `Retry-After` on `429`/`503` (mobile `Problem.retryAfter`; web reads the header) and show "wait N s".
- Directional layout (RTL-safe). All user-visible strings go through l10n (`intl` ARB / i18n JSON), English first.
- Maps show "© OpenStreetMap contributors" attribution (keep the style's attribution control visible).

### 7.2 Flutter (`frontend/mobile`) — one app, role-based
- Structure: `lib/app/` (app, router, env) · `lib/core/` (design_system, network, auth, realtime, location, media, notifications, call, l10n, utils) · `lib/features/<feature>/{data,domain,presentation}`.
- Dependency rule: `presentation → domain ← data`. `domain` is pure Dart (no `flutter`, `dio`, `riverpod`, `flutter_webrtc` imports). Checked by `tool/check_layers.sh` in CI.
- State: Riverpod (code-gen notifiers). Routing: `go_router` with a redirect guard:
  - no session → `/login`; `WORKER` → `/crew`; `CITIZEN` + `kyc_status != VERIFIED` → `/onboarding` **but `/sos` is always reachable** (D6-3); `DISPATCHER`/`MANAGER` → "Use the web console" screen.
- HTTP: `dio` + auth interceptor (refresh on 401 once, then logout). DTOs: `freezed` + `json_serializable`, field names identical to `docs/api/*.json`.
- Config via `--dart-define-from-file=env/<flavor>.json` (`API_BASE_URL`, `WS_BASE_URL`, `MAP_STYLE_URL`). Never hard-code URLs. There are no map tokens.
- Firebase: `android/app/google-services.json` is **gitignored**. The Gradle `google-services` plugin is applied only if the file exists, and the app skips Firebase init when it is missing (push then disabled), so the app and CI build without it.
- Media: compress to max 1920×1080, quality 80 (~400 KB) before upload; upload with presigned `PUT` through `core/media/presigned_uploader.dart` (own Dio, no auth header); completion/dispute photos from the **in-app camera only** (no gallery). Camera: **one controller per flow** — swap frame handlers on the same stream, await the old lens's `dispose()` before opening another, release on `inactive` / reopen on `resumed` (P2-05 rules).
- Digits: phone and code inputs convert Arabic-Indic / Persian digits to ASCII before sending (the server accepts ASCII only). `tool/check_layers.sh` checks `domain/` folders at any depth.
- Location: SOS tracking uses a foreground service, 3 s interval, reconnect with `gps_batch`. Reject mock locations where Android reports them (R-11).
- Call (ADR-011): `core/call/` wraps `flutter_webrtc` (audio only, `RECORD_AUDIO` permission); the SOS status screen shows an incoming-call sheet on `call.incoming`.

### 7.3 React (`frontend/web`)
- Structure: `src/app` (providers, router, layouts) · `src/pages` · `src/features/<feature>/{api,model,ui,index.ts}` · `src/entities` · `src/shared/{design-system,api,realtime,auth,map,call,lib}`.
- Import direction: `app → pages → features → entities → shared`. Features never import other features (compose them in pages). Enforced by `eslint-plugin-boundaries`.
- Server state: TanStack Query. Live emergency state: a small Zustand store fed by `/ws/emergency/console` (apply `alert.updated` only if `seq` is newer).
- API types generated from `docs/api/openapi-*.json` with `openapi-typescript` (`npm run gen:api`); never hand-write response types.
- Maps: MapLibre GL JS via `react-map-gl/maplibre`, style from `VITE_MAP_STYLE_URL`. Styling: Tailwind v4 with the token CSS variables; headless primitives (Radix) restyled to the Design System.
- Call: `shared/call/` uses the browser `RTCPeerConnection` + `getUserMedia({audio:true})`. Works on `http://localhost` (secure context) or HTTPS; not on a plain-HTTP LAN IP.
- Dev server proxies `/api` and `/ws` to the gateway (`http://localhost:8080`).

---

## 8. Testing & verification (every task)

| Layer | Must have | Command |
|---|---|---|
| Backend unit | Domain rules & state machines (pure, fast) | `cd backend && uv run pytest packages/<pkg>/tests -q` |
| Backend API | Controllers with test client, problem+json shape, auth 401/403 | same |
| Integration (cross-boundary) | API → Redis Stream → worker → PostgreSQL with testcontainers | `cd backend && uv run pytest tests/integration -q` |
| Static | `uv run ruff check . && uv run ruff format --check . && uv run mypy packages && uv run lint-imports` | |
| Flutter | `dart format --set-exit-if-changed . && dart run build_runner build && flutter analyze && flutter test --exclude-tags golden && bash tool/check_layers.sh` (format **before** codegen; goldens are local-only: `flutter test --tags golden`) | in `frontend/mobile` |
| Web | `npm run lint && npm run typecheck && npm test -- --run && npm run build` | in `frontend/web` |
| Stack | `docker compose up -d --build && make smoke` (health + one request per service) | repo root |

Write tests in the same PR as the code. Do not delete or skip failing tests to get green; report them.
**Windows note:** in Git Bash/PowerShell `python3` may not exist — use `uv run python …` (preferred) or `py …`. CI runs on Linux.

**Phase 6 targets** (repo root):
- `make contract` — contract table vs OpenAPI + role matrix (no Docker).
- `make security` — QA 5.3 live checks (stack up; reads the demo card number from the untracked `local/kyc-demo/national_id.txt`; never commit it).
- `make e2e` — E1–E4 through the gateway (stack up). `make resilience` — F1–F4 fault runs (asks before `make reset`, wipes local data).
- `make dlq-list s=<stream>` / `make dlq-replay s=<stream> [id=<id>]`.
- `make keys` — also creates `infra/secrets/minio_kms_secret_key` (idempotent: only missing keys). **Required once before the next `docker compose up` after P6-04**; without it MinIO refuses to start and `docker compose logs minio` says what to run.
- Live checks: answer `make reset` with `printf 'reset\n' | make reset` (typing the answer fails in agent shells).

**Phase 7 targets** (repo root, local stack only — each refuses the demo stack via `infra/scripts/require-local-stack.sh`):
- `make load-qa51`, `make probe-analytics` (QA 5.1), `make load-qa52` (QA 5.2), `make qa55` (QA 5.5 observer; `ARGS="--auto-go"` for an automated console run), `make qa54-stats ARGS="--since <UTC ISO>"` (QA 5.4, read-only), `make e2e-web` (Playwright). A new target that signs in on a live stack needs the `require-local-stack` prerequisite **and** `@$(WITH_SEED_PASSWORD)`.
- **Fresh clone:** `cd backend && uv sync --all-packages --frozen` once before the backend suites (`uv run` alone syncs only the workspace root).
- **Run order:** `make security` needs fresh data — run it right after `printf 'reset\n' | make reset`, never after `make e2e-web` (its set-password spec leaves `RESET` OTP rows for a seeded number).
- **Mobile integration tests:** `make android-ports`, `adb emu geo fix 31.2357 30.0444`, then `bash integration_test/support/run_flows.sh <flow> 3` in `frontend/mobile` (it runs `grant_permissions.sh` after each install and extracts screenshots from the log; it never retries).

---

## 9. External services in development (provider switches)

| Env var | Values | Default (local + CI) | Demo (`compose.demo.yaml`) | Notes |
|---|---|---|---|---|
| `SMS_PROVIDER` | `console` \| `android_gateway` | `console` | `android_gateway` | `console` logs `OTP for +20…: 123456` from the worker **only when `APP_ENV=local`**. Gateway needs `SMS_GATEWAY_URL`, `SMS_GATEWAY_USERNAME`, `SMS_GATEWAY_PASSWORD` (ADR-012) |
| `VOICE_PROVIDER` | `fake` \| `webrtc` | `fake` | `webrtc` | `fake` emits `CALL_STATUS` RINGING → IN_PROGRESS → COMPLETED on timers. `webrtc` relays `call.*` frames (ADR-011) |
| `WEBRTC_ICE_SERVERS` | JSON list | `[{"urls":"stun:stun.l.google.com:19302"}]` | same (+ optional TURN) | Same-network devices need no TURN |
| `PUSH_PROVIDER` | `log` \| `fcm` | `log` | `fcm` | `fcm` reads `/run/secrets/fcm_service_account` |
| `GEOCODER_PROVIDER` | `fake` \| `nominatim` | `fake` (CI) · `nominatim` locally if `NOMINATIM_CONTACT_EMAIL` is set | `nominatim` | 2 s timeout, 1 retry, breaker, 1 req/s bucket, Redis cache 7 days |
| `MAP_STYLE_URL` / `VITE_MAP_STYLE_URL` | URL | `https://tiles.openfreemap.org/styles/liberty` | same | Public, not a secret |
| `STORAGE_ENDPOINT` | `http://minio:9000` | `http://minio:9000` | same | Internal endpoint for **server-side** object reads (worker `kyc.verify`, later civic/emergency checks). Never put it in a URL given to a client |
| `STORAGE_PUBLIC_ENDPOINT` | e.g. `http://localhost:9000` | `http://localhost:9000` | laptop LAN IP or tunnel URL | Use `adb reverse tcp:9000 tcp:9000` for Android |
| `PUBLIC_BASE_URL` | tunnel URL | empty | set only when the `tunnel` profile is used | Cloudflare Quick Tunnel (ADR-013) |
| `SEED_USER_PASSWORD` | string | public local default in `compose.yaml` | **private, required** — `make demo` / `make tunnel` refuse an empty or default value (P7-08) | Kept in the offline secrets file; never printed, never committed |
| `POSTGRES_HOST_PORT` / `REDIS_HOST_PORT` | port | `5432` / `6379` | not published | Dev override only, bound to `127.0.0.1`. Set in your local `.env` if a native PostgreSQL/Redis already uses the port (e.g. `55432`) |

Never call a live external service from automated tests. Use fakes, `respx`/`httpx` mocks for Nominatim and the SMS gateway, and the fake voice provider. **One exception (D-M3-37):** the manual Playwright suite (`make e2e-web`, not in CI) loads the live OpenFreeMap style and tiles; no spec asserts on tile content.

---

## 10. Git, commits & pull requests

- **Branch:** exactly the one in your Task Prompt, created from `origin/dev`. Rebase on `origin/dev` before you finish (`git fetch origin && git rebase origin/dev`). Never push to `dev`/`main`, never force-push a shared branch.
- **Commit message:** Conventional Commits + task id — `type(scope): imperative summary [TASK_ID]`. Types `feat fix test refactor docs chore build ci perf`; scopes `identity civic emergency worker common gateway infra db mobile web tokens docs load`.
- **Author = the member.** Commits use the member's own `git config user.name` / `user.email` (verified on GitHub), so the M3 contribution table is correct.
- **No AI attribution (D-M3-17, hard rule):** do **not** add `Co-Authored-By:` / `Co-authored-by:` trailers that name an AI tool or bot (Claude, Anthropic, Cursor Agent, Copilot, Gemini, Antigravity, Codex, …), "Generated with …" / "🤖" footers, or `Claude-Session:` / session URLs — not in commits, not in PR titles or bodies. Claude Code is configured for this in `.claude/settings.json` (`attribution`); Cursor and Antigravity must follow this rule by hand. CI job **`no-ai-attribution`** fails the PR if any commit or the PR text contains one; fix it with `git rebase -i` (member) or by re-committing, never by force-pushing `dev`.
- **CI must be green before merge.** Paste the PR's check results (`backend`, `web`, `mobile`, `tokens`, `agent-docs`, `protected-docs`, `no-ai-attribution` — whichever ran) in report §4. A red check is never "unrelated"; report it instead.
- **One migration revision per migration-owning PR**, generated after rebasing; lockfiles: take `dev`'s version on conflict and re-lock.

---

## 11. Local setup notes (Phase 1, P1-06)

- **Secrets first.** Run `make keys` **before the first** `docker compose up`. If `compose up` ran first, Docker created **directories** at the missing secret paths in `infra/secrets/`; re-run `make keys` (it now removes empty ones, and stops on a non-empty one). `make up` refuses to start while a secret named in `compose.yaml` is missing, empty or a directory.
- **Mobile generated code.** `lib/core/l10n/gen/` and `*.g.dart` are gitignored: run `flutter pub get && dart run build_runner build` in `frontend/mobile` after every pull.
- **WebSocket frames and close codes** are in SAD **Table 4.6** (tracking channel `/ws/emergency/{id}/track`, with the close codes) and **Table 4.7** (dispatcher feed `/ws/emergency/console`). Table 4.10 holds only the REST problem-code families.
- **Hardware (D-M3-22).** The Docker stack plus an Android emulator needs about **16 GB RAM**. On an 8 GB laptop (David) **never run both at once**: the agent verifies with unit/widget tests on fakes, `dart format`, `flutter analyze`, `dart run build_runner build` and `bash tool/check_layers.sh`, and writes the live checklist into report §4b as **"pending — live check by Shahd"**. Shahd checks out the PR branch on her laptop, runs the stack + emulator steps, and pastes the results into §4b (a follow-up commit by David, or a PR comment that David copies in) before the PR is merged. A USB phone with `adb reverse tcp:8080 tcp:8080` and `adb reverse tcp:9000 tcp:9000` is the fallback for anyone else short on RAM. **Youstina's laptop is also 8 GB** (2026-12-08): the same rule applies to her mobile/web tasks; Docker alone (backend + integration tests) is fine on 8 GB.
- **Android `flutter_foreground_task`:** never set `stopWithTask` in `ForegroundTaskOptions` (it stops the service on any app switch). The manifest's `android:stopWithTask="true"` is the only switch: swiping the app away stops tracking, switching apps does not.
- **RTL icons:** use the direction-matched Phosphor icon once (`caretRight`, `arrowLeft`); never pick left/right by text direction yourself (Flutter and the browser mirror them).
- **Compose project name is fixed** (`name: citypulse` in `compose.yaml`): a second checkout on the same machine uses the **same volumes**. Use `COMPOSE_PROJECT_NAME=<other>` for a side-by-side clone, or `docker compose down -v` in the old checkout first (deletes its data).
- **Redis unhealthy with "cannot create /tmp/redis.conf"** (checkouts before P1-06): run `docker compose down && docker compose up -d`. P1-06 gives the redis service a fresh `tmpfs` `/tmp` on every start, so restarts no longer hit this.

---

## 12. Phase 2 notes (kickoff, 2026-12-06)

- **Presigned URLs:** `citypulse_common.presign` is implemented in **P2-02** (local SigV4, 15 min, `STORAGE_PUBLIC_ENDPOINT`). Civic (P3-01) and emergency (P4-01) reuse it; do not write a second signer.
- **Identity contract clarifications** (OTP limits and hashing, `RESET` for unknown phones, staff passwords via OTP `RESET`, KYC record life, `kyc.verify` check order, dead-lettered KYC → `ID_UNREADABLE`, notify templates, identity Redis keys) are in `docs/project/architecture.md` **§15** (D-M3-25). Treat §15 as part of the contract.
- **Presigned uploads from clients:** the `PUT` to storage goes **without** the `Authorization` header (use a plain HTTP client, not the API client with the auth interceptor), with exactly the `headers` the service returned.
- **Notify jobs:** producers only name a template and its params (`notify.sms` / `notify.push` v1, SAD Table 4.8). The worker renders the text. Never put a phone number in `params`, and never log `params` of an OTP message.
- **Real ID cards never enter the repo, tests, fixtures, screenshots or chat.** Tests use the synthetic cards in `infra/seed/sample-images/`; live face-match demos use a demo card made with the P2-02 tool from a consenting teammate's own photo, written to the gitignored `local/` folder.
- **Phase 2 as-built (D-M3-26, architecture §16):** `RESET` for an unknown phone stores a never-sent OTP row so the limits apply to every number; OTP tries are counted before verification; `kyc.verify` re-reads a just-submitted record 5 × 0.5 s; selfie-copy guard → `LIVENESS_FAILED`. Worker runtime hooks for later consumers: `raise PermanentError` (dead-letter now), `Consumer(on_dead=…)` (turn a dead letter into a user-visible failure), `Consumer(scrub=…)` (redact the dead-letter copy). New notify templates go into `worker/identity/notify/templates.py`; the name constants sit next to the producer.

---

## 13. Phase 3 notes (kickoff, 2026-12-07)

- **Contract:** civic intake rules are in `docs/project/architecture.md` **§17** (D-M3-27): media keys `uploads/{sub}/{uuid}.jpg` (object `civic-media/` + key in bucket `media`), idempotency + receipt in one atomic Redis step, `503 INTAKE_UNAVAILABLE`, worker order of checks, geohash-7 3 × 3 advisory locks at READ COMMITTED, merge/new-ticket rules, push templates `REPORT_ACCEPTED|REPORT_MERGED|REPORT_FAILED`, read shapes, visibility. Treat §17 as part of the contract.
- **Shared civic kernel (P3-01 part A, merged first):** `civic.domain.{tickets,geo,media,intake,receipts,ports}` and `civic.adapters.{geo_queries,receipt_store}`. The nearby API and the worker use the **same** 30 m query function; never write a second one.
- **`citypulse_common.idempotency`** (body hash + record codec) is filled in P3-01 and reused by P4-01. Uvicorn access lines carry the path only (no query string) from P3-01 on.
- **Spatial tests** build points with PostGIS `ST_Project` (geodesic), never with "metres ÷ 111 000"; the 30 m boundary is tested at 29 m and 31 m.
- **David (8 GB, D-M3-22):** P3-03 is verified offline; Shahd or Moaz runs the live stack + emulator check and fills report §4b before merge.
- **Phase 3 as-built (D-M3-28, architecture §18):** a task that changes a service's OpenAPI regenerates and commits **both** `docs/api/openapi-<service>.json` (`make openapi`) and `frontend/web/src/shared/api/generated/openapi-<service>.ts` (`npm run gen:api`). Clients wait `max(back-off step, Retry-After)` (cap 30 s) on `503` and resend with the same `Idempotency-Key`; the retry button stays disabled while "wait N s" shows. Second VERIFIED demo citizen: Nour `+201000000011` (from P3-06).

---

## 14. Phase 4 notes (kickoff, 2026-12-07)

- **Contract:** `docs/project/architecture.md` **§19** (D-M3-29) — sub-type codes + default priority, alert-hash fields, `emergency:active:{user_id}`, intake `WATCH` + one `MULTI` (D7-1), lifecycle rules, `AlertView` (never `reporter_phone` or `reporter_id`), archive event `detail` shapes, the `emergency:dispatch` message, WebSocket rules, call frames and call status timers. Treat §19 as part of the contract.
- **Emergency kernel (P4-01 Part A, merged first):** `emergency.domain.{alerts,emergency_state_machine,call_state,events,dispatch,ports}` and `emergency.adapters.realtime.{keys,codec,redis_client,alert_store}`. Every durable change goes through `AlertStore.mutate` (one `WATCH`/`MULTI` with `seq`, events and dispatch messages); never write the alert hash or `XADD emergency.archive` anywhere else. The `realtime/` package is the only Redis code in the emergency service (D5-4).
- **The emergency service never writes PostgreSQL** (D4-6). History and calls in PostgreSQL come only from the `emergency.archive` consumer (`emergency_archive` login).
- **Shared emergency files:** `emergency/main.py` (each task adds only its own router/background-task lines), `docs/api/openapi-emergency.json` + `frontend/web/src/shared/api/generated/openapi-emergency.ts` (regenerate after rebasing; take `dev`'s copy on conflict and re-export). `emergency/config.py` belongs to the kernel.
- **Never log** SDP, ICE candidates, `reporter_phone`, tokens or full GPS trails with user ids. Log alert ids, frame types and counts only.
- **Hardware (D-M3-22):** David's P4-04 (web) is verified with mocks, Vitest, `typecheck`, `lint` and `build` only; Moaz runs the live console check against Docker (Shahd as backup) and fills report §4b before merge.
- **Exception (P4-02):** the signal-lost sweep (`emergency/adapters/realtime/signal.py`) sets and clears the alert-hash field `signal_lost` outside `AlertStore.mutate`, with a compare-and-set in its own `MULTI` that also `PUBLISH`es `signal.lost` / `signal.back` on `emergency:dispatch`. It never bumps `seq` and writes no archive event. No other code writes the alert hash outside `mutate`.
- **Phase 4 as-built** (D-M3-30) is in architecture **§19.12**; follow-ups for M4 in **§19.13**. The SOS send flow caps its retry wait at 10 s; every other client keeps 30 s (§13).

---

## 15. Phase 5 notes (kickoff, 2026-12-08)

- **Contract:** `docs/project/architecture.md` **§20** (D-M3-31) — the workflow kernel, the transition table (SAD Table 1.3), check order and codes for every Workflow/Feedback endpoint, `WorkOrderOut`/`WorkOrderItem`/`DisputeOut`/`DisputeItem` shapes, reassignment, the resolving work order, the two worker timers, the Phase 5 push templates and the manager dispute badge. Treat §20 as part of the contract.
- **Workflow kernel (P5-01 Part A, merged first):** `civic/domain/{ticket_state_machine,workflow}.py`, the Phase 5 names in `civic/domain/notifications.py`, `civic/adapters/workflow_repository.py`. Every ticket status change (API and worker) goes through `TicketTx.move` (`FOR UPDATE` lock, `UPDATE … WHERE status = :expected`, one history row in the same transaction). Never write `tickets.status` anywhere else. Extend the kernel by **subclassing in your own files** (§20.1), never by editing the kernel files after Part A is merged.
- **Pushes after commit:** collect pushes in `PushOutbox` during the transaction and publish after `COMMIT`; a Redis error there is logged and does not fail the request. Never put a phone number or a name in push `params`.
- **Shared civic files:** `civic/main.py` and `civic/api/deps.py` (each task adds only its own wiring/dependency lines), `docs/api/openapi-civic.json` + `frontend/web/src/shared/api/generated/openapi-civic.ts` (regenerate after rebasing; take `dev`'s copy on conflict and re-export). `worker/identity/notify/templates.py` gets the Phase 5 texts from **P5-02 only**.
- **Live photos (completion, dispute):** in-app camera only, never the gallery; reuse `core/media/report_camera.dart` and `presigned_uploader.dart` without editing them. The crew completion photo needs a fresh GPS fix (≤ 10 s) and is blocked on a mock location (R-11).
- **As built (D-M3-32, architecture §20.9):** lock the ticket `FOR UPDATE` before the work order. Phase 5 push names live in `WORKFLOW_TEMPLATES` (`ALL_TEMPLATES` = both sets). Confirm, dispute and crew actions carry no `Idempotency-Key`: a client **resend** answered `409 TICKET_INVALID_TRANSITION` whose `current_status` equals the action's target (or `409 DISPUTE_EXISTS` on a dispute resend) counts as success; on a first send both are errors.
- **Hardware (D-M3-22):** David's P5-05 (web) is verified with mocks, Vitest, `typecheck`, `lint` and `build` only; **Shahd** runs the live console check (Moaz as backup) and fills report §4b before merge. Youstina's P5-02 is backend + worker: Docker alone is fine on her laptop, no emulator needed.

## 16. Phase 6 notes (kickoff, 2026-12-10)

- **Contract:** `docs/project/architecture.md` **§21** (D-M3-33) — config writes (departments, categories, zones, crews, members), analytics shapes and windows, console admin routes, hardening and evidence suites. Treat §21 as part of the contract. The only new route is `DELETE /api/civic/crews/{id}/members/{user_id}`; everything else is a SAD Table 4.4 row or an additive field named in §21.
- **Config rules:** `code` is set on create and never changed; no `DELETE` on departments/categories/zones/crews (deactivate with `PATCH {is_active: false}`); every config write adds one `civic.audit_log` row in the same transaction, with field **names** only in `details` (never a name, `display_name` or geometry). The category cache keeps D5-2 (60 s TTL, no explicit clear): never add a cache flush to make a test faster — QA 5.5 measures that delay.
- **Analytics:** read the materialized views (refreshed every 5 min by the worker, §20.5); only the heatmap with `from`/`to` reads `civic.tickets` live. Every analytics query runs with `SET LOCAL statement_timeout = '5s'`; a timeout answers `503 SERVICE_UNAVAILABLE`.
- **Web:** no new chart or map-draw dependency — bars are SVG/CSS, the zone editor uses MapLibre sources/layers. Admin pages live under `/admin/*` with one `AdminLayout`; each task adds only its own lines to `router.tsx`, `pages/admin/adminRoutes.tsx`, `pages/admin/adminNav.ts` and the i18n files. The console language switch (P6-02) sets `lang` + `dir` on `<html>`; build every new screen RTL-safe (logical CSS properties, direction-matched icons).
- **Staff data in the console:** staff phone numbers are shown to the manager only; never put them in a URL, a TanStack query key, a log line or an error toast.
- **Tests that run against the live stack** (`backend/tests/e2e`, `tests/resilience`, `tests/security`) are marked so CI and `pytest packages` skip them; they read `CP_BASE_URL` (default `http://localhost:8080`) and use only seeded demo accounts. They never print a token, a phone number or a presigned URL.
- **Hardware (D-M3-22):** David's P6-01 is backend: Docker alone is fine (testcontainers, `docker compose up`), **never** the emulator; if the laptop freezes, stop the stack and verify with the testcontainers suites, leaving the gateway rows of §4b to Moaz. Youstina's P6-03 (web) is verified offline (Vitest, typecheck, lint, build); **Moaz** runs the live console check into report §4b before merge.
- **Phase 6 as built (D-M3-34, architecture §21.5; follow-ups §21.6):**
  - **FCM errors (P6-04 R7):** `DEAD_TOKEN_ERRORS = {UnregisteredError, SenderIdMismatchError, NotFoundError}` delete the token. `InvalidArgumentError` (malformed message or token) is skipped with a warning — no retry, no dead letter, and the token is never logged.
  - **Problem `instance` (P6-04 R6):** routes with a secret path parameter (`/api/identity/me/devices/{fcm_token}`) report the route template, never the real path.
  - **Insert-only tables (P6-04 R4):** runtime logins cannot `UPDATE`/`DELETE` `audit_log` (×3), `ticket_status_history`, `emergency_status_history`, or write `alembic_version`. Never add code that does.
  - **Web spacing (P6-02):** only Design-System token sizes exist; Tailwind sizes outside them, such as `h-96`, produce nothing, and no test catches that (the guard test rejects only arbitrary values such as `w-[320px]` and raw hex).

---

## 17. Phase 7 notes (kickoff, 2026-12-14 — D-M3-35)

- **Contract:** `docs/project/architecture.md` **§22** — evidence layout, QA 5.1/5.2/5.4/5.5 methods, E2E suites, README/conformance/diagram rules, Gate G8. Phase 7 adds **no** endpoint, table, column, enum, state, error code, stream or WebSocket frame; product code changes only for the polish items in §22.9. A finding that needs more goes to report §9.
- **Team:** only Moaz and Shahd run Phase 7 tasks (lanes Moaz P7-01 → P7-03 → P7-06, Shahd P7-02 → P7-04 → P7-05). Each task file names the files it owns; never edit another task's files.
- **Evidence files** (`docs/m3/qa/<folder>/`): `results.md` + raw JSON per run + aggregated CSV + `graphs/*.png` made by a committed script (`uv run --with matplotlib python …`, no lockfile change). Every `results.md` records the commit SHA, laptop, Docker resources and exact command, and ends with **"For the M3 PDF"** and **"For M4 (ATAM)"** sections. Report every run, failed ones included. Never write a token, phone number, presigned URL, stream payload, National ID number, face photo or a tester's real name; QA 5.4 testers are P1..Pn.
- **Do not tune for the test:** never change a timeout, TTL, limit, threshold or cache rule to make a QA number look better (the category cache stays 60 s — QA 5.5 measures it). If a target is missed, report the measured number and the reason.
- **Quiet laptop:** an evidence run is the only load, e2e suite or emulator session on that laptop while it runs (they share the gateway's per-IP limits and the demo accounts).
- **Load users (QA 5.1):** only through `python -m identity.cli load-citizens` on a local stack; it refuses `APP_ENV=demo` and is never added to the seed manifest.
- **Playwright** (`frontend/web/e2e/`, `npm run test:e2e`) and **Flutter `integration_test`** run locally against the stack; they are not part of Vitest, web CI or mobile CI.
- **Docs outside the protected list** that Phase 7 tasks write: `README.md` (P7-05), `docs/m3/CONFORMANCE.md` (P7-05), `docs/diagrams/**` (P7-05), `docs/m3/qa/**` (each task its own folder). Protected docs (rule 3) still change only in the architect's wrap-up PR.
- **QA 5.5 / QA 5.4 labels (D-M3-36):** the evidence is automated — QA 5.5 "automated console run (Playwright)", human operator time NOT MEASURED; QA 5.4 "automated API walkthrough (not a usability study)", NOT MEASURED WITH USERS. Every doc, the M3 PDF and M4 keep these labels; never describe them as human or tester results.
- **Before `make demo` on a laptop that ran load tests:** `docker compose down -v` (load users keep the public default password, §22.11 #5).
- **Phase 7 as built:** architecture §22.10; follow-ups and M4 debt §22.11. **M4 (ATAM) approved 2026-12-16:** architecture §23; the prioritized debt list is §23.1.
