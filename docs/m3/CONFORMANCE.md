# Architecture conformance: from the views to the code (M3)

This page maps every element of the architecture views (SAD Table 3.2 containers, Tables 3.4–3.6 components) to the code that implements it, and names the rule that stops the code from drifting away from the views. Every path below exists in the repository; `tests/conformance/check_conformance.py` checks that, and that every named import-linter contract exists:

```bash
uv run python tests/conformance/check_conformance.py      # repo root; exit 0 = every path and contract found
```

Layer names: **api** = Router & Auth Guard + controllers (FastAPI routers), **domain** = rules and ports in plain Python, **adapters** = the only code that touches PostgreSQL, Redis, storage signing or an external API (CLAUDE.md §4.1). Contract keys are the section names in `backend/.importlinter`.

## 1. Containers (C4 Level 2, SAD Table 3.2)

| # | C4 L2 element | Compose service | Code | Image / build |
|---|---|---|---|---|
| 1 | Mobile App | — (runs on the phone) | `frontend/mobile/lib` | Flutter APK, `frontend/mobile/pubspec.yaml` |
| 2 | Web Console | `gateway` (serves the static build) | `frontend/web/src` | built into the gateway image by `infra/nginx/Dockerfile` |
| 3 | API Gateway | `gateway` | `infra/nginx/nginx.conf`, `infra/nginx/conf.d` | `infra/nginx/Dockerfile` (nginx:1.30) |
| 4 | Identity & e-KYC Service | `identity` | `backend/packages/identity/src/identity` | `backend/packages/identity/Dockerfile` |
| 5 | Civic Workflow Service | `civic` | `backend/packages/civic/src/civic` | `backend/packages/civic/Dockerfile` |
| 6 | Emergency Realtime Service | `emergency` | `backend/packages/emergency/src/emergency` | `backend/packages/emergency/Dockerfile` |
| 7 | Background Worker | `worker` | `backend/packages/worker/src/worker` | `backend/packages/worker/Dockerfile` (with the `cv` extra) |
| 8 | Identity Database | `postgres` (database `identity_db`); job `migrate-identity` | `backend/packages/identity/migrations` | postgis/postgis:18-3.6; roles and databases from `infra/postgres/init/00-dbs-roles.sh` |
| 9 | Operations Database | `postgres` (database `citypulse_db`, schemas `civic`, `emergency`); jobs `migrate-civic`, `migrate-emergency`, `seed` | `backend/packages/civic/migrations`, `backend/packages/emergency/migrations` | postgis/postgis:18-3.6; PostGIS from `infra/postgres/init/01-extensions.sql` |
| 10 | Realtime Store | `redis` | `infra/redis/redis.conf` | redis:8.10 (AOF) |
| 11 | KYC Document Bucket | `minio` (bucket `kyc-private`); job `minio-init` | `infra/minio/init.sh` | pgsty/minio (pinned tag in `compose.yaml`) |
| 12 | Media Bucket | `minio` (bucket `media`); job `minio-init` | `infra/minio/init.sh` | pgsty/minio |

The one-shot jobs `seed-identity` (staff and demo users) and `seed` (civic configuration) read `infra/seed/seed_manifest.json`. The optional `tunnel` service (profile `tunnel`) is defined in `compose.demo.yaml` (ADR-013).

## 2. Components (C4 Level 3, SAD Tables 3.4–3.6) and worker modules

Every row is guarded by the `backend` CI job (step "Import contracts", `uv run lint-imports`). Shared plumbing used by all three API routers: `backend/packages/common/src/citypulse_common/auth` (JWT verify, roles), `backend/packages/common/src/citypulse_common/problems.py` (problem+json).

### 2.1 Civic Workflow Service (Table 3.4, Figure 5)

| Component | Module(s) | Layer | Guarded by |
|---|---|---|---|
| API Router & Auth Guard | `backend/packages/civic/src/civic/main.py`, `backend/packages/civic/src/civic/api/deps.py` | api (+ shared kernel) | `contract:2-service-layers`, `contract:6-common-is-shared-kernel` |
| Intake Controller | `backend/packages/civic/src/civic/api/intake.py` | api | `contract:2-service-layers`, `contract:3-api-no-persistence`; OpenAPI tag `Intake` |
| Workflow Controller | `backend/packages/civic/src/civic/api/workflow.py`, `backend/packages/civic/src/civic/api/crews.py` | api | `contract:3-api-no-persistence`; tag `Workflow` |
| Feedback Controller | `backend/packages/civic/src/civic/api/feedback.py` | api | `contract:3-api-no-persistence`; tag `Feedback` |
| Admin & Analytics Controller | `backend/packages/civic/src/civic/api/admin.py`, `backend/packages/civic/src/civic/api/analytics.py` | api | `contract:3-api-no-persistence`; tag `Admin & Analytics` |
| Media Controller | `backend/packages/civic/src/civic/api/media.py`, `backend/packages/civic/src/civic/adapters/media_signer.py` | api + adapters | `contract:3-api-no-persistence`; tag `Media` |
| Ticket State Machine | `backend/packages/civic/src/civic/domain/ticket_state_machine.py`, `backend/packages/civic/src/civic/domain/workflow.py` | domain | `contract:4-domain-is-pure` |
| Geo Rules | `backend/packages/civic/src/civic/domain/geo.py`, `backend/packages/civic/src/civic/domain/dedup.py`, `backend/packages/civic/src/civic/adapters/geo_queries.py` | domain + adapters (PostGIS) | `contract:4-domain-is-pure`, `contract:2-service-layers` |
| Event Publisher | `backend/packages/civic/src/civic/adapters/intake_publisher.py`, `backend/packages/civic/src/civic/adapters/notify_publisher.py`, `backend/packages/civic/src/civic/adapters/receipt_store.py`, `backend/packages/civic/src/civic/adapters/category_cache.py` | adapters (Redis) | `contract:2-service-layers` |
| Civic Repository | `backend/packages/civic/src/civic/adapters/intake_repository.py`, `backend/packages/civic/src/civic/adapters/ticket_queries.py`, `backend/packages/civic/src/civic/adapters/workflow_repository.py`, `backend/packages/civic/src/civic/adapters/work_order_repository.py`, `backend/packages/civic/src/civic/adapters/feedback_repository.py`, `backend/packages/civic/src/civic/adapters/admin_repository.py`, `backend/packages/civic/src/civic/adapters/analytics_queries.py` | adapters (PostgreSQL, login `civic_svc`) | `contract:2-service-layers`; separate DB login (§4) |

### 2.2 Emergency Realtime Service (Table 3.5, Figure 6)

| Component | Module(s) | Layer | Guarded by |
|---|---|---|---|
| API Router & Auth Guard | `backend/packages/emergency/src/emergency/main.py`, `backend/packages/emergency/src/emergency/api/deps.py`, `backend/packages/emergency/src/emergency/api/ws_auth.py` | api (+ shared kernel) | `contract:2-service-layers`, `contract:6-common-is-shared-kernel` |
| SOS Intake Handler | `backend/packages/emergency/src/emergency/api/sos.py`, `backend/packages/emergency/src/emergency/domain/intake.py`, `backend/packages/emergency/src/emergency/adapters/audio_signer.py` | api + domain + adapters | `contract:3-api-no-persistence`; tag `SOS Intake` |
| Live Tracking Handler | `backend/packages/emergency/src/emergency/api/track_ws.py`, `backend/packages/emergency/src/emergency/domain/tracking.py` | api (WebSocket) + domain | `contract:3-api-no-persistence` |
| Dispatcher Feed Hub | `backend/packages/emergency/src/emergency/api/console_ws.py`, `backend/packages/emergency/src/emergency/api/ws_hub.py`, `backend/packages/emergency/src/emergency/adapters/realtime/signal.py` | api (WebSocket) + adapters | `contract:3-api-no-persistence` |
| Lifecycle Controller | `backend/packages/emergency/src/emergency/api/lifecycle.py`, `backend/packages/emergency/src/emergency/domain/lifecycle.py` | api + domain | `contract:3-api-no-persistence`; tag `Lifecycle` |
| Call Controller | `backend/packages/emergency/src/emergency/api/call.py`, `backend/packages/emergency/src/emergency/domain/call_service.py`, `backend/packages/emergency/src/emergency/domain/call_state.py`, `backend/packages/emergency/src/emergency/adapters/voice_fake.py` | api + domain + adapters | `contract:3-api-no-persistence`; tag `Call` (in-app WebRTC, ADR-011) |
| Emergency State Machine | `backend/packages/emergency/src/emergency/domain/emergency_state_machine.py` | domain | `contract:4-domain-is-pure` |
| Realtime Gateway | `backend/packages/emergency/src/emergency/adapters/realtime` | adapters (the only Redis code, D5-4) | `contract:2-service-layers`, `contract:3-api-no-persistence` |
| History Reader | `backend/packages/emergency/src/emergency/adapters/history_reader.py` | adapters (PostgreSQL, SELECT-only login `emergency_svc`) | `contract:2-service-layers`; SELECT-only login (§4) |

### 2.3 Identity & e-KYC Service (Table 3.6, Figure 7)

| Component | Module(s) | Layer | Guarded by |
|---|---|---|---|
| API Router & Auth Guard | `backend/packages/identity/src/identity/main.py`, `backend/packages/identity/src/identity/api/deps.py` | api (+ shared kernel) | `contract:2-service-layers`, `contract:6-common-is-shared-kernel` |
| Onboarding Controller | `backend/packages/identity/src/identity/api/onboarding.py`, `backend/packages/identity/src/identity/api/kyc.py`, `backend/packages/identity/src/identity/domain/signup.py`, `backend/packages/identity/src/identity/domain/otp.py`, `backend/packages/identity/src/identity/domain/kyc.py`, `backend/packages/identity/src/identity/adapters/kyc_signer.py` | api + domain + adapters | `contract:3-api-no-persistence`, `contract:4-domain-is-pure`; tag `Onboarding` |
| Address Controller | `backend/packages/identity/src/identity/api/address.py`, `backend/packages/identity/src/identity/domain/address.py` | api + domain | `contract:3-api-no-persistence`; tag `Address` |
| Session Controller | `backend/packages/identity/src/identity/api/session.py`, `backend/packages/identity/src/identity/domain/session.py` | api + domain | `contract:3-api-no-persistence`; tag `Session` |
| Profile Controller | `backend/packages/identity/src/identity/api/profile.py`, `backend/packages/identity/src/identity/domain/staff.py`, `backend/packages/identity/src/identity/domain/devices.py` | api + domain | `contract:3-api-no-persistence`; tag `Profile` |
| Token Issuer | `backend/packages/identity/src/identity/adapters/token_signer.py` | adapters (private key, identity only) | `contract:2-service-layers` |
| Geocoding Client | `backend/packages/identity/src/identity/adapters/geocoder_nominatim.py`, `backend/packages/identity/src/identity/adapters/geocoder_fake.py`, `backend/packages/identity/src/identity/adapters/geocode_cache.py` | adapters (HTTP, Nominatim, ADR-012) | `contract:2-service-layers`, `contract:4-domain-is-pure` (no `httpx` in domain) |
| Job Publisher | `backend/packages/identity/src/identity/adapters/job_publisher.py`, `backend/packages/identity/src/identity/domain/jobs.py` | adapters (Redis Streams) + domain | `contract:2-service-layers` |
| Identity Repository | `backend/packages/identity/src/identity/adapters/user_repository.py`, `backend/packages/identity/src/identity/adapters/otp_repository.py`, `backend/packages/identity/src/identity/adapters/kyc_repository.py`, `backend/packages/identity/src/identity/adapters/device_repository.py`, `backend/packages/identity/src/identity/adapters/audit_log.py` | adapters (PostgreSQL, login `identity_svc`) | `contract:2-service-layers`; separate DB login (§4) |

### 2.4 Background Worker modules and the shared kernel

| Module | Path | Owner | Guarded by |
|---|---|---|---|
| Runtime (consumer groups, retries, dead letters, timers) | `backend/packages/worker/src/worker/runtime` | none (service-neutral) | `contract:5d-worker-runtime` |
| `civic.intake` consumer, `CLOSED_AUTO` timer, view refresh | `backend/packages/worker/src/worker/civic` | Civic | `contract:5a-worker-civic`, `contract:1-service-independence` |
| `kyc.verify` (digit classifier, ADR-014; Crypto Vault) and `notify.outbound` | `backend/packages/worker/src/worker/identity`, `backend/packages/worker/src/worker/identity/kyc/vault.py`, `backend/packages/worker/src/worker/identity/kyc/digits.py` | Identity | `contract:5b-worker-identity` |
| `emergency.archive` consumer, 90-day phone purge | `backend/packages/worker/src/worker/emergency` | Emergency | `contract:5c-worker-emergency` |
| Shared kernel (`citypulse_common`) | `backend/packages/common/src/citypulse_common` | none (no business rules) | `contract:6-common-is-shared-kernel` |

## 3. Clients

| Client | Layers (import direction) | Folders | Guarded by |
|---|---|---|---|
| Web Console | `app → pages → features → entities → shared`; a feature never imports another feature and is reached only through its `index.ts` | `frontend/web/src/app`, `frontend/web/src/pages`, `frontend/web/src/features`, `frontend/web/src/entities`, `frontend/web/src/shared` | ESLint `boundaries/dependencies` in `frontend/web/eslint.config.js`; CI job `web` ("Lint (eslint + import boundaries)") |
| Mobile App | `presentation → domain ← data` per feature; `domain/` is pure Dart (no Flutter, dio, Riverpod, flutter_webrtc, MapLibre) | `frontend/mobile/lib/features`, `frontend/mobile/lib/core`, `frontend/mobile/lib/app` | `frontend/mobile/tool/check_layers.sh`; CI job `mobile` ("Layer check") |

## 4. How erosion is prevented

| Rule | Configured in | Runs (local · CI) | What a violation looks like (real output) |
|---|---|---|---|
| **9 import-linter contracts:** `contract:1-service-independence` (services never import each other) · `contract:2-service-layers` (main → api \| adapters → domain) · `contract:3-api-no-persistence` (controllers never import sqlalchemy, asyncpg, redis) · `contract:4-domain-is-pure` (no web, persistence, storage or HTTP library in domain) · `contract:5a-worker-civic` · `contract:5b-worker-identity` · `contract:5c-worker-emergency` (each worker module imports only its owner's domain + adapters) · `contract:5d-worker-runtime` (runtime is service-neutral) · `contract:6-common-is-shared-kernel` (the kernel imports no service) | `backend/.importlinter` | `cd backend && uv run lint-imports` · `backend` job, step "Import contracts" | `Contracts: 8 kept, 1 broken.` … `civic.api is not allowed to import sqlalchemy:` `civic.api.media -> sqlalchemy (l.42)` |
| Web import direction (ESLint boundaries) | `frontend/web/eslint.config.js` | `npm run lint` (in `frontend/web`) · `web` job | `error  Import direction is app → pages → features → entities → shared; features never import other features … (features → features)  boundaries/dependencies` |
| Mobile `domain/` is pure Dart | `frontend/mobile/tool/check_layers.sh` | `bash tool/check_layers.sh` (in `frontend/mobile`) · `mobile` job | `Layer violation: domain/ must be pure Dart (no flutter, dio, riverpod, flutter_webrtc, maplibre):` `lib/features/auth/domain/digits.dart:1:import 'package:dio/dio.dart';` |
| One database login per owner; `emergency_svc` SELECT-only; audit and history tables insert-only (CLAUDE.md §4.3, §16) | `infra/postgres/init/00-dbs-roles.sh`, `backend/packages/identity/migrations/versions/0002_identity_insert_only.py`, `backend/packages/civic/migrations/versions/0002_civic_insert_only.py`, `backend/packages/emergency/migrations/versions/0002_emergency_insert_only.py` | PostgreSQL at run time · `backend` job, integration tests (`backend/tests/integration/test_migrations_all.py`) | `permission denied for table audit_log` |
| OpenAPI contract: all 67 operations (identity 18, civic 35, emergency 14) match the SAD route table, tags and problem responses | `backend/tests/contract/test_openapi_contract.py`, `backend/tests/contract/sad_routes.py` | `make contract` · `backend` job ("Tests (unit + api)") | a failing pytest case named after the route (method + path) |
| Role matrix: every route refuses the wrong roles with `401`/`403` | `backend/tests/security/test_role_matrix.py` | `make contract` · `backend` job | a failing pytest case named after the route and the role |
| OpenAPI files and generated web types are up to date | `backend/scripts/export_openapi.py`, `docs/api` | `make openapi`, `npm run gen:api` · `backend` job ("OpenAPI files are up to date"), `web` job ("Generated API types are up to date") | `::error::src/shared/api/generated is stale. Run 'npm run gen:api' …` |
| Alembic single head per service | `backend/packages/identity/alembic.ini`, `backend/packages/civic/alembic.ini`, `backend/packages/emergency/alembic.ini` | `uv run alembic -c packages/civic/alembic.ini heads` · `backend` job ("Alembic single head") | `::error::packages/civic/alembic.ini must have exactly one Alembic head` |
| Protected docs change only in the architect's docs branches (D-M3-16) | `.github/workflows/repo.yml` | CI only · `protected-docs` job | `::error::Branch <branch> changes architect-owned files (CLAUDE.md rule 3, D-M3-16). Put the change in your report §9 instead:` + the file list |
| `AGENTS.md` is identical to `CLAUDE.md` | `.github/workflows/repo.yml` | `make sync-agent-docs` · `agent-docs` job | `::error file=AGENTS.md::AGENTS.md differs from CLAUDE.md. Run 'make sync-agent-docs' …` |
| No AI attribution in commits or PR text (D-M3-17) | `.github/workflows/repo.yml`, `.github/scripts/check-ai-attribution.sh` | CI only · `no-ai-attribution` job | `::error::Commit <sha> <subject> contains AI attribution:` |
| Design tokens: generated files match the token JSON | `frontend/design-tokens/build_tokens.py` | `python frontend/design-tokens/build_tokens.py --check` · `tokens` job | `STALE: <generated file>` (exit 1) |
| This page | `tests/conformance/check_conformance.py` | `uv run python tests/conformance/check_conformance.py` (local) | `CONFORMANCE.md:<line>: path not found: …` |

The first three rows are the structural rules of the C4 Level 3 views; the database logins enforce the data ownership of the Data View (SAD Section 3.6); the contract, role-matrix and generated-file checks keep the interfaces of SAD Section 4 and the code in step; the last rows protect the documents themselves.
