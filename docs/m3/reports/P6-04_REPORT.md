# P6-04 — Completion Report

| Field | Value |
|---|---|
| Task | P6-04 — QA 5.3 hardening and evidence: SAD contract tests, role matrix, live security checks, insert-only migrations, `kyc-private` encryption at rest |
| Member | Moaz Wael |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `feat/P6-04-contract-security-tests` @ `b2e89ec` (last code commit; only report commits follow) |
| PR | https://github.com/Moaz-Waell/CityPulse/pull/69 |
| Rebased on `origin/dev` at | `02cff57` (the tip of `dev`; includes P6-01, P6-02, P6-03, P6-05, P6-06 and **P6-07**) |
| Overall status | ⚠️ Complete with open issues: contract gaps owned by other tasks are kept as strict `xfail` (§6 #1–#3) |

## 1. Summary (3–6 bullets)
- **Contract (`make contract`, no Docker):** a table of 67 routes written from the SAD and `architecture.md`, compared both ways with OpenAPI: 67 rows = 67 operations, with tags, success statuses and error statuses. A new route fails until it has a row.
- **Role matrix:** 61 secured routes × no token, every wrong role and every allowed role (305 calls): **0 unexpected answers**.
- **Live QA 5.3 (`make security`, fresh stack):** 12 checks pass over logs, database dump, storage and gateway; 3 known gateway gaps (no `Retry-After` on 429 and 503, no `trace_id` in the body).
- **Database:** one revision per package makes the 5 audit/history tables insert-only and `alembic_version` read-only for the runtime logins.
- **Storage:** new objects in `kyc-private` are encrypted at rest (SSE-S3, `AES256`). **Everyone must run `make keys` before the next `docker compose up`** (§7).
- **Small fixes:** problem `instance` no longer echoes the FCM token; `InvalidArgumentError` no longer deletes a device token, and cannot open the shared push breaker (§5 #1).

## 2. Files created / edited
| Path | Action | What changed |
|---|---|---|
| `backend/tests/contract/sad_routes.py` | created | The table: service, method, path, tag, roles, success, codes, source of each row |
| `backend/tests/contract/openapi_docs.py` | created | Reads the committed OpenAPI files; list of the 6 known gaps with owners. Shared by both suites |
| `backend/tests/contract/test_openapi_contract.py` | created | R1 |
| `backend/tests/security/test_role_matrix.py` | created | R2 |
| `tests/security/{qa53_live.py,conftest.py,README.md}` | created | R3 + evidence writer + how to run |
| `backend/packages/{identity,civic,emergency}/migrations/versions/0002_*_insert_only.py` | created | R4 |
| `backend/tests/integration/test_migrations_all.py` | edited | `UPDATE`/`DELETE`/`TRUNCATE` denied, `alembic_version` not writable, grants identical after upgrade + downgrade |
| `backend/packages/{civic,emergency}/tests/test_migrations.py` | edited | The version test compares with the Alembic head instead of the literal `0001_…` |
| `infra/minio/init.sh`, `compose.yaml` (MinIO only), `infra/scripts/gen-keys.{sh,ps1}` | edited | R5 |
| `backend/packages/common/src/citypulse_common/problems.py`, `…/tests/test_problems.py` | edited | R6 |
| `backend/packages/worker/src/worker/identity/notify/push_fcm.py`, `…/tests/test_notify_push.py` | edited | R7 + §5 #1 |
| `Makefile` | edited | Targets `contract` and `security`; the P6-05 targets are unchanged |
| `docs/m3/qa/qa53/{results.md,qa53-20261213T103821Z.json}` | created | Evidence of the run on the fresh stack |

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| `backend/pyproject.toml` | `live` marker (approved) and `tests/contract` on pytest's `pythonpath`, so both suites import one table |
| `backend/packages/identity/tests/test_no_pii_logs.py` | It documented that `instance` echoes the token; it now asserts the opposite (R6) |
| `push_fcm.py`, more than `DEAD_TOKEN_ERRORS` | The requested change alone opened a denial of service (§5 #1) |

`.env.example` was listed but **not edited**: a deny rule keeps the agent from reading it. Nothing is needed there: the KMS key is a Docker secret file in `infra/secrets/`, created by `make keys`, and no service reads it from an environment variable set in `.env`.

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 static + suites green, `make contract` green, counts equal | ✅ | §4: `contract table: 67 rows = 67 OpenAPI operations`. One earlier full run had 4 failures that did not come back (§5 #2) |
| AC2 role matrix | ✅ | `67 routes (6 public, 61 secured)`: 61 + 158 + 86 calls, 0 exceptions |
| AC3 `make security` on a fresh `make reset` stack | ✅ | 12 passed, 3 strict xfails (§6 #2, #3); [`docs/m3/qa/qa53/results.md`](../qa/qa53/results.md) |
| AC4 migrations | ✅ | One head per package; 5 × `permission denied` (§4); `make smoke` and `make e2e` (report, SOS → archive) pass with the new grants, on a fresh stack and (smoke) after an in-place upgrade |
| AC5 SSE-S3 | ✅ | `mc stat` on an ID photo uploaded through the API with the presigned `PUT`: `X-Amz-Server-Side-Encryption: AES256` |
| AC6 PR CI green, report written | ✅ | §4 |

## 4. Verification commands — real results
```text
$ uv run ruff check . && uv run ruff format --check . && uv run mypy packages && uv run lint-imports
All checks passed! · 377 files already formatted · Success: no issues found in 342 source files
Contracts: 9 kept, 0 broken.
$ uv run mypy --strict -p citypulse_common -p identity.domain -p civic.domain -p emergency.domain   (CI step)
Success: no issues found in 61 source files
$ uv run alembic -c packages/<pkg>/alembic.ini heads
0002_identity_insert_only (head) · 0002_civic_insert_only (head) · 0002_emergency_insert_only (head)
$ uv run python scripts/export_openapi.py --check
OpenAPI files up to date: identity, civic, emergency

$ uv run pytest packages -q                 2174 passed, 1 skipped in 274.32s (0:04:34)
$ uv run pytest tests/integration -q        87 passed in 76.21s (0:01:16)
$ uv run pytest -q -m "not integration"     2780 passed, 5 skipped, 87 deselected, 6 xfailed in 278.98s   (CI step)
$ make contract
contract table: 67 rows = 67 OpenAPI operations
role matrix: 67 routes (6 public, 61 secured): 61 calls without a token, 158 with a wrong role, 86 with an allowed role
606 passed, 6 xfailed in 5.86s

$ CONFIRM=yes make reset            reset done
$ make smoke                        smoke: done (8 containers healthy, 6 jobs exited 0)
$ make e2e                          (before make security, so the log scan covers the e2e flows, §21.4;
                                     its evidence files were not kept, they belong to P6-05)
PASSED  E1 repair loop · E2 dispute · E3 SOS (archive_after_close_s=0.11) · E4 live config
4 passed in 61.77s (0:01:01)
$ make security
12 passed, 3 xfailed in 45.78s

$ psql … "SET ROLE <login>; UPDATE <table> SET actor_id = actor_id"
identity_svc       public.audit_log                    ERROR:  permission denied for table audit_log
civic_svc          civic.audit_log                     ERROR:  permission denied for table audit_log
civic_svc          civic.ticket_status_history         ERROR:  permission denied for table ticket_status_history
emergency_archive  emergency.audit_log                 ERROR:  permission denied for table audit_log
emergency_archive  emergency.emergency_status_history  ERROR:  permission denied for table emergency_status_history
```

**Live results (fresh stack, run `20261213T103821Z`)**

| Group | Check | Result |
|---|---|---|
| Logs | 14 services, 724 lines (e2e flows + the suite's own), 7 leak patterns (each first proven on a planted leak) + known phone digits + the demo National ID | 0 leaks. The only OTP line is the worker's console SMS (1 line, number masked), allowed because `APP_ENV=local` |
| Database | Phone numbers in `pg_dump identity_db` | 11 of 11 seeded numbers in `users.phone_number`, 0 elsewhere. The unused sign-up number is in `otp_attempts.phone_number` only |
| Database | National ID | 0 plaintext matches (text and hex); the stored value is 42 bytes of ciphertext and, inside the worker, decrypts to exactly the digits that were searched for. The local digits file was itself made by decrypting an earlier submission of the same card (never shown), so this proves that the right string was searched, not that OCR read the card correctly |
| Database | Insert-only tables | 10 of 10 statements denied; all 5 tables have rows written by the services |
| Storage | Civic photo | presigned 200 · anonymous 403 `AccessDenied` · one signature character changed 403 `SignatureDoesNotMatch` · dated 16 min ago 403 `Request has expired` · links last 900 s |
| Storage | ID photo in `kyc-private` | anonymous 403 · `AES256` |
| Gateway | Errors are problem+json | 404 `NOT_FOUND` · 413 `PAYLOAD_TOO_LARGE` · 429 `RATE_LIMITED` · civic stopped: 503 `SERVICE_UNAVAILABLE` |
| Gateway | `Retry-After` on 429 and on 503; `trace_id` in the body | ❌ all three missing (strict xfails, §6 #2, #3) |

**The tests can fail.** Each change below was made, seen red, and reverted: analytics opened to DISPATCHER (3 failed) · `GET /active` closed to DISPATCHER (14) · KYC gate removed (2) · a table row deleted (2) · a wrong OpenAPI tag (1).

**R5 failure paths** (separate compose project, own ports, volume and secrets): key present → encrypted, second `minio-init` run identical; key **missing** → `docker compose up -d` ends after 2 s with exit 1, `dependency failed to start: container …-minio-1 is unhealthy`; `minio` restarts in a loop and logs `the secret minio_kms_secret_key is missing or empty. Run 'make keys', then 'docker compose up -d'.` each time (`docker compose logs minio`), and `minio-init` and the services do not start; key **empty** → same message; server without KMS → `minio-init` exits 1 with a similar message. `make up` stops earlier, in `preflight`. `gen-keys.sh` and `gen-keys.ps1`: with only the KMS key missing, only that file is created and the checksums of all others are unchanged. Upgrading the existing stack and volume in place with `docker compose up -d --build` also worked.

**PR CI:** (PR #69, on `4f7b7aa`) `backend` ✅ (5m37s) · `agent-docs` ✅ · `protected-docs` ✅ · `no-ai-attribution` ✅. `web` and `mobile` did not run (no file of theirs changed). The third-party "Graphify" check was skipped. The commit after it changes only this report.
```text
backend job: All checks passed! · Contracts: 9 kept, 0 broken.
contract table: 67 rows = 67 OpenAPI operations
2780 passed, 5 skipped, 87 deselected, 6 xfailed in 177.13s (0:02:57) · 87 passed in 55.73s
```

### 4b. Live verification
Run by Moaz's agent on Moaz's laptop (above). Nothing is pending.

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | R7 as written (only drop `InvalidArgumentError` from the set) made the error "transient": 4 tries, then a failure counted by the circuit breaker that **all** users' pushes share | `PUT /me/devices` accepts any text as a token, so one citizen could stop everybody's pushes. Found by an automated review of the commit | A message FCM calls malformed is logged, the device is skipped, its token is kept, the other devices still get the push, and neither the retry loop nor the breaker counts it. Two tests, red first |
| 2 | First full `pytest packages` run: 4 failed (2 civic concurrency tests, 2 emergency cancel tests) | Not proven. The emergency log shows the Redis client's short timeout firing (`realtime redis unavailable`) while the whole stack ran on the same 8 GB Docker VM. The civic errors were not captured | Nothing changed. The same files passed 3 of 3 runs alone, and the three later full runs passed (two of `packages`, one of the CI command) |
| 3 | MinIO **ignores** a missing `MINIO_KMS_SECRET_KEY_FILE` and starts without encryption | Seen in the spike with the pinned image | The compose entrypoint checks the file before it starts the server |
| 4 | Role matrix: the three SOS intake routes answered before the guard | They compare the body size first, by design (§19.4 step 1), and need the service settings | The harness gives the app its real settings. The guard still answers first for any body up to 10 KB |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | **Six operations document FastAPI's default `422`** (`HTTPValidationError`, `application/json`). Strict xfails in `test_openapi_contract.py`. **Documentation only: no route answers in that format.** Checked with a malformed path id:<br>• `DELETE /me/devices/{fcm_token}` (**P2-01**): runtime `422` is problem+json `VALIDATION_FAILED`<br>• `GET /receipts/{receipt_id}`, `GET /tickets/{ticket_id}` (**P3-01**): same<br>• `POST /{id}/audio-url`, `GET /{id}` (**P4-01**), `POST /{id}/call` (**P4-03**): the path id is the only input and a bad one answers problem+json `404 EMERGENCY_NOT_FOUND`, so the documented `422` is **unreachable** | The generated web types show a wrong error shape for these six | Owning services add `422` to `problem_responses(…)` on these routes and regenerate the OpenAPI and web files. The xfails then fail and must be removed |
| 2 | **The gateway sends no `Retry-After`** on its `429` and on its `503` for a stopped service (SAD Table 4.9; **P0-01**, `infra/nginx`). Both confirmed live before they were marked. Two strict xfails in `qa53_live.py` | Clients cannot show "wait N s" for these and use their own back-off | Add the header to the `429` and `503` error pages in `infra/nginx` |
| 3 | **The gateway's own problem bodies have no `trace_id`** (SAD §4.7; **P0-01**). Confirmed live; the id is in the `X-Request-ID` header. Strict xfail | A user cannot quote a trace id from the body | With #2 |
| 4 | Every documented error has the schema under `application/json` and an empty `application/problem+json` entry (`citypulse_common.problems.problem_responses`, P0-02) | Cosmetic: the right schema under the wrong media type | Move the schema when the OpenAPI files are next regenerated |
| 5 | An SOS body over 10 KB gets `413` even without a token (size check before the guard, §19.4) | None: nothing is parsed or stored | None |
| 6 | `otp_attempts.phone_number` keeps phone numbers **by design** (§4.1, §15: a code is sent before the user exists), and nothing deletes old rows | Personal data without a retention limit | M4 debt: purge rows after a short time |
| 7 | `kyc-private` encrypts **new** objects only, and the static key has no rotation | Objects uploaded before this change stay as they were until `make reset` | M4 debt, with R-06 (key rotation) |
| 8 | Per-service MinIO users | All services share the root login | M4 debt (§3.3 of the task) |
| 9 | `infra/secrets/README.md` has no row for `minio_kms_secret_key` (the folder is read-denied for the agent) | Documentation | One line by hand |
| 10 | `PUT /me/devices` accepts any text of 1–4096 characters as a token (**P2-01**), and after R7 a malformed token is never deleted | It costs one refused FCM call and a warning per push; it can no longer affect other users (§5 #1) | Validate the token format in `DeviceRequest` (changes OpenAPI) |
| 11 | A push that FCM calls malformed is logged and acknowledged; it does not reach `notify.outbound.dlq` | A wrong template would show only as `push rejected by fcm` warnings | Watch for that line in the P7 live FCM run |
| 12 | The two WebSocket channels are not in OpenAPI, so they are outside the matrix | Their auth is covered by `packages/emergency/tests/ws` | None |

## 7. Manual human steps needed
- [ ] **Everyone runs `make keys` before the next `docker compose up`** after this merges. It creates only `minio_kms_secret_key` and keeps every existing key.
- [ ] Never delete `infra/secrets/minio_kms_secret_key` while keeping the MinIO volume: the encrypted ID photos become unreadable. For this reason even `make keys FORCE=1` keeps it.
- [ ] Add the key to `infra/secrets/README.md` (§6 #9).
- [ ] Moaz: `local/kyc-demo/national_id.txt` now exists on your laptop. It holds the demo card's (random, not real) number in plain text and is gitignored. Keep it for later `make security` runs or delete it.
- [ ] To run the e-KYC part of `make security` on another laptop: the demo card, selfie and `national_id.txt` in `local/kyc-demo/` (see `tests/security/README.md`). Without them those two checks report NOT EXERCISED.

## 8. Contract & architecture checks
- [x] Endpoints / fields / error codes match SAD Section 4 (differences: §6 #1–#4)
- [x] `uv run lint-imports` passes (9 kept)
- [x] No secrets or PII in code, logs, fixtures, or commits. The demo National ID is read at run time from a gitignored file; a search of every tracked and new file for it finds 0
- [x] OpenAPI export unchanged (no route changed; `export_openapi.py --check` passes)
- [x] Design System: no UI work
- [x] No AI attribution in any commit or the PR text
- [x] Commits authored by the member's own git identity

**Conformance table (SAD Tables 3.4–3.6 → code → what guards it)**

Every REST controller is guarded by the **contract test** (route, tag, statuses) and the **role matrix** (who may call it). "Layers" = import-linter contract 2 (`main` → `api`/`adapters` → `domain`), "Thin" = contract 3 (no SQL or Redis in `*.api`), "Pure" = contract 4 (no framework in `*.domain`). Contract 1 keeps the three services independent.

| Component | Package / module | Guarded by |
|---|---|---|
| **Civic (Table 3.4)** | | |
| API Router & Auth Guard | `citypulse_common.auth`, `civic.api.deps` | Role matrix; contract 6 (shared kernel) |
| Intake Controller | `civic.api.intake` | Contract test, role matrix; Thin |
| Workflow Controller | `civic.api.workflow` | Contract test, role matrix; Thin |
| Feedback Controller | `civic.api.feedback` | Contract test, role matrix; Thin |
| Admin & Analytics Controller | `civic.api.{admin,crews,analytics}` | Contract test, role matrix (and `include_inactive`); Thin |
| Media Controller | `civic.api.media`, `civic.adapters.media_signer` | Contract test, role matrix; live storage checks |
| Ticket State Machine | `civic.domain.{ticket_state_machine,workflow}` | Pure; insert-only `ticket_status_history` |
| Geo Rules | `civic.domain.{geo,dedup}`, `civic.adapters.geo_queries` | Pure, Layers; contract 5a (the worker reuses them) |
| Event Publisher | `civic.adapters.{intake_publisher,notify_publisher,receipt_store,category_cache}` | Layers, Thin |
| Civic Repository | `civic.adapters.*_repository`, `*_queries` | Layers, Thin; `civic_svc` grants (migration tests) |
| **Emergency (Table 3.5)** | | |
| API Router & Auth Guard | `citypulse_common.auth`, `emergency.api.{deps,ws_auth}` | Role matrix (REST); WebSocket tests |
| SOS Intake Handler | `emergency.api.sos`, `emergency.domain.intake` | Contract test, role matrix; live 413 |
| Live Tracking Handler | `emergency.api.track_ws`, `emergency.domain.tracking` | Thin; WebSocket tests |
| Dispatcher Feed Hub | `emergency.api.{console_ws,ws_hub}` | Thin; WebSocket tests |
| Lifecycle Controller | `emergency.api.lifecycle` | Contract test, role matrix; Thin |
| Call Controller | `emergency.api.call`, `emergency.domain.{call_service,call_state}` (ADR-011 replaces Twilio) | Contract test, role matrix; live log scan for SDP and ICE |
| Emergency State Machine | `emergency.domain.emergency_state_machine` | Pure; insert-only `emergency_status_history` |
| Realtime Gateway | `emergency.adapters.realtime` | Layers, Thin |
| History Reader | `emergency.adapters.history_reader` | Layers; `emergency_svc` is SELECT only (migration tests) |
| **Identity (Table 3.6)** | | |
| API Router & Auth Guard | `citypulse_common.auth`, `identity.api.deps` | Role matrix (6 public routes are an explicit list) |
| Onboarding Controller | `identity.api.{onboarding,kyc}` | Contract test, role matrix; live e-KYC flow |
| Address Controller | `identity.api.address` | Contract test, role matrix; Thin |
| Session Controller | `identity.api.session` | Contract test, role matrix; live 429 |
| Profile Controller | `identity.api.profile` | Contract test, role matrix; `instance` masking test |
| Token Issuer | `identity.adapters.token_signer` | Layers; the private key is mounted only in `identity` (`compose.yaml`) |
| Geocoding Client | `identity.adapters.{geocoder_nominatim,geocode_cache}` | Pure (no `httpx` in the domain), Layers |
| Job Publisher | `identity.adapters.job_publisher` | Layers, Thin |
| Identity Repository | `identity.adapters.*_repository`, `kyc_verdicts`, `audit_log` | Layers, Thin; `identity_svc` grants; live dump check |
| **Worker and clients** | | |
| Consumers and timers | `worker.{identity,civic,emergency,runtime}` | Contracts 5a–5d |
| Mobile app layers | `frontend/mobile/lib/features/*` | `tool/check_layers.sh` (`mobile` CI) |
| Web console layers | `frontend/web/src/*` | `eslint-plugin-boundaries` (`web` CI) |

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| Record the push rule: `InvalidArgumentError` = skip the device, keep the token, no retry, not counted by the breaker | §5 #1; SAD Table 4.11 only says that dead tokens are deleted | `architecture.md` §16 (notify) |
| `minio_kms_secret_key` in the secrets list: `minio` only, never overwritten by `make keys` | New secret | `CLAUDE.md` §6, `architecture.md` §4.5 |
| M4 debt list: `otp_attempts` retention, per-service MinIO users, KMS key rotation | §6 #6–#8 | `architecture.md` follow-ups |

## 10. Notes for the next task / reviewer
- **A new or changed route** needs a row in `backend/tests/contract/sad_routes.py`, or `backend` CI fails. Write it from the SAD or `architecture.md`, with its source.
- **A new audit or history table** needs its own `REVOKE`: the default privileges from `infra/postgres/init` still grant `UPDATE` and `DELETE` on new tables.
- `TRUNCATE` is named in the `REVOKE`s but was never granted, so the downgrades do not grant it.
- Parameter names are ignored when paths are compared (`{id}` in the SAD, `{ticket_id}` in the code).
- `make security` re-seeds Ali to `UNVERIFIED` at the end, stops and starts `civic`, and uses up the login limit for about a minute.
- The task's skill list names `security-and-hardening`; it is not installed, so it was not used.
