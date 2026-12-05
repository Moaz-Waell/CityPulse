# P1-02 — Completion Report

| Field | Value |
|---|---|
| Task | P1-02 — Civic schema migrations (tables, GiST, partial uniques, materialized views) + deterministic seed |
| Member | Youstina Mamdouh (`YoustinaM`) |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `feat/P1-02-migrations-civic-seed` @ `2383c1c` (code) + this report commit |
| PR | [#17](https://github.com/Moaz-Waell/CityPulse/pull/17) |
| Rebased on `origin/dev` at | `e657bf9` (P1-01 merged; the branch was created from it, so the rebase is a no-op) |
| Overall status | ✅ Complete |

## 1. Summary
- Alembic for schema `civic` (`packages/civic/{alembic.ini,migrations/}`): version table `civic.alembic_version`, `include_schemas` + an `include_name` filter for `civic` only, `search_path civic, public` on the migration connection. Revision `0001_civic_initial` creates the 13 tables, 6 enums, the GiST indexes, the unique constraints, the partial unique index (one ACTIVE work order per ticket), the CHECK constraints (ratings 1–5), every R3 index and an index on every FK.
- The two FR-14 materialized views `mv_defect_heatmap` and `mv_response_times`, each with a plain-column UNIQUE index (so `REFRESH … CONCURRENTLY` works) and `OWNER TO civic_svc`.
- `civic/adapters/models.py` (SQLAlchemy 2.x) is kept identical to the migration. `alembic check` in the tests proves it.
- `infra/seed/seed_manifest.json` holds fixed ids and UUIDs: 5 departments, 5 categories, 4 zones, 10 users (for P1-03), 5 crews and 5 crew members. `python -m civic.seed` **inserts only missing rows** (architect change to R5, §9) and then resets the identity sequences.
- In compose, `migrate-civic` and `seed` now run on every `up` (no profile). `civic` waits for both, and `seed` waits for `migrate-civic`. `make seed` runs `docker compose run --rm seed`.
- Tests: 39 civic tests (testcontainers PostGIS bootstrapped by the real `infra/postgres/init`). They include 29 m vs 31 m, both views refreshing CONCURRENTLY as `civic_svc`, reopen and reassignment response times, seed idempotency, manager edits surviving a reseed, and zone validity and overlap.

## 2. Files created / edited
| Path | Action | What changed |
|---|---|---|
| `backend/packages/civic/alembic.ini` | created | Copied from emergency; header names civic |
| `backend/packages/civic/migrations/env.py` | created | Async online-only env, admin login via `BaseServiceSettings`, `SET search_path TO civic, public` (committed), `version_table_schema="civic"`, `include_schemas` + `include_name`, geography reflection, `compare_type` hook (§5 #1) |
| `backend/packages/civic/migrations/script.py.mako` | created | Same template as identity/emergency |
| `backend/packages/civic/migrations/versions/0001_civic_initial.py` | created | Tables, enums, indexes, constraints, 2 MVs + unique indexes + owner `civic_svc`; downgrade drops everything except the schema |
| `backend/packages/civic/src/civic/adapters/models.py` | created | Declarative models for the 13 tables (naming convention `pk_/fk_/uq_/ix_/ck_`), `Geography` type, `OPEN_TICKET_STATUSES` |
| `backend/packages/civic/src/civic/seed.py` | created | Pydantic-validated manifest (ids unique, FK targets exist, crew members are WORKER users, placeholder phones only); insert-missing-only; sequence reset; prints counts only |
| `backend/packages/civic/Dockerfile` | edited | Copies `alembic.ini` + `migrations/` into `/app` (same as emergency) |
| `backend/packages/civic/tests/conftest.py` | created | P1-01's container helper (skips without Docker, **fails when `CI=true`**), session-scoped; `db`, `seeded`, `manifest_path`, `docker_missing` fixtures |
| `backend/packages/civic/tests/test_migrations.py` | created | 31 tests (R6 + drift + indexes + grants/ownership) |
| `backend/packages/civic/tests/test_seed.py` | created | 8 tests (manifest content, seed twice, manager edits survive, missing row re-inserted, sequences, zones) |
| `infra/seed/seed_manifest.json` | created | R5 manifest |
| `infra/seed/README.md` | created | What the manifest holds, who loads which part, insert-missing-only, "changes need `make reset`" |
| `compose.yaml` | edited | **Only** `migrate-civic` (real command, no profile), `seed` (real command, `DB_NAME`, `/seed` mount, no profile, no MinIO secrets or dependency, waits for `migrate-civic`), and `civic.depends_on` (+ `migrate-civic`, + `seed`) |
| `Makefile` | edited | **Only** the `seed` target |
| `docs/m3/reports/P1-02_REPORT.md` | created | This report |

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| `backend/packages/civic/tests/conftest.py` | Both test files share one PostGIS container. Approved by the member before coding ("copy P1-01's into packages/civic/tests/conftest.py … don't build a shared harness"). |
| `compose.yaml` → `civic.depends_on.seed` | Inside the allowed `depends_on` of `civic`. AC1 says `seed` exits before `civic` starts; R7 only names `migrate-civic`. Mentioned here so the reviewer sees it. |

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ | Clean volumes (`down -v` removed `citypulse_pgdata`, `citypulse_miniodata`). `up -d --build` log: `migrate-civic-1 Exited` → `seed-1 Started` → `seed-1 Exited` → `civic-1 Started`. `ps`: `migrate-civic Exited (0)`, `seed Exited (0)`, all services `healthy`. `SMOKE_STRICT=1` smoke `exit=0` (§4) |
| AC2 | ✅ | `\dt civic.*` = 13 tables + `alembic_version` (14 rows); `\dm+ civic.*` = `mv_defect_heatmap`, `mv_response_times`, both owner `civic_svc` (§4) |
| AC3 | ✅ | Counts `5 5 4 5 5`. The second seed (`docker compose run --rm seed`) printed `(0 inserted)` for all 5 tables (§4). `make` is not installed on this laptop, so the target's recipe was run directly (§5 #3) |
| AC4 | ✅ | `39 passed`. 30 m: `distances [('464610e8', '29.00'), ('25c47538', '31.00')] -> match [(UUID('464610e8-…'), 'SUBMITTED', 0)]`: the ticket 29.00 m away matches, the one 31.00 m away does not. Both MVs refresh CONCURRENTLY as `civic_svc` (tests and live stack, §4) |
| AC5 | ✅ | PR #17 CI on `ac41af4`: `backend` ✅ (includes "Alembic single head", 3 packages) · `agent-docs` ✅ · `protected-docs` ✅ · `no-ai-attribution` ✅ (§4). Local equivalents also green: ruff, format, mypy, lint-imports `9 kept`, full `pytest -q` `152 passed`, OpenAPI check |
| AC6 | ✅ | Every §5 command run; output in §4 |

## 4. Verification commands — real results
```text
$ cd backend && uv sync --all-packages
Resolved 127 packages in 2ms
Checked 116 packages in 27ms
$ uv run ruff check .
All checks passed!
$ uv run ruff format --check .
71 files already formatted
$ uv run mypy packages scripts
Success: no issues found in 64 source files
$ uv run lint-imports
Contracts: 9 kept, 0 broken.
$ uv run pytest -q packages/civic
39 passed in 9.56s
$ uv run alembic -c packages/civic/alembic.ini heads
0001_civic_initial (head)

# extra (CI "Alembic single head" loop + full suite + OpenAPI check)
packages/civic/alembic.ini: 0001_civic_initial (head)
packages/emergency/alembic.ini: 0001_emergency_initial (head)
packages/identity/alembic.ini: 0001_identity_initial (head)
$ uv run pytest -q
152 passed in 18.64s
$ uv run python scripts/export_openapi.py --check
OpenAPI files up to date: identity, civic, emergency

# 30 m result (pytest -s, test_nearby_30m_query)
30 m query: distances [('464610e8', '29.00'), ('25c47538', '31.00')] -> match [(UUID('464610e8-2ead-4a96-9173-b57d6d08fcbf'), 'SUBMITTED', 0)]
```

```text
$ docker compose down -v
 Volume citypulse_miniodata Removed
 Volume citypulse_pgdata Removed
 Network citypulse_backend Removed
 Network citypulse_edge Removed
$ docker compose up -d --build            (exit 0; ordering lines)
 Container citypulse-postgres-1 Healthy
 Container citypulse-migrate-civic-1 Started
 Container citypulse-migrate-civic-1 Exited
 Container citypulse-seed-1 Started
 Container citypulse-migrate-emergency-1 Exited
 Container citypulse-migrate-identity-1 Exited
 Container citypulse-seed-1 Exited
 Container citypulse-civic-1 Started
$ docker compose ps -a --format 'table {{.Service}}\t{{.State}}\t{{.Health}}'
SERVICE             STATE     HEALTH
civic               running   healthy
emergency           running   healthy
gateway             running   healthy
identity            running   healthy
migrate-civic       exited
migrate-emergency   exited
migrate-identity    exited
minio               running   healthy
minio-init          exited
postgres            running   healthy
redis               running   healthy
seed                exited
worker              running   healthy
(one-shot jobs: migrate-civic / migrate-emergency / migrate-identity / minio-init / seed: Exited (0))
$ docker compose logs seed
seed: civic.departments: 5 rows (5 inserted)
seed: civic.categories: 5 rows (5 inserted)
seed: civic.zones: 4 rows (4 inserted)
seed: civic.crews: 5 rows (5 inserted)
seed: civic.crew_members: 5 rows (5 inserted)
$ docker compose exec postgres psql -U postgres -d citypulse_db -c '\dt civic.*' -c '\dm+ civic.*'
 Schema |         Name          | Type  |  Owner
 civic  | alembic_version       | table | postgres
 civic  | audit_log             | table | postgres
 civic  | categories            | table | postgres
 civic  | crew_members          | table | postgres
 civic  | crews                 | table | postgres
 civic  | departments           | table | postgres
 civic  | disputes              | table | postgres
 civic  | ratings               | table | postgres
 civic  | ticket_media          | table | postgres
 civic  | ticket_status_history | table | postgres
 civic  | ticket_subscribers    | table | postgres
 civic  | tickets               | table | postgres
 civic  | work_orders           | table | postgres
 civic  | zones                 | table | postgres
(14 rows)
 Schema |       Name        |       Type        |   Owner   | Persistence | Access method |    Size
 civic  | mv_defect_heatmap | materialized view | civic_svc | permanent   | heap          | 8192 bytes
 civic  | mv_response_times | materialized view | civic_svc | permanent   | heap          | 8192 bytes
(2 rows)
$ docker compose exec postgres psql -U postgres -d citypulse_db -c "select (select count(*) from civic.departments) d, …"
 d | c | z | cr | m
---+---+---+----+---
 5 | 5 | 4 |  5 | 5
$ docker compose run --rm seed
seed: civic.departments: 5 rows (0 inserted)
seed: civic.categories: 5 rows (0 inserted)
seed: civic.zones: 4 rows (0 inserted)
seed: civic.crews: 5 rows (0 inserted)
seed: civic.crew_members: 5 rows (0 inserted)
$ SMOKE_STRICT=1 bash infra/scripts/smoke.sh
== containers   (all services running/healthy; migrate-*, minio-init, seed Exited (0))
== gateway
GET /healthz -> 200
== services through the gateway
GET /api/identity/openapi.json -> 200 application/json
GET /api/civic/openapi.json -> 200 application/json
GET /api/emergency/openapi.json -> 200 application/json
smoke: done
smoke exit=0

# extra: live stack, refresh as the worker's login
$ psql … "SET ROLE civic_svc; SET search_path = civic, public;
          REFRESH MATERIALIZED VIEW CONCURRENTLY mv_defect_heatmap;
          REFRESH MATERIALIZED VIEW CONCURRENTLY mv_response_times; SELECT current_user, …"
 civic_svc    |    0 |  0
```
The commands above were re-run after the rebase on `origin/dev`. `origin/dev` did not move (`e657bf9`), so the code is identical and the results are unchanged.

**PR CI (mandatory, D-M3-17):** PR #17, head `ac41af4`: `backend ✅ · agent-docs ✅ · protected-docs ✅ · no-ai-attribution ✅`
```text
$ gh pr checks 17
agent-docs         pass  6s     https://github.com/Moaz-Waell/CityPulse/actions/runs/47530058221/job/145704999522
backend            pass  1m46s  https://github.com/Moaz-Waell/CityPulse/actions/runs/47530058093/job/145704999722
no-ai-attribution  pass  6s     https://github.com/Moaz-Waell/CityPulse/actions/runs/47530058221/job/145704999774
protected-docs     pass  10s    https://github.com/Moaz-Waell/CityPulse/actions/runs/47530058221/job/145704999799
```

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | With `search_path civic, public` on the migration connection, `alembic check` reported a "type change" on every enum column (`ENUM(..., name='ticket_status')` vs `ENUM(..., schema='civic')`). | SQLAlchemy reflects an enum **without** its schema when `pg_type_is_visible()` is true (`postgresql/base.py`: `if not enum["visible"]: kwargs["schema"] = …`), and the search_path makes civic's types visible. | **Approved by the architect:** a `compare_type` hook in `env.py`. When the reflected type is a schema-less `ENUM` and the model's is `civic.<name>`, it compares name + labels. Every other type returns `None` (Alembic default). Test `test_check_detects_drift[enum-label]` (renames `OPEN`→`OPENED`) proves real enum drift is still caught. |
| 2 | First `docker compose up`: MinIO `FATAL … Invalid credentials`, so nothing started. | **Setup, not code:** on the first `up` before `make keys`, Docker Desktop created the missing `infra/secrets/*` paths as **folders**. | The member deleted them, regenerated the secrets and started from clean volumes. |
| 3 | `make` is not installed on this Windows laptop. | Tooling. | Ran the commands behind the targets directly (`docker compose run --rm seed`, `bash infra/scripts/smoke.sh`). |
| 4 | The first stack attempt with `docker compose down -v` was refused by the agent's permission mode (it deletes volumes). | Safety guard. | The member approved it explicitly; it was then run as written in §5. |
| 5 | Test modules could not import helpers from `conftest.py`. | pytest runs with `--import-mode=importlib`. | Helpers are exposed as fixtures (`seeded`, `manifest_path`, `docker_missing`); the tests type them `Any`. |
| 6 | The geography drift case could not use `zones.boundary` or `tickets.location`. | `ALTER … TYPE … USING NULL` fails on NOT NULL columns with rows / FKs, and `tickets.location` is used by `mv_defect_heatmap`. | The drift case uses the nullable `ticket_media.capture_location`. |
| 7 | The "no secrets in manifest" test matched the word "passwords" in the manifest's description. | The test checked free text. | It now asserts each user has exactly the keys `id, full_name, phone_number, role, kyc_status`. |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | PR CI not run yet. | AC5 only verified locally. | Open the PR, paste the checks into §4. |
| 2 | SAD Table 4.4 `GET /analytics/heatmap?category_id&from&to&bbox` has a time filter, but R4's `mv_defect_heatmap(category_id, cell, open_count)` has no time column. | P6-01 cannot apply `from`/`to` to the heatmap. | Architect decision (§9): either the heatmap shows the current open state (ignore `from/to`), or a later revision adds e.g. `created_day` to the MV key. |
| 3 | `Makefile` `migrate` (P1-01's line) still ends with `(docker compose run --rm migrate-civic \|\| true)`. | Now that the civic migration is real, a civic failure would be hidden by `make migrate`. | Outside my fence (only `seed` target allowed). Drop `\|\| true` in the next Makefile-owning PR (§9). |
| 4 | Manifest changes reach an existing database only after a volume reset. | Intentional (insert-missing-only, §9). | Documented in `infra/seed/README.md`. |

## 7. Manual human steps needed
- [ ] Run `make keys` (or `bash infra/scripts/gen-keys.sh`) **before** the first `docker compose up`. If `infra/secrets/*` already exist as folders (Docker Desktop creates them when the files are missing), delete them, then regenerate.
- [ ] Open the PR and paste its CI checks into §4.

## 8. Contract & architecture checks
- [x] Tables, columns, enums and constraints match architecture.md §4.2 / SAD Table 3.16 / `data-erd-civic.puml`. Difference: `tickets.severity` has `DEFAULT 'MEDIUM'` (architect-approved, §10). Additions within R3 ("index every FK"): `ix_categories_department_id`, `ix_crews_zone_id`, `ix_crews_department_id`, `ix_tickets_zone_id`, `ix_work_orders_ticket_id`, `ix_ticket_media_ticket_id`, `ix_ticket_media_work_order_id`, `ix_disputes_photo_media_id` (test `test_every_foreign_key_is_indexed`). No endpoints or error codes in this task.
- [x] `uv run lint-imports`: 9 kept, 0 broken (`civic.seed` imports only `citypulse_common`, sqlalchemy and pydantic).
- [x] No secrets or PII: the manifest has no passwords, and its phones are `+2010000000NN` placeholders (validated by the loader's regex). The seed prints counts only (test asserts no `+20` in its output). Test passwords are random per run, in a temp dir.
- [x] OpenAPI unchanged (`export_openapi.py --check` → up to date).
- [x] Design System: n/a (no UI).
- [x] No AI attribution in any commit (no `Co-Authored-By` AI trailer, no "Generated with …", no session link).
- [x] Commits authored by `YoustinaM`.

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| **Architect-approved change to R5:** the seed is **insert-missing-only** (`ON CONFLICT DO NOTHING`; `crew_members` on its PK `(crew_id, user_id)`; config tables without a conflict target, so a seeded `code` that a manager reused cannot fail the job and block `civic`), then sequences are reset to `max(id)` as before. | The seed runs on every `docker compose up` (D-M3-19), and a manager's runtime config edits (QA 5.5, ADR-009) must survive restarts. Tests: `test_reseed_keeps_a_managers_edits` (name, `sla_hours`, `is_active`, `is_lead` stay changed), `test_reseed_inserts_only_missing_rows`. | `docs/m3/tasks/P1-02.md` R5 wording; `docs/m3/progress_implementation.md` |
| Document `tickets.severity DEFAULT 'MEDIUM'`. | Intake (`POST /tickets`) carries no severity; only triage sets it (SAD Table 4.4), but the column is NOT NULL. | architecture.md §4.2, `data-erd-civic.puml` (`severity : ticket_severity = MEDIUM`) |
| **Decided (architect):** heatmap time filter (§6 #2). `mv_defect_heatmap` stays as built: the **current open state**, with no time column. When `from`/`to` are given, P6-01 aggregates live on `civic.tickets` by `created_at` (range max 90 days). | SAD Table 4.4 `from&to` vs the R4 MV shape. | SAD Table 4.4 / architecture.md §7, P6-01 prompt |
| Remove `\|\| true` from `make migrate` (§6 #3): **done in P1-04**. | Hides a failing civic migration. | `Makefile` (P1-04) |
| Move the duplicated PostGIS test harness (identity, emergency, civic `test_migrations`/`conftest`) into P1-04's shared harness. | Three copies of the same fixture. | P1-04 |

## 10. Notes for the next task / reviewer
**Seed users (for P1-03 `identity.cli seed-users`; phones deliberately omitted, see the manifest):**

| `id` | `full_name` | `role` | `kyc_status` | crew |
|---|---|---|---|---|
| `7c1a0000-0000-4000-8000-000000000001` | Mona Manager | MANAGER | VERIFIED | — |
| `7c1a0000-0000-4000-8000-000000000002` | Dina Dispatcher | DISPATCHER | VERIFIED | — |
| `7c1a0000-0000-4000-8000-000000000003` | Karim Dispatcher | DISPATCHER | VERIFIED | — |
| `7c1a0000-0000-4000-8000-000000000004` | Omar Roads Worker | WORKER | VERIFIED | 1 Downtown Roads Crew (lead) |
| `7c1a0000-0000-4000-8000-000000000005` | Hassan Lighting Worker | WORKER | VERIFIED | 2 Zamalek Lighting Crew (lead) |
| `7c1a0000-0000-4000-8000-000000000006` | Youssef Water Worker | WORKER | VERIFIED | 3 Garden City Water Crew (lead) |
| `7c1a0000-0000-4000-8000-000000000007` | Mahmoud Waste Worker | WORKER | VERIFIED | 4 Dokki Waste Crew (lead) |
| `7c1a0000-0000-4000-8000-000000000008` | Tarek Parks Worker | WORKER | VERIFIED | 5 Downtown Parks Crew (lead) |
| `7c1a0000-0000-4000-8000-000000000009` | Sara Citizen | CITIZEN | VERIFIED | — |
| `7c1a0000-0000-4000-8000-000000000010` | Ali Citizen | CITIZEN | UNVERIFIED | — |

Staff `kyc_status` = VERIFIED is my choice (R5 only fixes the citizens). P1-03 may override it for staff.

**Materialized views (for P6-01 and the P5-02 refresh timer):**
- `civic.mv_defect_heatmap(category_id smallint, cell geometry(Point,4326), open_count integer)`. Counts tickets in the 8 open states (SUBMITTED, TRIAGED, ASSIGNED, EN_ROUTE, IN_PROGRESS, RESOLVED, DISPUTED_ESCALATED, REOPENED), grouped by `category_id` and `ST_SnapToGrid(location::geometry, 0.002)`. Unique index `uq_mv_defect_heatmap_category_id_cell`.
- `civic.mv_response_times(work_order_id uuid, ticket_id uuid, category_id smallint, crew_id integer, assigned_at timestamptz, resolved_at timestamptz, minutes_to_resolve numeric)`. `minutes_to_resolve` is rounded to 2 decimals. Unique index `uq_mv_response_times_work_order_id`.
  - **Attribution rule:** `ticket_status_history` has no `work_order_id`. A work order owns the ticket's **first RESOLVED** transition at or after its own `assigned_at` and before the ticket's next work-order `assigned_at`. Test: RESOLVED → DISPUTED_ESCALATED → REOPENED → reassigned → RESOLVED gives 2 rows, 90.00 and 45.50 minutes.
- Both views are owned by `civic_svc`. P5-02 refreshes them with `REFRESH MATERIALIZED VIEW CONCURRENTLY civic.mv_…` as `civic_svc` (verified in tests and on the live stack).

**Other facts:**
- `tickets.severity` is `NOT NULL DEFAULT 'MEDIUM'` (architect-approved). The intake consumer (P3) may omit it; triage sets the real value.
- **Zone lookup:** use `ST_Within(location::geometry, boundary::geometry)` (or `ST_Covers`) **ordered by `zones.id` and take the lowest**. The zone overlap test runs on geometry: geography edges are geodesic, so the Garden City/Downtown (lat 30.040) and Dokki/Zamalek (lng 31.212) rectangles that share an edge can overlap by a few centimetres as geography. A point within about 5 cm of a shared edge may therefore match two zones.
- Names are `civic.alembic_version` and `civic.tickets`. `civic_svc`'s search_path is `civic, public`, so unqualified `tickets` works for P1-04's integration tests (the tests here insert unqualified as `civic_svc`).
- Seeded config ids are 1..N, and the identity sequences continue from `max(id)`, so a manager's first new department gets id 6 and the first new zone id 5 (tested).
- `docker compose run --rm seed` also re-runs `migrate-civic` (a dependency; an Alembic no-op at head).
