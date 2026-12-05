# P1-01 — Completion Report

| Field | Value |
|---|---|
| Task | P1-01 — Alembic + full migrations for `identity_db` and schema `emergency`; migration jobs run on every `up` |
| Member | Shahd Osama |
| Agent / model | Claude Code — Opus 5.5 |
| Branch | `feat/P1-01-migrations-identity-emergency` @ `7d8f6af` (code; this report is the next commit) |
| PR | [#15](https://github.com/Moaz-Waell/CityPulse/pull/15) |
| Rebased on `origin/dev` at | `8faf759` |
| Overall status | ✅ Complete |

## 1. Summary
- One Alembic environment and one initial revision for `identity_db` (6 tables, 5 enums) and for schema `emergency` (5 tables, 5 enums).
- SQLAlchemy 2.x models for both stores. `alembic check` in the tests proves that models and migrations are identical.
- `migrate-identity` and `migrate-emergency` run in the default profile as the admin login. `identity` / `emergency` start only after their job exited 0.
- `make migrate`, and a CI step "Alembic single head" that loops over `packages/*/alembic.ini` (civic is picked up automatically).
- Tests run on `postgis/postgis:18-3.6` bootstrapped by the **real** `infra/postgres/init` scripts, so the grant tests check the grants the stack really uses.

**Additions requested by the member at "go" (not in the Task Prompt):**
1. **Version table per schema.** civic and emergency share `citypulse_db`, so `emergency/migrations/env.py` sets `version_table_schema="emergency"` and `include_schemas=True`, with an `include_name` filter that keeps only schema `emergency` (ignores PostGIS in `public`, and `civic`). `test_version_table_is_in_schema_emergency` asserts that `emergency.alembic_version` is the only one in the database. P1-02 must do the same with `civic`.
2. **No silent skip in CI.** The container tests skip without Docker on a laptop, but fail when `CI=true`. Covered by `test_missing_docker_fails_in_ci_and_skips_locally` and by two real runs without Docker (§4).

Also requested: PostGIS is never created by the migration. If it is missing, `0001_emergency_initial` stops with a message that names `infra/postgres/init/01-extensions.sql` (`test_upgrade_without_postgis_fails_clearly`).

## 2. Files created / edited
| Path | Action | What changed |
|---|---|---|
| `backend/packages/{identity,emergency}/alembic.ini` | created | `script_location = %(here)s/migrations` (same file works in `backend/` and `/app`); no URL |
| `backend/packages/{identity,emergency}/migrations/env.py` | created | Async, online only; URL from `BaseServiceSettings` + secret file |
| `backend/packages/{identity,emergency}/migrations/script.py.mako` | created | Revision template |
| `backend/packages/identity/migrations/versions/0001_identity_initial.py` | created | R1 |
| `backend/packages/emergency/migrations/versions/0001_emergency_initial.py` | created | R2 + PostGIS check |
| `backend/packages/{identity,emergency}/src/*/adapters/models.py` | created | ORM models |
| `backend/packages/{identity,emergency}/tests/test_migrations.py` | created | R6 + the additions above |
| `backend/packages/{identity,emergency}/Dockerfile` | edited | Copy `alembic.ini` + `migrations/` to `/app` |
| `compose.yaml` | edited | The two migrate blocks, `depends_on` of `identity` / `emergency`, and the comment above the jobs |
| `Makefile` | edited | Target `migrate` (+ `.PHONY`) |
| `.github/workflows/backend.yml` | edited | Step "Alembic single head" |
| `docs/m3/reports/P1-01_REPORT.md` | created | This report |

### Out-of-scope edits
| Path | Why it was necessary |
|---|---|
| none | — |

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ | Clean volumes: both jobs `Exited (0)`; `migrate-identity` finished 01:05:50.100 → `identity` started 01:05:50.317; `migrate-emergency` finished 01:05:49.966 → `emergency` started 01:05:50.544. Strict smoke green |
| AC2 | ✅ | `\dt` output in §4 (identity_db also lists its own `alembic_version`) |
| AC3 | ✅ | Re-run printed no "Running upgrade"; `pg_dump -s` of both databases identical before/after. `make` is not installed on this laptop, so the three `docker compose run` lines of the target were run directly; the Makefile target itself was not executed |
| AC4 | ✅ | `test_upgrade_downgrade_upgrade` in both packages; 39 passed |
| AC5 | ✅ | `\d+` output in §4; differences between the docs are in §8 |
| AC6 | ✅ | PR #15 @ `437a3aa`: `backend` (incl. "Alembic single head"), `agent-docs`, `protected-docs`, `no-ai-attribution` all pass (§4) |
| AC7 | ✅ | §4 |

## 4. Verification commands — real results
```text
$ uv sync --all-packages                      -> ok
$ uv run ruff check .                         -> All checks passed!
$ uv run ruff format --check .                -> 64 files already formatted
$ uv run mypy packages scripts                -> Success: no issues found in 57 source files
$ uv run lint-imports                         -> Contracts: 9 kept, 0 broken.
$ uv run pytest -q packages/identity packages/emergency
39 passed in 11.35s
$ uv run pytest -q                            -> 119 passed in 12.57s
$ uv run python scripts/export_openapi.py --check
OpenAPI files up to date: identity, civic, emergency
$ for f in packages/*/alembic.ini; do uv run alembic -c "$f" heads; done
0001_emergency_initial (head)
0001_identity_initial (head)

# Without Docker (DOCKER_HOST pointed at a closed port)
$ CI=     uv run pytest -q packages/identity packages/emergency   -> 16 passed, 23 skipped
$ CI=true uv run pytest -q packages/identity packages/emergency   -> 16 passed, 23 errors
  ERROR ...::test_emergency_svc_can_only_read - Failed: Docker is required in CI: DockerException

$ docker compose down -v && docker compose up -d --build          -> exit 0
$ docker compose ps -a
civic               running   healthy
emergency           running   healthy
gateway             running   healthy
identity            running   healthy
migrate-emergency   exited    Exited (0)
migrate-identity    exited    Exited (0)
minio               running   healthy
minio-init          exited    Exited (0)
postgres            running   healthy
redis               running   healthy
worker              running   healthy

$ psql -d identity_db -c '\dt'
 public | alembic_version, audit_log, device_tokens, kyc_records, otp_attempts, refresh_tokens, users   (7 rows)
$ psql -d citypulse_db -c '\dt emergency.*'
 emergency | alembic_version, audit_log, emergencies, emergency_calls, emergency_status_history, emergency_tracks   (6 rows)
$ psql -d citypulse_db -c '\dt public.*'
 public | spatial_ref_sys   (1 row: no alembic_version in public)

$ SMOKE_STRICT=1 bash infra/scripts/smoke.sh
GET /healthz -> 200
GET /api/identity/openapi.json -> 200 application/json
GET /api/civic/openapi.json -> 200 application/json
GET /api/emergency/openapi.json -> 200 application/json
smoke: done

$ docker compose run --rm migrate-identity && docker compose run --rm migrate-emergency && (docker compose run --rm migrate-civic || true)
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.
(same two lines for emergency; no "Running upgrade")
migrate-civic: added in P1-01        <- P0-01 placeholder, replaced by P1-02
$ diff <pg_dump -s before> <pg_dump -s after>                     -> no difference
```
(`\dt` rows are condensed to one line per schema; build output and container-start lines are trimmed.)

### `\d+` output (AC5)
```text
                                                             Table "public.users"
      Column       |           Type           | Collation | Nullable |      Default      | Storage  | Compression | Stats target | Description
-------------------+--------------------------+-----------+----------+-------------------+----------+-------------+--------------+-------------
 id                | uuid                     |           | not null | gen_random_uuid() | plain    |             |              |
 phone_number      | text                     |           | not null |                   | extended |             |              |
 full_name         | character varying(120)   |           | not null |                   | extended |             |              |
 password_hash     | text                     |           | not null |                   | extended |             |              |
 role              | user_role                |           | not null |                   | plain    |             |              |
 kyc_status        | kyc_status               |           | not null |                   | plain    |             |              |
 phone_verified_at | timestamp with time zone |           |          |                   | plain    |             |              |
 home_lat          | numeric(9,6)             |           |          |                   | main     |             |              |
 home_lng          | numeric(9,6)             |           |          |                   | main     |             |              |
 address_details   | jsonb                    |           |          |                   | extended |             |              |
 is_active         | boolean                  |           | not null |                   | plain    |             |              |
 created_at        | timestamp with time zone |           | not null | now()             | plain    |             |              |
 updated_at        | timestamp with time zone |           | not null | now()             | plain    |             |              |
Indexes:
    "pk_users" PRIMARY KEY, btree (id)
    "uq_users_phone_number" UNIQUE CONSTRAINT, btree (phone_number)
Referenced by:
    TABLE "audit_log" CONSTRAINT "fk_audit_log_actor_id_users" FOREIGN KEY (actor_id) REFERENCES users(id)
    TABLE "device_tokens" CONSTRAINT "fk_device_tokens_user_id_users" FOREIGN KEY (user_id) REFERENCES users(id)
    TABLE "kyc_records" CONSTRAINT "fk_kyc_records_user_id_users" FOREIGN KEY (user_id) REFERENCES users(id)
    TABLE "refresh_tokens" CONSTRAINT "fk_refresh_tokens_user_id_users" FOREIGN KEY (user_id) REFERENCES users(id)
Not-null constraints:
    "users_id_not_null" NOT NULL "id"
    "users_phone_number_not_null" NOT NULL "phone_number"
    "users_full_name_not_null" NOT NULL "full_name"
    "users_password_hash_not_null" NOT NULL "password_hash"
    "users_role_not_null" NOT NULL "role"
    "users_kyc_status_not_null" NOT NULL "kyc_status"
    "users_is_active_not_null" NOT NULL "is_active"
    "users_created_at_not_null" NOT NULL "created_at"
    "users_updated_at_not_null" NOT NULL "updated_at"
Access method: heap

                                                            Table "public.kyc_records"
        Column         |           Type           | Collation | Nullable |      Default      | Storage  | Compression | Stats target | Description
-----------------------+--------------------------+-----------+----------+-------------------+----------+-------------+--------------+-------------
 id                    | uuid                     |           | not null | gen_random_uuid() | plain    |             |              |
 user_id               | uuid                     |           | not null |                   | plain    |             |              |
 status                | kyc_record_status        |           | not null |                   | plain    |             |              |
 national_id_encrypted | bytea                    |           |          |                   | extended |             |              |
 national_id_hmac      | bytea                    |           |          |                   | extended |             |              |
 ocr_fields_encrypted  | bytea                    |           |          |                   | extended |             |              |
 id_front_key          | text                     |           | not null |                   | extended |             |              |
 id_back_key           | text                     |           | not null |                   | extended |             |              |
 selfie_key            | text                     |           | not null |                   | extended |             |              |
 face_match_score      | numeric(4,3)             |           |          |                   | main     |             |              |
 liveness_passed       | boolean                  |           |          |                   | plain    |             |              |
 rejection_reason      | text                     |           |          |                   | extended |             |              |
 submitted_at          | timestamp with time zone |           | not null |                   | plain    |             |              |
 verified_at           | timestamp with time zone |           |          |                   | plain    |             |              |
Indexes:
    "pk_kyc_records" PRIMARY KEY, btree (id)
    "ix_kyc_records_user_id" btree (user_id)
    "uq_kyc_records_national_id_hmac_verified" UNIQUE, btree (national_id_hmac) WHERE status = 'VERIFIED'::kyc_record_status
    "uq_kyc_records_user_id_verified" UNIQUE, btree (user_id) WHERE status = 'VERIFIED'::kyc_record_status
Foreign-key constraints:
    "fk_kyc_records_user_id_users" FOREIGN KEY (user_id) REFERENCES users(id)
Not-null constraints:
    "kyc_records_id_not_null" NOT NULL "id"
    "kyc_records_user_id_not_null" NOT NULL "user_id"
    "kyc_records_status_not_null" NOT NULL "status"
    "kyc_records_id_front_key_not_null" NOT NULL "id_front_key"
    "kyc_records_id_back_key_not_null" NOT NULL "id_back_key"
    "kyc_records_selfie_key_not_null" NOT NULL "selfie_key"
    "kyc_records_submitted_at_not_null" NOT NULL "submitted_at"
Access method: heap

                                                       Table "emergency.emergencies"
       Column        |             Type             | Collation | Nullable | Default | Storage  | Compression | Stats target | Description
---------------------+------------------------------+-----------+----------+---------+----------+-------------+--------------+-------------
 id                  | uuid                         |           | not null |         | plain    |             |              |
 reporter_id         | uuid                         |           | not null |         | plain    |             |              |
 reporter_phone      | text                         |           |          |         | extended |             |              |
 reporter_kyc_status | emergency.kyc_status         |           | not null |         | plain    |             |              |
 branch              | emergency.emergency_branch   |           | not null |         | plain    |             |              |
 sub_type            | character varying(40)        |           |          |         | extended |             |              |
 priority            | emergency.emergency_priority |           | not null |         | plain    |             |              |
 status              | emergency.emergency_status   |           | not null |         | plain    |             |              |
 initial_location    | geography(Point,4326)        |           | not null |         | main     |             |              |
 audio_key           | text                         |           |          |         | extended |             |              |
 handled_by          | uuid                         |           |          |         | plain    |             |              |
 last_event_seq      | integer                      |           | not null |         | plain    |             |              |
 created_at          | timestamp with time zone     |           | not null |         | plain    |             |              |
 acknowledged_at     | timestamp with time zone     |           |          |         | plain    |             |              |
 dispatched_at       | timestamp with time zone     |           |          |         | plain    |             |              |
 on_scene_at         | timestamp with time zone     |           |          |         | plain    |             |              |
 closed_at           | timestamp with time zone     |           |          |         | plain    |             |              |
Indexes:
    "pk_emergencies" PRIMARY KEY, btree (id)
    "ix_emergencies_initial_location" gist (initial_location)
    "ix_emergencies_status_created_at" btree (status, created_at)
Referenced by:
    TABLE "emergency.emergency_calls" CONSTRAINT "fk_emergency_calls_emergency_id_emergencies" FOREIGN KEY (emergency_id) REFERENCES emergency.emergencies(id)
    TABLE "emergency.emergency_status_history" CONSTRAINT "fk_emergency_status_history_emergency_id_emergencies" FOREIGN KEY (emergency_id) REFERENCES emergency.emergencies(id)
    TABLE "emergency.emergency_tracks" CONSTRAINT "fk_emergency_tracks_emergency_id_emergencies" FOREIGN KEY (emergency_id) REFERENCES emergency.emergencies(id)
Not-null constraints:
    "emergencies_id_not_null" NOT NULL "id"
    "emergencies_reporter_id_not_null" NOT NULL "reporter_id"
    "emergencies_reporter_kyc_status_not_null" NOT NULL "reporter_kyc_status"
    "emergencies_branch_not_null" NOT NULL "branch"
    "emergencies_priority_not_null" NOT NULL "priority"
    "emergencies_status_not_null" NOT NULL "status"
    "emergencies_initial_location_not_null" NOT NULL "initial_location"
    "emergencies_last_event_seq_not_null" NOT NULL "last_event_seq"
    "emergencies_created_at_not_null" NOT NULL "created_at"
Access method: heap

                                                 Table "emergency.emergency_calls"
     Column      |           Type           | Collation | Nullable | Default | Storage  | Compression | Stats target | Description
-----------------+--------------------------+-----------+----------+---------+----------+-------------+--------------+-------------
 id              | uuid                     |           | not null |         | plain    |             |              |
 emergency_id    | uuid                     |           | not null |         | plain    |             |              |
 dispatcher_id   | uuid                     |           | not null |         | plain    |             |              |
 twilio_call_sid | text                     |           |          |         | extended |             |              |
 status          | emergency.call_status    |           | not null |         | plain    |             |              |
 last_event_seq  | integer                  |           | not null |         | plain    |             |              |
 requested_at    | timestamp with time zone |           | not null |         | plain    |             |              |
 answered_at     | timestamp with time zone |           |          |         | plain    |             |              |
 ended_at        | timestamp with time zone |           |          |         | plain    |             |              |
 duration_sec    | integer                  |           |          |         | plain    |             |              |
Indexes:
    "pk_emergency_calls" PRIMARY KEY, btree (id)
    "ix_emergency_calls_emergency_id" btree (emergency_id)
    "uq_emergency_calls_twilio_call_sid" UNIQUE CONSTRAINT, btree (twilio_call_sid)
Foreign-key constraints:
    "fk_emergency_calls_emergency_id_emergencies" FOREIGN KEY (emergency_id) REFERENCES emergency.emergencies(id)
Not-null constraints:
    "emergency_calls_id_not_null" NOT NULL "id"
    "emergency_calls_emergency_id_not_null" NOT NULL "emergency_id"
    "emergency_calls_dispatcher_id_not_null" NOT NULL "dispatcher_id"
    "emergency_calls_status_not_null" NOT NULL "status"
    "emergency_calls_last_event_seq_not_null" NOT NULL "last_event_seq"
    "emergency_calls_requested_at_not_null" NOT NULL "requested_at"
Access method: heap
```

**PR CI (mandatory, D-M3-17):** PR #15 @ `437a3aa`: backend ✅ · agent-docs ✅ · protected-docs ✅ · no-ai-attribution ✅

```text
$ gh pr checks 15
agent-docs          pass  6s
backend             pass  1m23s
no-ai-attribution   pass  6s
protected-docs      pass  4s
```

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | GEOGRAPHY columns need a type, but `geoalchemy2` is not locked and `pyproject.toml` / `uv.lock` are outside the fence | — | Small `Geography` type in `emergency.adapters.models`, registered for reflection in `env.py`. The drift test proves `alembic check` sees a changed geography type |
| 2 | mypy: no stubs for `docker` | `types-docker` is not in the dev group | `# type: ignore[import-untyped]` on the two test imports |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | The container helper is duplicated in the two `test_migrations.py` files | ~150 repeated lines | P1-04 builds the shared harness; both files could use it later |
| 2 | `alembic upgrade --sql` (offline mode) is refused | None for the stack | Add only if someone needs it |
| 3 | `alembic check` does not compare enum values | A changed enum would not show as drift | `test_enum_values` compares them explicitly; update it with every enum change |

## 7. Manual human steps needed
- [ ] Open the PR, then paste its check results in §4.
- [ ] Teammates with an existing volume: nothing to do, `docker compose up -d --build` migrates it.

## 8. Contract & architecture checks
- [x] Fields match the Task Prompt and architecture.md §4.1 / §4.3. Where documents disagree:

| Column | ERD `.puml` | Used | Reason |
|---|---|---|---|
| `emergencies.reporter_phone` | `VARCHAR(20) NOT NULL` | `TEXT NULL` | Task R2; D4-7 sets it to NULL after 90 days |
| `emergencies.priority` | `SMALLINT` | enum `emergency_priority` | Task R2 |
| `users.phone_number`, `otp_attempts.phone_number` | `VARCHAR(20)` | `TEXT` | Task R1 "E.164 text" (same type for both) |
| `emergency_calls.twilio_call_sid` | `VARCHAR(40)` | `TEXT` | Task R2 |
| `reporter_kyc_status`, `last_event_seq` (2 tables), `source_event_id` | missing | present | Task R2, architecture.md §4.3 |

  Lengths the Task Prompt does not give (`full_name` 120, `action` 60, `target_type` 40, `sub_type` 40) and nullability come from the ERDs, because the `*` marks in architecture.md are damaged by Markdown.
- [x] `uv run lint-imports` passes (9 kept)
- [x] No secrets or PII in code, logs, fixtures, or commits (test passwords are generated per run; phone numbers are made up)
- [x] OpenAPI export: no routes changed, check passes
- [x] Design System: not applicable
- [x] No AI attribution in any commit
- [x] Commits authored by the member's own git identity (`shahd-soud`)

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| Update both ERDs to the table in §8 | They are older than D4-3, D4-6, D6-3 and D4-7 | `data-erd-identity.puml`, `data-erd-emergency.puml`, Figures 13 and 15 |
| Fix the `*` marks in architecture.md §4 (escape them) | Markdown turned many into `_`, so NOT NULL is unreadable | `architecture.md` §4.1–4.3 |
| Consider `REVOKE UPDATE, DELETE` on the `audit_log` tables and on `emergency_status_history` | The docs say insert-only, but the default privileges give the writer full CRUD. R3 forbids extra grants here | `infra/postgres/init` or a later revision |
| Consider revoking writes on `alembic_version` from `identity_svc` and `emergency_archive` | The same default privileges include the version table | same |

## 10. Notes for the next task / reviewer
- **P1-03 imports** from `identity.adapters.models`: `Base`, `User`, `KycRecord`, `DeviceToken`, `RefreshToken`, `OtpAttempt`, `AuditLog`.
- **P4-03 imports** from `emergency.adapters.models`: `Base`, `Emergency`, `EmergencyStatusHistory`, `EmergencyTrack`, `EmergencyCall`, `AuditLog`, `Geography`.
- Enum columns are plain `str` in the models; the Python enums belong in `domain`.
- **Database defaults** exist only for identity UUID ids, `audit_log.id` / `emergency_status_history.id` (identity columns), `created_at` / `updated_at` in identity_db, and `emergency.audit_log.created_at`. The writer must set everything else that is NOT NULL: `role`, `kyc_status`, `is_active`, `attempt_count`, `submitted_at`, and `emergencies.created_at` (the SOS time from the event, not the insert time).
- There is no `updated_at` trigger. SQLAlchemy updates set it through `onupdate`; raw SQL must set it.
- `refresh_tokens.token_hash` is `TEXT`: store the SHA-256 as hex.
- Geography values: bind EWKT text, longitude first (`SRID=4326;POINT(31.2357 30.0444)`). Read with `ST_X(col::geometry)` / `ST_Y(col::geometry)`.
- `emergency_tracks.trail` is NOT NULL and a LineString needs 2 points. P4-03 must decide what to do for an alert closed with 0 or 1 GPS points.
- **P1-02:** use `version_table_schema="civic"`, `include_schemas=True` and an `include_name` filter for `civic`. Register your geography type in `ischema_names` inside `env.py`.
- **P1-04:** run migrations from sync code (or a thread): `env.py` calls `asyncio.run`. It reads `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD_SECRET` and `SECRETS_DIR`.
