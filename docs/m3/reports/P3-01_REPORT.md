# P3-01 — Completion Report

| Field | Value |
|---|---|
| Task | P3-01 — Civic intake kernel + Intake & Media controllers: categories, nearby 30 m, `POST /tickets` 202 + idempotency, receipts, upload-URLs, ticket reads |
| Member | Youstina Mamdouh (`YoustinaM`) |
| Agent / model | Claude Code — Opus 5.5 |
| Branch | Part A `feat/P3-01-civic-kernel`, squash-merged as #33 (`81b49af`) · Part B `feat/P3-01-civic-intake-api` @ `4b369f2` (+ this report update) |
| PR | Part A: #33 "civic kernel" (merged) · Part B: #34 (open) |
| Rebased on `origin/dev` at | `81b49af` (Part B rebased with `git rebase --onto origin/dev feat/P3-01-civic-kernel feat/P3-01-civic-intake-api`; §4 rerun on the rebased branch) |
| Overall status | ✅ Complete (#33 merged with green CI; #34 CI green, see §4) |

## 1. Summary
- **Part A (kernel, shared with P3-02/P3-05):** pure `civic.domain.{tickets,receipts,geo,media,intake,ports}` (12 ticket states, 8 open states, receipt vocabulary, hand-written geohash + 3 × 3 lock cells + signed-64-bit advisory keys, media-key rules, strict `civic.report.submitted` v1 message) and the two adapters `civic.adapters.geo_queries.find_open_nearby` (the one §3.A 30 m query, `AsyncConnection` or `AsyncSession`) and `RedisReceiptStore` (`MULTI … EXEC` of `HSET` + `EXPIRE 86400`).
- **Part B (API):** Intake (`GET /tickets/nearby`, `POST /tickets` 202, `GET /receipts/{id}`, `GET /tickets/mine`, `GET /tickets/{id}`), Media (`POST /media/upload-urls` with INITIAL, DISPUTE and COMPLETION rules), Admin (`GET /categories` cached 60 s with PostgreSQL fallback, `GET /zones`), Workflow (`GET /tickets` with status/zone/category/bbox filters and keyset cursor).
- **Atomic intake:** one Lua script (`EVALSHA`, `EVAL` fallback on `NOSCRIPT`, `#!lua` shebang so an OOM Redis refuses it up front) claims `civic:idem:{sub}:{key}`, writes the `QUEUED` receipt and `XADD civic.intake MAXLEN ~ 100000`; Redis errors → `503 INTAKE_UNAVAILABLE` + `Retry-After: 5`.
- **Common:** `citypulse_common.idempotency` (canonical JSON, SHA-256 body hash, `IdempotencyRecord` with the service's id field name) and path-only uvicorn access lines for every service (`PathOnlyAccessFilter`).
- 193 new tests (kernel 77, civic API 104, common 12); the whole backend suite is green (903 passed, 1 pre-existing CV skip); live AC4/AC6 checks done on the member's stack.

## 2. Files created / edited
| Path | Action | What changed |
|---|---|---|
| `backend/packages/civic/src/civic/domain/tickets.py` | created | `TicketStatus` (12), `OPEN_STATUSES` (8), `TicketSource`, `MediaType`, `ticket_ref()` |
| `backend/packages/civic/src/civic/domain/receipts.py` | created | `ReceiptStatus`, failure codes, `Receipt`, `RECEIPT_TTL_S` |
| `backend/packages/civic/src/civic/domain/geo.py` | created | `DEDUP_RADIUS_M`, `LatLng`, `EGYPT_BOUNDS`/`in_egypt`, `NearbyRow`, `geohash`, `cell_bounds`, `neighbours`, `lock_cells`, `advisory_lock_key` |
| `backend/packages/civic/src/civic/domain/media.py` | created | `MEDIA_KEY_RE`, `new_media_key`, `is_media_key`, `key_owned_by`, `object_key`, `MAX_BYTES` |
| `backend/packages/civic/src/civic/domain/intake.py` | created | stream/group/type constants, strict `IntakeMessage` (`to_data`/`from_data`) |
| `backend/packages/civic/src/civic/domain/ports.py` | created | `Category`, `NearbyFinder`, `ReceiptStore`, `CategoryCatalog` (R0, exact) |
| `backend/packages/civic/src/civic/adapters/geo_queries.py` | created | `NEARBY_SQL`, `find_open_nearby`, `SqlNearbyFinder` |
| `backend/packages/civic/src/civic/adapters/receipt_store.py` | created | `RedisReceiptStore`, `receipt_key`, `iso_z` |
| `backend/packages/civic/tests/test_kernel_{geo,domain,receipt_store,geo_queries}.py` | created | Part A tests (R12a) |
| `backend/packages/civic/tests/conftest.py` | edited | session `redis_server` + `redis` fixtures (Part A); `ApiWorld`, `api_db`, `world`, `down_world`, `civic_settings`, `signing_key` (Part B) |
| `backend/packages/civic/src/civic/domain/{intake_service,ticket_reads,media_rules,categories}.py` | created | use cases + ports (`IntakeQueue`, `ReceiptReader`, `TicketReader`, `ZoneReader`, `MediaSigner`, `TicketAccess`) |
| `backend/packages/civic/src/civic/domain/access.py` | created | `Caller`, role/error-code constants, `CivicError` family (helper, see below) |
| `backend/packages/civic/src/civic/adapters/{intake_publisher,category_cache,ticket_queries,media_signer}.py` | created | Lua intake + API receipt reader, 60 s category cache, read SQL, presign wrapper |
| `backend/packages/civic/src/civic/api/{intake,media,admin,workflow}.py` | created | controllers (one tag each) |
| `backend/packages/civic/src/civic/api/schemas/{__init__,intake,media,admin,workflow}.py` | created | DTOs |
| `backend/packages/civic/src/civic/api/deps.py` | created | service getters, `verified_citizen`, `CivicError` → problem+json handler (helper) |
| `backend/packages/civic/src/civic/config.py` | edited | `redis_socket_timeout_s`, `redis_connect_timeout_s`, `redis_retries`, `db_pool_size` |
| `backend/packages/civic/src/civic/main.py` | edited | `CivicServices`, `create_redis`, `build_services`, `install_services`, lifespan (JWKS kept), routers, `CivicError` handler |
| `backend/packages/civic/tests/test_api_{admin,media,intake,reads,logging}.py`, `test_nearby_explain.py` | created | Part B tests (R12b, AC5) |
| `backend/packages/common/src/citypulse_common/idempotency.py` | edited | R10 (was a docstring stub) |
| `backend/packages/common/tests/test_idempotency.py` | created | R10 tests |
| `backend/packages/common/src/citypulse_common/logging.py` | edited | R11 `PathOnlyAccessFilter`, `install_path_only_access_log`, `strip_query` (installed by `configure_logging`) |
| `backend/packages/common/tests/test_logging_redaction.py` | edited | R11 tests |
| `docs/api/openapi-civic.json` | regenerated | new routes (re-exported after the rebase: no diff) |
| `frontend/web/src/shared/api/generated/openapi-civic.ts` | regenerated | `npm run gen:api` output for the new routes (CI `web` check, see out-of-scope edits) |
| `docs/m3/reports/P3-01_REPORT.md` | created | this report |

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| `backend/packages/civic/tests/conftest.py` (Part A) | The scope list names only `tests/test_kernel_*.py`; the Redis fixture had to be session-wide (one container for all files, member's instruction 6), so it lives in conftest |
| `frontend/web/src/shared/api/generated/openapi-civic.ts` | The prompt (AC3) says not to commit the web output (P3-04 owns it), but CI `web` ("Generated API types are up to date") failed on #34 because the civic OpenAPI changed. With the member's approval only the generated civic file was committed (`4b369f2`); no hand-written web code changed. See §9 |
| `civic/domain/access.py`, `civic/api/deps.py`, `civic/api/schemas/__init__.py` | Helper modules implied by the layering: domain error types + `Caller` (the domain may not import `citypulse_common.auth`, which pulls in FastAPI), request-scoped service lookup (same pattern as `identity/api/deps.py`), shared DTOs |

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 Part A merged first, team told | ✅ | Part A merged first as #33 (`81b49af`) with green CI (§4); team message sent by the member |
| AC2 verification green, 9 kept, mypy strict | ✅ (local) | §4: ruff ✅, format ✅, `mypy packages` ✅ (222 files), `mypy --strict` civic domain + common ✅ (27 files), `Contracts: 9 kept, 0 broken` |
| AC3 routes/codes match SAD 4.4 + §17; OpenAPI; `gen:api` | ✅ | §8 route table; `docs/api/openapi-civic.json` regenerated; `npm run gen:api` + `npm run typecheck` in `frontend/web` → no errors; regenerated civic types committed so CI `web` passes (§2 out-of-scope) |
| AC4 live flow | ✅ | §4 live block: categories 5 · upload-urls + `PUT` 200 · `POST` 202 (XLEN 0 → 1) · replay same receipt, XLEN 1 · other body 422 `IDEMPOTENCY_KEY_REUSED` · receipt `QUEUED` · Ali 403 `KYC_REQUIRED` · Redis stopped → 503 `INTAKE_UNAVAILABLE`, `Retry-After: 5` |
| AC5 EXPLAIN uses GiST | ✅ | `test_nearby_explain.py` (5,000 tickets, `ANALYZE`): `Index Scan using ix_tickets_location on tickets` (plan in §4) |
| AC6 no coordinates/URL/token/phone in logs | ✅ | §4 grep: 0 hits for `30.0444`, `31.2357`, `lat=`, `X-Amz`, `eyJ`, `+2010000000`, `uploads/`, `Bearer `; plus `test_api_logging.py` |
| AC7 PR CI green, report written | ✅ | #33 and #34 CI green (§4); report written |

## 4. Verification commands — real results
```text
$ cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy packages && uv run lint-imports
All checks passed!
235 files already formatted
Success: no issues found in 222 source files
Contracts: 9 kept, 0 broken.

$ uv run mypy --strict packages/civic/src/civic/domain packages/common/src/citypulse_common
Success: no issues found in 27 source files

$ uv run pytest packages/civic/tests packages/common/tests -q
411 passed in 40.47s

$ uv run pytest tests/integration -q
21 passed in 16.65s

$ uv run pytest packages -q            # whole backend
903 passed, 1 skipped (test_kyc_cv_regression: no cv2 outside the worker image — pre-existing)

$ make openapi   # make is not installed on this Windows laptop: ran the target's command
$ cd backend && uv run python scripts/export_openapi.py && git diff --stat docs/api
wrote docs/api/openapi-{identity,civic,emergency}.json
(no diff: the committed export is current after the rebase)

$ cd frontend/web && npm ci && npm run gen:api && npm run typecheck
gen:api: wrote src/shared/api/generated/openapi-{civic,emergency,identity}.ts
tsc -b --noEmit → no errors
$ npm run lint && npm test -- --run && npm run build
eslint ✅ · Test Files 23 passed, Tests 240 passed · ✓ built

$ docker compose up -d --build civic gateway && SMOKE_STRICT=1 bash infra/scripts/smoke.sh
GET /api/civic/openapi.json -> 200 application/json … smoke: done
```

**AC5 — `EXPLAIN (ANALYZE)` of `NEARBY_SQL`** (5,000 tickets over Greater Cairo, after `ANALYZE`):
```text
Limit  (cost=33.32..33.32 rows=1 width=60) (actual time=6.957..6.958 rows=1.00 loops=1)
  ->  Sort  (cost=33.32..33.32 rows=1 width=60) (actual time=6.956..6.956 rows=1.00 loops=1)
        Sort Key: (st_distance(location, '0101…'::geography, true))
        ->  Index Scan using ix_tickets_location on tickets  (cost=0.27..33.31 rows=1 width=60) (actual time=6.907..6.938 rows=1.00 loops=1)
              Index Cond: (location && _st_expand('0101…'::geography, '30'::double precision))
              Filter: ((category_id = '1'::smallint) AND (status = ANY ('{SUBMITTED,TRIAGED,ASSIGNED,EN_ROUTE,IN_PROGRESS,RESOLVED,DISPUTED_ESCALATED,REOPENED}'::civic.ticket_status[])) AND st_dwithin(location, '0101…'::geography, '30'::double precision, true))
              Rows Removed by Filter: 16
Planning Time: 11.366 ms
Execution Time: 7.035 ms
```

**AC4 — live run** (member's stack, gateway `localhost:8080`, Sara `+20…09` VERIFIED, Ali `+20…10` UNVERIFIED; tokens masked; script kept outside the repo):
```text
GET /categories: HTTP 200 -> 5 items
POST /media/upload-urls: HTTP 200 -> key=uploads/<sara>/<uuid>.jpg max_bytes=1048576
PUT presigned URL (no auth header): HTTP 200 (125 bytes JPEG)
POST /tickets: HTTP 202 -> status=QUEUED XLEN 0 -> 1
POST /tickets (same key + body): HTTP 202 -> same receipt_id=True XLEN 1
POST /tickets (same key, other body): HTTP 422 code=IDEMPOTENCY_KEY_REUSED retryable=False XLEN 1
GET /receipts/{id}: HTTP 200 -> {'receipt_id': '8ef9f280-…', 'status': 'QUEUED', 'ticket_id': None, 'failure_code': None}
GET /tickets/nearby: HTTP 200 -> match=none
POST /tickets as Ali (UNVERIFIED): HTTP 403 code=KYC_REQUIRED retryable=False
POST /tickets with redis stopped: HTTP 503 code=INTAKE_UNAVAILABLE retryable=True Retry-After=5 (8.3 s)
GET /categories with redis stopped: HTTP 200 -> 5 items (PostgreSQL fallback)
```

**AC6 — `docker compose logs --since 15m civic identity gateway`** (153 lines, during AC4):
```text
30\.0444 0 · 31\.2357 0 · lat= 0 · X-Amz 0 · eyJ 0 · +2010000000 0 · 201000000009 0 · uploads/ 0 · "Bearer " 0
civic:   "msg": "172.18.0.1:0 - \"GET /api/civic/tickets/nearby HTTP/1.1\" 200", "logger": "uvicorn.access"
gateway: "GET /api/civic/tickets/nearby" 200 14 0.031s up=200 rid=cec15069…
```

**PR CI:**
- #33 (Part A, merged): `agent-docs ✅ · backend ✅ · no-ai-attribution ✅ · protected-docs ✅`
- #34 (Part B): first run `web ❌` (generated API types stale; fixed in `4b369f2`, §5 #6), other checks green. After `4b369f2`: `agent-docs ✅ · backend ✅ · no-ai-attribution ✅ · protected-docs ✅ · web ✅`

### 4b. Live verification by proxy
Not needed: the member's laptop ran the stack (AC4/AC6 above). No mobile step in this task.

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | `ST_Project(geography, unknown, double)` "is not unique" in tests | PostGIS 3.6 has overloads; asyncpg sent the distance untyped | `CAST(:distance_m AS float8)` in the test inserts |
| 2 | My first Cairo geohash test vector was wrong | Value guessed, not computed | Vector taken from PostGIS: `test_geohash_matches_postgis` compares `geohash()` with `ST_GeoHash` on 4 points; classic vectors `ezs42`, `u4pruydqqvj`, `r3gx2f` and the `ezs42` neighbours also pass |
| 3 | A Redis-down request took ~30 s in tests | redis-py 8 retries 10 times by default | `create_redis` sets short timeouts + `Retry(ExponentialBackoff, settings.redis_retries=1)` |
| 4 | Log test saw `lat=` in captured logs | The *test's* own httpx client logs its request line with the query | Test silences the `httpx`/`httpcore` loggers (caller side); the service makes no outgoing calls there |
| 5 | Per-test re-migration made the API tests slow | `seeded` is function-scoped | `api_db` (module scope) migrates + seeds once per module; tickets truncated per test |
| 6 | #34 CI `web` failed: `src/shared/api/generated is stale` | The prompt said not to commit web output, but CI checks the generated types against `docs/api` | Member chose to commit the regenerated `openapi-civic.ts` (`4b369f2`); web lint/test/build/typecheck pass locally and in CI |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | ~~Part B is stacked on Part A, not yet rebased on `dev`~~ **Resolved** | — | Rebased on `81b49af` (#33); §4 rerun green, OpenAPI export unchanged |
| 2 | A receipt re-created by `mark_*` after expiry has no `reporter_id` (the R0 signatures don't carry it) | `GET /receipts/{id}` then answers 404 to the reporter for that (> 24 h old) receipt, which matches "older than 24 h → 404" | None needed for M3; if wanted, add `reporter_id` to `mark_*` (P3-02 would pass it from the message) |
| 3 | Redis stopped → 503 after ~8 s on Docker Desktop | Docker's DNS takes ~4 s to fail for a stopped container (measured inside `civic`), and intake touches Redis twice (category cache, then the script). Still under the gateway's 10 s | On Linux hosts the lookup fails fast. If it matters: a short "Redis down" memo shared by the cache and the queue |
| 4 | `GET /tickets?status=…` filters by enum with `= ANY(CAST(:statuses AS civic.ticket_status[]))`, newest-first with no `(created_at, id)` index | Fine at M3 sizes; the triage queue does a sort | P5-01/P6-01: add an index on `tickets (created_at DESC, id DESC)` with its own migration if the k6 run shows it |
| 5 | DISPUTE/COMPLETION upload rules are built and tested, but their consumers (P5-01, P6-01) don't exist yet | None | P5-01/P6-01 reuse `MediaUploadService` / `SqlTicketQueries.in_active_crew` |

## 7. Manual human steps needed
- [x] Open the Part A PR "civic kernel" from `feat/P3-01-civic-kernel`, paste its CI checks, merge it first, and tell Shahd (P3-02) and Zeyad (P3-05) in the team chat.
- [x] After the squash-merge: `git fetch origin && git rebase --onto origin/dev feat/P3-01-civic-kernel feat/P3-01-civic-intake-api`, re-export OpenAPI (commit if it changed), rerun §4, then update this report's Branch / "Rebased on" rows and §4 outputs (the rebase rewrites the Part B SHAs), commit, push the Part B branch, open its PR, paste CI checks in §4.
- [ ] Windows: `make` is not installed; `make openapi` = `cd backend && uv run python scripts/export_openapi.py`, `make smoke` = `bash infra/scripts/smoke.sh`.

## 8. Contract & architecture checks
- [x] Endpoints / fields / error codes match SAD Table 4.4 + architecture §17:

| Route | Roles | Success | Errors |
|---|---|---|---|
| `GET /categories` | any | 200 `[{id, code, name, department_id, sla_hours}]` | 401 |
| `GET /zones` | MANAGER | 200 `[{id, name, is_active, boundary}]` | 401, 403 `AUTH_ROLE_FORBIDDEN` |
| `POST /media/upload-urls` | CITIZEN, WORKER | 200 `{items:[{key, url, method, headers, max_bytes, expires_at}]}` | 401, 403 `KYC_REQUIRED` / `NOT_TICKET_REPORTER` / `NOT_ASSIGNED_CREW` / `AUTH_ROLE_FORBIDDEN`, 422 `VALIDATION_FAILED` |
| `GET /tickets/nearby` | CITIZEN (VERIFIED) | 200 `{match}` | 401, 403 `KYC_REQUIRED` / `AUTH_ROLE_FORBIDDEN`, 422 `VALIDATION_FAILED` |
| `POST /tickets` | CITIZEN (VERIFIED) | 202 `{receipt_id, status, poll}` | 401, 403 `KYC_REQUIRED` / `MEDIA_KEY_NOT_OWNED` / `AUTH_ROLE_FORBIDDEN`, 422 `VALIDATION_FAILED` / `IDEMPOTENCY_KEY_REUSED`, 503 `INTAKE_UNAVAILABLE` |
| `GET /receipts/{receipt_id}` | CITIZEN (owner) | 200 `{receipt_id, status, ticket_id, failure_code}` | 401, 403, 404 `RECEIPT_NOT_FOUND`, 503 `SERVICE_UNAVAILABLE` |
| `GET /tickets/mine` | CITIZEN | 200 `{items, next_cursor}` | 401, 403, 422 |
| `GET /tickets/{id}` | CITIZEN; DISPATCHER, MANAGER, WORKER | 200 detail | 401, 404 `TICKET_NOT_FOUND`, 422 |
| `GET /tickets` | DISPATCHER, MANAGER | 200 `{items, next_cursor}` | 401, 403, 422 |

  Differences to note: (a) the 202 body adds `poll` to SAD §4.9's `Receipt` schema, as Table 4.4 says; (b) the IDEMPOTENCY_KEY_REUSED problem carries `errors[0].field = "Idempotency-Key"` (additive); (c) `GET /receipts` answers `503 SERVICE_UNAVAILABLE` (shared code) when Redis is down, which Table 4.4 doesn't list; (d) R4 "one query": the 30 m search is one GiST query (`find_open_nearby`, shared with the worker); `photo_url` costs one more indexed lookup on `ticket_media`, only when there is a match. It is kept separate so the worker's query stays exactly §3.A.
- [x] `uv run lint-imports` → 9 kept
- [x] No secrets or PII in code, logs, fixtures, or commits (synthetic UUIDs; dummy storage credentials written to pytest tmp dirs; AC6 grep clean)
- [x] OpenAPI export updated (`docs/api/openapi-civic.json`); to redo after the rebase
- [x] Design System: n/a (no UI)
- [x] No AI attribution in any commit (checked with `git log --format=%B`); the PR text must stay clean too
- [x] Commits authored by `YoustinaM`

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| Name `503 SERVICE_UNAVAILABLE` for `GET /receipts/{id}` in Table 4.4 | Redis is the receipt store; the code is a shared one (D-M3-26) and only documents what the API already does | SAD Table 4.4, architecture §17 |
| Task prompts that change a service's OpenAPI should list `frontend/web/src/shared/api/generated/openapi-<service>.ts` as "regenerate" | CI `web` requires the generated types to match `docs/api`, which contradicted P3-01 AC3 ("do not commit the web output") | `docs/templates/TASK_PROMPT_TEMPLATE.md`, P3-01 prompt wording |
| Optional: `reporter_id` on `ReceiptStore.mark_*` | Lets a receipt that expired and was re-created stay readable by its owner | architecture §17 "Receipt", P3-02 |

## 10. Notes for the next task / reviewer
**Ports (P3-02, P3-05) — `civic.domain.ports`:**
```python
class NearbyFinder(Protocol):
    async def find_open_nearby(self, *, lat: float, lng: float, category_id: int) -> NearbyRow | None: ...
class ReceiptStore(Protocol):
    async def get(self, receipt_id: UUID) -> Receipt | None: ...
    async def mark_accepted(self, receipt_id: UUID, ticket_id: UUID) -> None: ...
    async def mark_merged(self, receipt_id: UUID, ticket_id: UUID) -> None: ...
    async def mark_failed(self, receipt_id: UUID, failure_code: str) -> None: ...
class CategoryCatalog(Protocol):
    async def active(self) -> list[Category]: ...   # Category(id, code, name, department_id, sla_hours, sort_order)
```
Worker inside its transaction: `await find_open_nearby(session_or_conn, lat=…, lng=…, category_id=…)` (`civic.adapters.geo_queries`; no `FOR UPDATE`), after locking `advisory_lock_key(category_id, cell)` for each cell of `lock_cells(lat, lng)` in that order. `NearbyRow(ticket_id, status, distance_m, upvote_count)` lives in `civic.domain.geo`. Parse messages with `IntakeMessage.from_data(Envelope.from_fields(fields).data)`; it raises `ValueError` for anything malformed (→ `PermanentError`). `ticket_ref(ticket_id)` → `"CP-7B1CDEAF"`.

**Lua intake script (`civic.adapters.intake_publisher.INTAKE_SCRIPT`)** — `KEYS = [civic:idem:{sub}:{key}, civic:receipt:{receipt_id}, civic.intake]`, `ARGV = [body_hash, record_json, reporter_id, ttl=86400, maxlen=100000, now_iso_z, receipt_id, <envelope field/value pairs…>]`. Returns `["new", receipt_id]` (key claimed, receipt `QUEUED`, one `XADD`), `["replay", first_receipt_id]` (same hash, nothing written) or `["reused", ""]` (other hash, nothing written). The stored idempotency value is `{"receipt_id":"…","body_hash":"<sha256 hex>"}`; the hash is taken over the normalised body `{category_id, upvote_ticket_id, location{lat,lng} (floats), landmark_text (trimmed, empty → null), media_keys}` with `citypulse_common.idempotency.body_hash`. The idempotency key is lower-cased by UUID parsing.

**Receipt hash** `civic:receipt:{id}`: `status`, `reporter_id`, `created_at`, `updated_at` (ISO `Z`) from the script; `ticket_id` / `failure_code` from `mark_*` (the field that no longer applies is deleted); TTL reset to 24 h on every change.

**Read the stream / a receipt locally:**
```bash
docker compose exec -T redis sh -c 'REDISCLI_AUTH=$(cat /run/secrets/redis_password) redis-cli XLEN civic.intake'
docker compose exec -T redis sh -c 'REDISCLI_AUTH=$(cat /run/secrets/redis_password) redis-cli XRANGE civic.intake - + COUNT 1'
docker compose exec -T redis sh -c 'REDISCLI_AUTH=$(cat /run/secrets/redis_password) redis-cli HGETALL civic:receipt:<receipt_id>'
```

**Cursor format:** URL-safe base64 without padding of `"<created_at ISO 8601 with offset>|<ticket uuid>"`; pages are keyset `(created_at, id) < cursor`, newest first; anything else → `422 VALIDATION_FAILED` (`errors[0].field = "cursor"`). Treat it as opaque in clients.

**Example JSON (one per endpoint):**
```jsonc
// GET /api/civic/categories
[{"id":1,"code":"ROADS_PAVEMENT","name":"Roads & Pavement","department_id":1,"sla_hours":72}, …]
// GET /api/civic/zones (MANAGER)
[{"id":1,"name":"Downtown","is_active":true,"boundary":{"type":"Polygon","coordinates":[[[31.23,30.04],…]]}}, …]
// POST /api/civic/media/upload-urls  {"media_type":"INITIAL","count":1}
{"items":[{"key":"uploads/<sub>/<uuid>.jpg","url":"http://localhost:9000/media/civic-media/uploads/<sub>/<uuid>.jpg?X-Amz-…",
  "method":"PUT","headers":{"Content-Type":"image/jpeg"},"max_bytes":1048576,"expires_at":"2026-12-07T11:45:00Z"}]}
// GET /api/civic/tickets/nearby?lat=30.0444&lng=31.2357&category_id=1
{"match":{"ticket_id":"…","status":"SUBMITTED","distance_m":20.0,"upvote_count":4,"photo_url":"http://localhost:9000/media/civic-media/uploads/…?X-Amz-…"}}   // or {"match":null}
// POST /api/civic/tickets  (Idempotency-Key: <uuid>)
//   report {"category_id":1,"location":{"lat":30.0444,"lng":31.2357},"landmark_text":"Near the metro exit","media_keys":["uploads/<sub>/<uuid>.jpg"]}
//   upvote {"upvote_ticket_id":"<uuid>","location":{"lat":30.0444,"lng":31.2357},"media_keys":[]}
{"receipt_id":"8ef9f280-…","status":"QUEUED","poll":"/api/civic/receipts/8ef9f280-…"}
// GET /api/civic/receipts/{id}
{"receipt_id":"8ef9f280-…","status":"MERGED","ticket_id":"…","failure_code":null}
// GET /api/civic/tickets/mine?limit=20
{"items":[{"id":"…","category_id":1,"status":"SUBMITTED","location":{"lat":30.0444,"lng":31.2357},"landmark_text":"By the kiosk",
  "upvote_count":0,"source":"REPORTER","created_at":"2026-12-01T08:00:00Z","updated_at":"2026-12-01T08:00:00Z"}],"next_cursor":null}
// GET /api/civic/tickets/{id}
{"id":"…","category_id":1,"status":"SUBMITTED","severity":"MEDIUM","location":{…},"landmark_text":null,"upvote_count":1,"zone_id":1,
 "created_at":"…Z","updated_at":"…Z","resolved_at":null,"closed_at":null,"source":"REPORTER",
 "history":[{"from_status":null,"to_status":"SUBMITTED","actor_role":"CITIZEN","reason":null,"changed_at":"…Z"}],
 "photos":[{"id":"…","media_type":"INITIAL","url":"http://localhost:9000/media/civic-media/uploads/…?X-Amz-…","expires_at":"…Z","captured_at":null,"created_at":"…Z"}]}
// GET /api/civic/tickets?status=SUBMITTED&status=TRIAGED&bbox=31.20,30.03,31.25,30.07&limit=20 (DISPATCHER, MANAGER)
{"items":[{"id":"…","category_id":1,"status":"SUBMITTED","severity":"MEDIUM","location":{…},"landmark_text":null,"upvote_count":0,
  "zone_id":1,"created_at":"…Z","updated_at":"…Z"}],"next_cursor":"MjAyNi0xMi0wMVQwODowMDowMCswMDowMHw…"}
```

**For P3-02 tests:** `civic/tests/conftest.py` now has a session `redis_server` and an `ApiWorld` builder (`world.ticket(...)`, `world.photo(...)`, `world.work_order(...)`) if useful. **For P3-04:** zone boundaries are typed `GeoJsonPolygon` in the OpenAPI. Presigned photo URLs point at `STORAGE_PUBLIC_ENDPOINT` (CSP `img-src`). **For P3-03:** `PUT` with exactly `headers` and no `Authorization`; on `503` honour `Retry-After`.
