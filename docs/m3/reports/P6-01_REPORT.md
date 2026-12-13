# P6-01 — Completion Report

| Field | Value |
|---|---|
| Task | P6-01 — Civic admin config writes (departments, categories, zones, crews, members) and the FR-14 analytics endpoints (heatmap, response times, crew ratings) |
| Member | David Atif (`david-atef26`) |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `feat/P6-01-admin-analytics-api` @ `ae22593` (code at `dad6fe3`; report `ae22593`; this CI-results commit follows) |
| PR | https://github.com/Moaz-Waell/CityPulse/pull/62 (to `dev`, not merged) |
| Rebased on `origin/dev` at | `0da3ef8` (dev unchanged since the branch was cut; rebase was a no-op) |
| Overall status | ✅ Complete — code, tests and OpenAPI verified offline; gateway live checks AC3–AC5 passed (run by Moaz on 12 Dec on `dev` @ `c84c1fa`, after PR #62 was merged; see §4b) |

## 1. Summary
- **Config writes (§21.1, ADR-009, QA 5.5 API half):** `GET/POST/PATCH /departments`, `POST/PATCH /categories`, `GET /categories?include_inactive=true` (MANAGER, PostgreSQL), `POST/PATCH /zones`, `POST/PATCH /crews`, `GET/POST /crews/{id}/members`, `DELETE /crews/{id}/members/{user_id}` — MANAGER only, tag `Admin & Analytics`, no deletes on config rows, one `civic.audit_log` row per write in the same transaction (field names + new `is_active` only).
- **Check order** is the §21.1/P5-02 rule: `404` → shape/range (`422`) → duplicate code (`409 CODE_ALREADY_EXISTS`) → unknown `department_id`/`zone_id` (`422`, field named) → PostGIS `ST_IsValid` + area (`422 INVALID_GEOMETRY`) → write + audit. The pure polygon check runs before any `ST_GeomFromGeoJSON`.
- **Catalog fix:** `GET /categories` now lists active categories of **active departments** only (one SQL change in `category_cache.py`); cache untouched (60 s TTL, no explicit clear, D5-2). `CategoryOut` gains `sort_order` + `is_active` (additive).
- **Analytics (§21.2, FR-14):** `GET /analytics/heatmap` (view or live, category sum, bbox, 5 000 cap + `truncated`), `/analytics/response-times?group_by=crew|category` (`percentile_cont` p50/p90, 1 decimal), `/analytics/crew-ratings` (averages, 2 decimals), each with `overall` (`null` when empty), `SET LOCAL statement_timeout = '5s'`, timeout / lost DB → `503 SERVICE_UNAVAILABLE` (`retryable: true`).
- No migration, no worker/infra change, no kernel-file edit. OpenAPI re-exported and web types regenerated.

## 2. Files created / edited
| Path | Action | What changed |
|---|---|---|
| `backend/packages/civic/src/civic/domain/admin_config.py` | created | Entities (`Department`, `CrewMember`), inputs, pure rules (`normalise_code`, `clean_name`, `check_range`, `check_polygon`), ports (`AdminConfigRepository.begin()` → `AdminConfigTx`), `AdminConfigService`, `CodeAlreadyExistsError` |
| `backend/packages/civic/src/civic/domain/analytics.py` | created | `parse_window`, `parse_bbox`, `GroupBy`, rows, `AnalyticsReader` port, `AnalyticsService` (5 000 cap + `truncated`, 6-decimal rounding, out-of-range `category_id` → empty) |
| `backend/packages/civic/src/civic/domain/access.py` | edited | `CODE_ALREADY_EXISTS`, `INVALID_GEOMETRY` |
| `backend/packages/civic/src/civic/domain/ports.py` | edited | `Category.sort_order = 0`, `Category.is_active = True` (defaults: old cached JSON still decodes) |
| `backend/packages/civic/src/civic/domain/categories.py` | edited | `AllCategoriesReader` port, `CategoryService(all_reader=…)`, `all_for_manager()` |
| `backend/packages/civic/src/civic/adapters/admin_repository.py` | created | SQL of every write/read, `ST_IsValid` + `ST_Area > 0`, unique violation on `uq_departments_code` / `uq_categories_code` → `CodeAlreadyExistsError` (race only; duplicates are pre-checked), member upsert `RETURNING (xmax = 0) AS inserted`, audit insert |
| `backend/packages/civic/src/civic/adapters/analytics_queries.py` | created | The three queries, `GROUPING SETS` for rows + overall in one statement, `SET LOCAL statement_timeout`, 57014 / 57P0x / 08xxx / socket errors → unavailable |
| `backend/packages/civic/src/civic/adapters/category_cache.py` | edited | **Only** `ACTIVE_SQL`: `JOIN civic.departments d … WHERE c.is_active AND d.is_active`, still selecting `c.sort_order` |
| `backend/packages/civic/src/civic/api/admin.py` | edited | Department/category/zone write routes; `include_inactive` role rule; `GET /categories` documents 401/403/422/503 |
| `backend/packages/civic/src/civic/api/crews.py` | edited | Crew write routes + members (201/200, 204) |
| `backend/packages/civic/src/civic/api/analytics.py` | created | The three analytics routes |
| `backend/packages/civic/src/civic/api/schemas/admin.py` | edited | `PatchIn` base (no empty body, no explicit `null`), category/department/zone DTOs, additive `CategoryOut` fields |
| `backend/packages/civic/src/civic/api/schemas/crews.py` | edited | `CrewIn`, `CrewPatchIn`, `CrewMemberIn`, `CrewMemberOut` |
| `backend/packages/civic/src/civic/api/schemas/analytics.py` | created | GeoJSON `HeatmapOut` (+ foreign members), `ResponseTimesOut`, `CrewRatingsOut` |
| `backend/packages/civic/src/civic/api/deps.py` | edited | Own lines only: 2 state attrs, 2 getters, 2 titles |
| `backend/packages/civic/src/civic/main.py` | edited | Own lines only: imports, 2 `CivicServices` fields, wiring, router include |
| `backend/packages/civic/tests/test_admin_config.py` | created | Unit: code/name/polygon rules, check order, audit contents (fake repo) |
| `backend/packages/civic/tests/test_analytics.py` | created | Unit: window, bbox, truncation, source, 503 mapping |
| `backend/packages/civic/tests/test_api_admin_writes.py` | created | API + PostGIS: departments, categories, zones, catalog TTL |
| `backend/packages/civic/tests/test_api_crew_members.py` | created | API + PostGIS: crews and members |
| `backend/packages/civic/tests/test_api_analytics.py` | created | API + PostGIS: the three analytics endpoints, forced 503 |
| `backend/tests/integration/test_admin_category_reaches_intake.py` | created | API → catalog → `POST /tickets` → worker → `ACCEPTED` |
| `docs/api/openapi-civic.json`, `frontend/web/src/shared/api/generated/openapi-civic.ts` | regenerated | Export + `npm run gen:api`, no hand edits |
| `docs/m3/reports/P6-01_REPORT.md` | created | This report |

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| `frontend/web/src/features/civic-map/test/fixtures.ts` · `frontend/web/src/features/civic-triage/test/fixtures.ts` · `frontend/web/src/features/disputes-review/test/fixtures.ts` | **Approved by Moaz (12 Dec).** openapi-typescript generates defaulted output fields as required, so after `gen:api` the 6 `CategoryOut` fixture objects failed with TS2739 (`missing … sort_order, is_active`). Only those 6 lines changed: `sort_order` (1, 2, 3) and `is_active: true` added. No production web code broke. |
| `backend/packages/civic/tests/test_api_admin.py` | Its `SEEDED` exact-shape expectation gained the two additive `CategoryOut` fields (`sort_order`, `is_active`). Nothing else changed. |

`backend/packages/civic/tests/test_category_fallback.py` (owned by P6-05) was **not** touched: it builds both sides of its JSON comparison with `asdict`, so the new `Category` default fields pass unchanged.

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ | Static green, import-linter `9 kept, 0 broken`; civic 859 passed; integration 75 passed; packages 2159 passed / 1 skipped (CV extra). R11 tests in §4. |
| AC2 | ✅ | Exported + `gen:api` after the final rebase; `git diff --exit-code docs/api frontend/web/src/shared/api/generated` clean. Every new route documents its codes (asserted by `test_openapi_documents_the_routes` ×3; table in §10). Structural diff against `origin/dev`: only `GET /categories` and `CategoryOut` changed among existing routes/schemas. |
| AC3 | ✅ | Gateway (Moaz, §4b): department `201`, category `201`, Sara sees it 0.03 s later (15:26:41.124Z → 15:26:41.157Z, ≤ 60 s), duplicate code `409 CODE_ALREADY_EXISTS`. Offline, same behaviour verified on the real app + PostGIS: `test_department_create_list_patch_and_audit`, `test_duplicate_code_is_409`, `test_catalog_hides_categories_of_inactive_departments`, integration `test_new_department_and_category_reach_intake`. |
| AC4 | ✅ | Gateway (Moaz, §4b): bow-tie `422 INVALID_GEOMETRY`, square `201`, `PATCH {is_active:false}` `200`. Offline: `test_bow_tie_is_rejected_by_st_isvalid`, `test_zone_create_patch_and_geometry`. |
| AC5 | ✅ | Gateway (Moaz, §4b): one real repair completed + rated (5/4) through the API; crew-ratings shows it at once; after the 15:31:50Z view refresh, response times for crew 1 went from `count` 1 to 2; view + live heatmaps `200`, `truncated: false`; `overall` present everywhere. Offline: `test_heatmap_view_sums_categories`, `test_heatmap_bbox_and_live_window`, `test_response_time_percentiles`, `test_crew_ratings`. |
| AC6 | ✅ | PR #62 CI: `backend` ✅ · `web` ✅ · `agent-docs` ✅ · `protected-docs` ✅ · `no-ai-attribution` ✅ (§4). |

## 4. Verification commands — real results
`make` is not installed on this Windows laptop; the recipe was run directly. In place of `make openapi`: `cd backend && uv run python scripts/export_openapi.py`.

```text
cd backend
uv run ruff check .                 → All checks passed!
uv run ruff format --check .        → 361 files already formatted
uv run mypy packages                → Success: no issues found in 337 source files
uv run lint-imports                 → Contracts: 9 kept, 0 broken.
uv run pytest packages/civic/tests -q   → 859 passed in 111.04s
uv run pytest tests/integration -q      → 75 passed in 49.98s
uv run pytest packages -q               → 2159 passed, 1 skipped in 214.34s
                                          (skip: worker/tests/test_kyc_cv_regression.py — cv2 not installed, CV extra, expected)
cd .. && (cd backend && uv run python scripts/export_openapi.py) && git diff --stat docs/api
                                        → wrote openapi-{identity,civic,emergency}.json; no diff after the final rebase
cd frontend/web && npm run gen:api && npm run typecheck
                                        → gen:api wrote 3 files; tsc -b --noEmit: no errors
git diff --exit-code --stat docs/api frontend/web/src/shared/api/generated → clean (AC2)
# web, run after the fixture edit: npm run lint → 0 warnings; npm test -- --run → 45 files, 607 tests passed; npm run build → built
# live: docker compose up -d --build → FAILED twice on Docker Hub (see §4b); make smoke NOT run
# live, 12 Dec (Moaz, dev @ c84c1fa): docker compose up -d --build → all 8 services healthy; make smoke → done (all sections OK)
```

R11 tests (all green):
- Unit — `test_admin_config.py` (code accepted/rejected without case folding, name 1–80 / display_name 1–120, 16 polygon shape cases + ring limits, 404 before ranges incl. ids 0/−1/40 000, duplicate + race → 409, audit has field names only, no-op PATCH writes nothing, zone shape checked before PostGIS, crew references, member add/no-op/update/remove); `test_analytics.py` (window defaults, offsets, naive → 422, `from ≥ to`, > 90 days, exactly 90 days, bbox rules, truncation seam, source, validation before the DB, 503 mapping).
- API — `test_api_admin_writes.py` (401/403 on every write, department create/list/patch + audit rows, `409` body, create/patch validation incl. `code` in PATCH and explicit `null`, category default `sort_order` = max + 1, `include_inactive` manager-only, category patch ranges + unknown department, catalog hides a category of a deactivated department after an injected 3 s TTL, zone create/patch/boundary + audit, bow-tie → `INVALID_GEOMETRY` from `ST_IsValid`, MultiPolygon / 3-position / collinear / degenerate rings, OpenAPI codes); `test_api_crew_members.py` (guards, crew create/patch + audit, refs, member add `201` → re-add `200` with `is_lead` changed → no-op `200` → list order → delete `204` → `404`, unknown crew, member validation, OpenAPI codes); `test_api_analytics.py` (guards, window/`group_by`/bbox problems, view sums categories, unknown/out-of-range `category_id` → empty, bbox cut, live vs view, `truncated` via `max_features` seam, hand-computed percentiles p50 25.0/p90 37.0 etc., `overall: null` on an empty window, crew-rating averages, `503` with `retryable: true` under a held `ACCESS EXCLUSIVE` lock + 300 ms timeout, OpenAPI codes).
- Integration — `test_admin_category_reaches_intake.py`: department + category via the API → visible in `GET /categories` (1 s TTL seam) → `POST /tickets` → worker → receipt `ACCEPTED` with the new `category_id`.

**PR CI (D-M3-17)** — PR #62 at `ae22593`, `gh pr checks 62 --watch`:

| Check | Result | Time |
|---|---|---|
| `backend` | ✅ pass | 4m11s |
| `web` | ✅ pass | 1m04s |
| `agent-docs` | ✅ pass | 11s |
| `protected-docs` | ✅ pass | 6s |
| `no-ai-attribution` | ✅ pass | 6s |
| Graphify, Graphify Formal Verification | skipped (external app, not a required check) | — |

### 4b. Live verification by proxy (D-M3-22)
`docker compose up -d --build` failed twice on 12 Dec: first `DeadlineExceeded` resolving the Python base image, then `lookup production.cloudfront.docker.com: no such host`; `docker pull hello-world` also timed out. Docker Hub was unreachable from this laptop, so the images could not be rebuilt with the new code (the laptop itself did not freeze). Per the task's 8 GB rule, verification fell back to the testcontainers suites and the gateway rows go to Moaz.

| Step | Run by | Result | Evidence |
|---|---|---|---|
| `docker compose up -d --build && make smoke` | Moaz | ✅ pass | 12 Dec, `dev` @ `c84c1fa`, no `make reset` (Phase 5 data kept). civic, emergency, gateway, identity, minio, postgres, redis, worker all `healthy`. `make smoke`: 3 × `openapi.json` `200`, JWKS `200`, console `/` + assets + `/civic` `200`, `/api/nope` + `/api/emergency/nope` `404`, CSP `img-src` OK, worker started (4 consumers, timers incl. `civic.refresh_views`) → `smoke: done` |
| AC3: as Mona `POST /api/civic/departments {"code":"PARKS_MAINT","name":"Parks Maintenance"}` → `201` | Moaz | ✅ pass | `201` `{"id":6,"code":"PARKS_MAINT","name":"Parks Maintenance","is_active":true,"created_at":"2026-12-12T15:26:41.120128Z"}` |
| AC3: `POST /api/civic/categories` under it → `201`; as Sara `GET /api/civic/categories` shows it within 60 s (write both timestamps) | Moaz | ✅ pass | `POST /categories {"code":"BROKEN_BENCH","name":"Broken bench","department_id":6,"sla_hours":72}` → `201` `{"id":6,"code":"BROKEN_BENCH","name":"Broken bench","department_id":6,"sla_hours":72,"sort_order":6,"is_active":true}`. **Created 2026-12-12T15:26:41.124Z → seen by Sara 2026-12-12T15:26:41.157Z** (first poll, `200`, 0.03 s ≤ 60 s). The civic container had just restarted, so the catalog cache was cold; the 60 s TTL bound was not exercised by this run |
| AC3: second `POST /departments` with the same code → `409 CODE_ALREADY_EXISTS` | Moaz | ✅ pass | `409` `{"type":"https://citypulse.local/problems/code-already-exists","title":"Code already in use","status":409,"detail":"The code PARKS_MAINT is already in use.","instance":"/api/civic/departments","code":"CODE_ALREADY_EXISTS","trace_id":"474a4c80…","retryable":false}` |
| AC4: `POST /zones` bow-tie → `422 INVALID_GEOMETRY`; valid square → `201`; `PATCH {is_active:false}` → `200` | Moaz | ✅ pass | Bow-tie → `422` `{"type":"https://citypulse.local/problems/invalid-geometry","title":"Invalid zone boundary","status":422,"detail":"The boundary is not a valid polygon (it crosses itself or has no area).","instance":"/api/civic/zones","code":"INVALID_GEOMETRY","trace_id":"79760f12…","retryable":false,"errors":[{"field":"boundary","code":"INVALID_GEOMETRY","message":"…"}]}`. Square `{"name":"Live check square",…}` → `201` `{"id":5,"name":"Live check square","is_active":true,"boundary":{"type":"Polygon","coordinates":[[[10.0,10.0],[10.01,10.0],[10.01,10.01],[10.0,10.01],[10.0,10.0]]]}}`. `PATCH /zones/5 {"is_active":false}` → `200`, same body with `"is_active":false` |
| AC5 setup: one completed + rated repair through the gateway API (no DB writes, no emulator) | Moaz | ✅ pass | Reused ticket `cd4999b4…` (reported by Sara, crew 1, already `IN_PROGRESS` since the P5-03 live check on 9 Dec, so no `START_TRAVEL`/`START_WORK` was needed). As Omar (crew 1 lead): `POST /media/upload-urls {"media_type":"COMPLETION","count":1,"ticket_id":…}` → `200` (key `uploads/7c1a0000…/2c95246a….jpg`, header `Content-Type: image/jpeg`) → presigned `PUT` (no auth header, synthetic plain 320×240 JPEG) → `200` → `POST /work-orders/5e8d7961…/completion` (capture point ≈ 5 m from the ticket, `accuracy_m` 5, `captured_at` = now) → `200` `{"status":"COMPLETED","ticket_status":"RESOLVED","completed_at":"2026-12-12T15:27:14.302385Z",…}`. As Sara: `POST /tickets/cd4999b4…/confirmation {"speed_rating":5,"quality_rating":4}` → `201`, `status` `CLOSED_VERIFIED`, `closed_at` 2026-12-12T15:27:14.441091Z; history ends `IN_PROGRESS→RESOLVED (WORKER)`, `RESOLVED→CLOSED_VERIFIED (CITIZEN)`. One earlier `upload-urls` call (`200`) was not used because of a file-path error in the check script |
| AC5: `GET /analytics/heatmap` (view) and `?from=…&to=…` (live); `/analytics/response-times?group_by=crew`; `/analytics/crew-ratings` after one completed + rated repair (paste bodies, ids shortened, `overall` present) | Moaz | ✅ pass | Bodies below. crew-ratings right after the confirmation shows the new rating; after the 15:31:50Z view refresh, response times for crew 1 rose from `count` 1 to 2 |

**AC5 bodies** (as Mona, through the gateway):
```text
# right after the confirmation (tables, no view)
[15:27:22Z] GET /analytics/crew-ratings → 200
{"rows":[{"crew_id":1,"avg_speed":5.0,"avg_quality":4.0,"count":1}],"overall":{"avg_speed":5.0,"avg_quality":4.0,"count":1}}

# before the view refresh (baseline: only the earlier crew-1 work order, completed 9 Dec)
[15:27:41Z] GET /analytics/response-times?group_by=crew → 200
{"rows":[{"group":1,"p50_minutes":9.7,"p90_minutes":9.7,"count":1}],"overall":{"p50_minutes":9.7,"p90_minutes":9.7,"count":1}}

# worker: civic.refresh_views refreshed mv_defect_heatmap 15:31:50.700Z, mv_response_times 15:31:50.712Z
[15:31:58Z] GET /analytics/response-times?group_by=crew → 200
{"rows":[{"group":1,"p50_minutes":2173.6,"p90_minutes":3904.7,"count":2}],"overall":{"p50_minutes":2173.6,"p90_minutes":3904.7,"count":2}}
  (new repair ≈ 4 337.5 min assigned → resolved; p50 of {9.7, 4 337.5} = 2 173.6)

[15:31:58Z] GET /analytics/heatmap → 200   (first 3 of 303 features)
{"type":"FeatureCollection","features":[{"type":"Feature","geometry":{"type":"Point","coordinates":[31.23,30.038]},"properties":{"category_id":null,"open_count":15}},{"type":"Feature","geometry":{"type":"Point","coordinates":[31.23,30.034]},"properties":{"category_id":null,"open_count":12}},{"type":"Feature","geometry":{"type":"Point","coordinates":[31.234,30.036]},"properties":{"category_id":null,"open_count":11}},…],"cell_size_deg":0.002,"source":"view","truncated":false}
  total features 303, truncated false

[15:31:58Z] GET /analytics/heatmap?from=2026-12-05T00:00:00Z&to=2026-12-12T15:31:58Z → 200   (first 3 of 303 features)
{"type":"FeatureCollection","features":[{"type":"Feature","geometry":{"type":"Point","coordinates":[31.23,30.038]},"properties":{"category_id":null,"open_count":15}},{"type":"Feature","geometry":{"type":"Point","coordinates":[31.23,30.034]},"properties":{"category_id":null,"open_count":12}},{"type":"Feature","geometry":{"type":"Point","coordinates":[31.234,30.036]},"properties":{"category_id":null,"open_count":11}},…],"cell_size_deg":0.002,"source":"live","truncated":false}
  total features 303, truncated false

[15:31:58Z] GET /analytics/crew-ratings → 200
{"rows":[{"crew_id":1,"avg_speed":5.0,"avg_quality":4.0,"count":1}],"overall":{"avg_speed":5.0,"avg_quality":4.0,"count":1}}
```
Demo database after this check: department 6 `PARKS_MAINT`, category 6 `BROKEN_BENCH` (active) and zone 5 "Live check square" (inactive) now exist; ticket `cd4999b4…` is `CLOSED_VERIFIED` with one rating. A `make reset` removes them.

Bodies for the AC4 calls: bow-tie `{"type":"Polygon","coordinates":[[[10.0,10.0],[10.01,10.01],[10.01,10.0],[10.0,10.01],[10.0,10.0]]]}`, square `{"type":"Polygon","coordinates":[[[10.0,10.0],[10.01,10.0],[10.01,10.01],[10.0,10.01],[10.0,10.0]]]}`. The views refresh every 5 min (§20.5): for the view heatmap and response times, wait one refresh after the repair, or read the live heatmap.

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | `npm run typecheck` failed (TS2739) right after the additive `CategoryOut` fields | openapi-typescript marks output fields that have a `default` as required, although the JSON schema does not list them in `required` | Stopped and reported; Moaz approved adding the two fields to the 6 fixture objects (§2). |
| 2 | `make` is not installed (Windows) | — | Ran the recipes directly: `cd backend && uv run python scripts/export_openapi.py`; `make smoke` could not run (stack not up). |
| 3 | Docker Desktop was not running; launching it from the agent shell was refused by the permission classifier | — | The member started Docker Desktop. |
| 4 | Image pulls / `compose --build` failed (`DeadlineExceeded`, `no such host`) | Docker Hub unreachable from the laptop | Used the cached images for testcontainers; gateway rows → Moaz (§4b). |
| 5 | `GET /analytics/heatmap?category_id=40000` answered `500` | `category_id` is SMALLINT; asyncpg rejects an out-of-range int2 parameter on the client side | `AnalyticsService.heatmap` treats an id outside 1..32 767 as unknown → empty collection without a query (as admin ids already do); `test_heatmap_out_of_range_category_is_empty`. |
| 6 | A "repeated vertex" ring I expected to be invalid was accepted | Consecutive duplicate positions are valid under `ST_IsValid`, and §21.1 does not forbid them | Test case replaced with a collinear (zero-area) ring. |
| 7 | Shared test database across modules (other files expect exactly 5 departments / 5 categories / 4 zones / 5 crews) | Session-scoped PostGIS; `world` truncates only tickets | Each new module tears down its rows by id > seeded max and deletes its audit rows; test zones sit at 10° N 10° E; integration rows are removed by code. |
| 8 | A fixed 1.2 s sleep in the catalog TTL test could be flaky on slow CI | Timing | 3 s injected TTL and a poll (≤ 10 s) for the category to disappear. |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | ~~AC3–AC5 not run through the gateway~~ — **resolved 12 Dec**: Moaz ran §4b on `dev` @ `c84c1fa`, all rows pass. PR #62 had been merged before the live check | — | — |
| 2 | A `PATCH` whose values equal the current ones (or a member re-add with the same values) writes nothing and adds **no** audit row | Matches "only if a value changed" for members; for config rows §21.1 says "every successful write", and a no-op is treated as no write | Architect to confirm (§9). |
| 3 | Out-of-scope edits: the three web fixture files (approved by Moaz, 12 Dec — reason in §2) and `test_api_admin.py` (`SEEDED` gains the two additive fields) | — | — |
| 4 | Port shape: `AdminConfigRepository.begin()` yields one transaction whose methods are the individual reads/writes, instead of "one repository method per write, each its own transaction" | Needed so the use case keeps the 404 → range → reference order inside a single transaction | Architect to confirm (§9). |

## 7. Manual human steps needed
- [x] (done 12 Dec, results in §4b) Moaz: run §4b on a laptop with Docker Hub access (`docker compose up -d --build && make smoke`, then the AC3–AC5 calls as Mona/Sara with `SEED_USER_PASSWORD`) and paste the results into §4b (PR comment that David copies in, or a follow-up commit).

## 8. Contract & architecture checks
- [x] Endpoints / fields / error codes match §21 / SAD Table 4.4; the only new route is `DELETE /crews/{id}/members/{user_id}`; `CategoryOut` additions are the two named in §21.1. No new code beyond `CODE_ALREADY_EXISTS`, `INVALID_GEOMETRY` (SAD Table 4.4).
- [x] `uv run lint-imports` → 9 kept; web eslint boundaries pass.
- [x] No secrets or PII in code, logs, fixtures, or commits; audit `details` hold field names (+ `is_active`) only — never a name, `display_name` or geometry (asserted in tests).
- [x] OpenAPI export updated (`docs/api/openapi-civic.json`) + web types regenerated.
- [x] N/A Design System (no UI).
- [x] No AI attribution in any commit or the PR text.
- [x] Commits authored by `david-atef26`.

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| Record that a no-op `PATCH` (all given values equal the current ones) returns `200` with the current row and writes **no** audit row | Avoids empty `{"fields": []}` audit rows; consistent with the member rule "`CREW_MEMBER_UPDATED` only if something changed" | architecture.md §21.1 (as-built) |
| Record the port shape `AdminConfigRepository.begin()` → `AdminConfigTx` (one transaction, one method per read/write) | Keeps the 404 → range → reference order in one transaction | architecture.md §21.1 (as-built) |
| Index: none proposed | The analytics queries read small views or filter `civic.tickets` by status + `created_at`; nothing measured slow on the test data | — |

## 10. Notes for the next task / reviewer (P6-02, P6-03, P6-06, P6-04)
Real responses captured from the civic app on PostGIS + Redis (testcontainers, not the gateway); ids shortened, no real names or tokens. Timestamps end in `Z`.

**Departments**
```text
POST /departments {"code":"PARKS_MAINT","name":"Parks Maintenance"} → 201
{"id":6,"code":"PARKS_MAINT","name":"Parks Maintenance","is_active":true,"created_at":"2026-12-12T14:34:32.501253Z"}
PATCH /departments/6 {"name":"Parks & Gardens"} → 200
{"id":6,"code":"PARKS_MAINT","name":"Parks & Gardens","is_active":true,"created_at":"2026-12-12T14:34:32.501253Z"}
GET /departments → 200
[{"id":1,"code":"ROADS","name":"Roads","is_active":true,"created_at":"2026-12-12T14:34:32.362921Z"}, …]
```
**`CODE_ALREADY_EXISTS`** (exact body, `trace_id` shortened):
```json
{"type":"https://citypulse.local/problems/code-already-exists","title":"Code already in use","status":409,"detail":"The code PARKS_MAINT is already in use.","instance":"/api/civic/departments","code":"CODE_ALREADY_EXISTS","trace_id":"1726f831…","retryable":false}
```
**Categories**
```text
POST /categories {"code":"BROKEN_BENCH","name":"Broken bench","department_id":6,"sla_hours":72} → 201
{"id":6,"code":"BROKEN_BENCH","name":"Broken bench","department_id":6,"sla_hours":72,"sort_order":6,"is_active":true}
PATCH /categories/6 {"sla_hours":48,"is_active":false} → 200
{"id":6,"code":"BROKEN_BENCH","name":"Broken bench","department_id":6,"sla_hours":48,"sort_order":6,"is_active":false}
GET /categories?include_inactive=true → 200 (MANAGER; others 403 AUTH_ROLE_FORBIDDEN)
[{"id":1,"code":"ROADS_PAVEMENT","name":"Roads & Pavement","department_id":1,"sla_hours":72,"sort_order":1,"is_active":true}, …]
```
**Zones** — **`INVALID_GEOMETRY`** (exact body, `trace_id` shortened):
```json
{"type":"https://citypulse.local/problems/invalid-geometry","title":"Invalid zone boundary","status":422,"detail":"The boundary is not a valid polygon (it crosses itself or has no area).","instance":"/api/civic/zones","code":"INVALID_GEOMETRY","trace_id":"633fbed3…","retryable":false,"errors":[{"field":"boundary","code":"INVALID_GEOMETRY","message":"The boundary is not a valid polygon (it crosses itself or has no area)."}]}
```
(Shape errors — not a Polygon, a hole, open ring, 3 or > 500 positions, out-of-range position — give the same code and field with their own `detail`.)
```text
POST /zones {"name":"Test square","boundary":{…square…}} → 201
{"id":5,"name":"Test square","is_active":true,"boundary":{"type":"Polygon","coordinates":[[[10.0,10.0],[10.01,10.0],[10.01,10.01],[10.0,10.01],[10.0,10.0]]]}}
PATCH /zones/5 {"is_active":false} → 200   (same body, "is_active":false)
```
**Crews and members**
```text
POST /crews {"name":"Parks Crew","zone_id":1,"department_id":6} → 201
{"id":6,"name":"Parks Crew","zone_id":1,"department_id":6,"is_active":true}
PATCH /crews/6 {"zone_id":2} → 200
{"id":6,"name":"Parks Crew","zone_id":2,"department_id":6,"is_active":true}
POST /crews/6/members {"user_id":"280f65e4…","display_name":"Test Worker"} → 201
{"crew_id":6,"user_id":"280f65e4…","display_name":"Test Worker","is_lead":false,"joined_at":"2026-12-12T14:34:32.811015Z"}
POST /crews/6/members {"user_id":"280f65e4…","display_name":"Test Worker","is_lead":true} → 200
{"crew_id":6,"user_id":"280f65e4…","display_name":"Test Worker","is_lead":true,"joined_at":"2026-12-12T14:34:32.811015Z"}
GET /crews/6/members → 200
[{"crew_id":6,"user_id":"280f65e4…","display_name":"Test Worker","is_lead":true,"joined_at":"2026-12-12T14:34:32.811015Z"}]
DELETE /crews/6/members/280f65e4… → 204 (empty body); again → 404
{"type":"https://citypulse.local/problems/not-found","title":"Not found","status":404,"detail":"No crew member with this id.","instance":"/api/civic/crews/6/members/280f65e4…","code":"NOT_FOUND","trace_id":"963ea448…","retryable":false}
```
**Analytics**
```text
GET /analytics/heatmap → 200
{"type":"FeatureCollection","features":[{"type":"Feature","geometry":{"type":"Point","coordinates":[31.236,30.044]},"properties":{"category_id":null,"open_count":5}},{"type":"Feature","geometry":{"type":"Point","coordinates":[31.236,30.072]},"properties":{"category_id":null,"open_count":1}}],"cell_size_deg":0.002,"source":"view","truncated":false}
GET /analytics/heatmap?from=2026-12-05T14:34:33Z&bbox=31.2,30.0,31.3,30.05 → 200
{"type":"FeatureCollection","features":[{"type":"Feature","geometry":{"type":"Point","coordinates":[31.236,30.044]},"properties":{"category_id":null,"open_count":5}}],"cell_size_deg":0.002,"source":"live","truncated":false}
GET /analytics/response-times?group_by=crew → 200
{"rows":[{"group":1,"p50_minutes":68.5,"p90_minutes":89.7,"count":2},{"group":2,"p50_minutes":30.0,"p90_minutes":30.0,"count":1}],"overall":{"p50_minutes":42.0,"p90_minutes":84.4,"count":3}}
GET /analytics/crew-ratings → 200
{"rows":[{"crew_id":1,"avg_speed":5.0,"avg_quality":4.0,"count":2},{"crew_id":2,"avg_speed":5.0,"avg_quality":4.0,"count":1}],"overall":{"avg_speed":5.0,"avg_quality":4.0,"count":3}}
GET /analytics/crew-ratings?from=2026-08-01T00:00:00Z&to=2026-08-02T00:00:00Z → 200
{"rows":[],"overall":null}
GET /analytics/heatmap?from=2026-12-01T00:00:00 → 422 (naive time)
{"type":"https://citypulse.local/problems/validation-failed","title":"Request validation failed","status":422,"detail":"Give the time with an offset or Z (UTC).","instance":"/api/civic/analytics/heatmap","code":"VALIDATION_FAILED","trace_id":"20edbb5a…","retryable":false,"errors":[{"field":"from","code":"INVALID","message":"Give the time with an offset or Z (UTC)."}]}
```
`503` (timeout / DB lost): `code: SERVICE_UNAVAILABLE`, `retryable: true`, header `Retry-After: 5`.

**Routes and documented codes** (all tag `Admin & Analytics`, MANAGER unless noted):
| Route | Success | Documented error codes |
|---|---|---|
| `GET /categories` (any role; `include_inactive=true` MANAGER) | 200 | 401, 403, 422, 503 |
| `POST /categories` | 201 | 401, 403, 409, 422 |
| `PATCH /categories/{category_id}` | 200 | 401, 403, 404, 422 |
| `GET /departments` | 200 | 401, 403 |
| `POST /departments` | 201 | 401, 403, 409, 422 |
| `PATCH /departments/{department_id}` | 200 | 401, 403, 404, 422 |
| `GET /zones` (unchanged) | 200 | 401, 403 |
| `POST /zones` | 201 | 401, 403, 422 |
| `PATCH /zones/{zone_id}` | 200 | 401, 403, 404, 422 |
| `GET /crews` (unchanged) | 200 | 401, 403 |
| `POST /crews` | 201 | 401, 403, 422 |
| `PATCH /crews/{crew_id}` | 200 | 401, 403, 404, 422 |
| `GET /crews/{crew_id}/members` | 200 | 401, 403, 404, 422 |
| `POST /crews/{crew_id}/members` | 201 new / 200 existing | 401, 403, 404, 422 |
| `DELETE /crews/{crew_id}/members/{user_id}` | 204 | 401, 403, 404, 422 |
| `GET /analytics/heatmap` | 200 | 401, 403, 422, 503 |
| `GET /analytics/response-times` | 200 | 401, 403, 422, 503 |
| `GET /analytics/crew-ratings` | 200 | 401, 403, 422, 503 |

Behaviour notes for clients:
- A `PATCH` body needs at least one field; `null` for a given field → `422` on that field; `code` in a `PATCH` → `422` field `code`.
- `POST /crews/{id}/members` without `is_lead` keeps the existing value on a re-add.
- Category/crew/zone ids outside the SMALLINT/INT range answer like unknown ids (`404` in the path, `422` in a body, empty heatmap for `category_id`).
- `GET /categories` (default) shows only active categories of active departments, cached 60 s: a manager change is visible to citizens within 60 s.
