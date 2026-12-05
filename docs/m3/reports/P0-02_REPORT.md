# P0-02 — Completion Report

| Field | Value |
|---|---|
| Task | P0-02 — Backend uv workspace, shared kernel, 3 service skeletons, linters and backend CI |
| Member | Shahd Osama (`shahd-soud`) |
| Agent / model | Claude Code — Claude Opus 5.5 (`claude-opus-5-5`) |
| Branch | `feat/P0-02-backend-skeleton` @ `095ed04` (implementation) + `cfee267` (test fix) + this report commit |
| PR | not opened yet |
| Rebased on `origin/dev` at | `f84b837` |
| Overall status | ⚠️ Complete with open issues (decisions for the architect in §6 / §9; no failing checks) |

## 1. Summary
- **uv workspace.** `backend/` has five members, `packages/{common,identity,civic,emergency,worker}`, with distributions named `citypulse-<name>`. The lockfile pins 119 packages. Development and CI use Python 3.15; every package declares `requires-python >=3.14`.
- **Shared kernel `citypulse_common`:**
  - RFC 9457 problem+json for every error path: `ProblemException`, validation errors, 404/405/`HTTPException`, and unhandled errors returned as a 500 with no internals.
  - Settings read from env vars plus `/run/secrets/<name>`. The DB and Redis URLs are built from host/user env vars and the password secret files. The four provider enums use the exact CLAUDE.md §9 values.
  - JSON logging with a redaction filter that also takes over uvicorn's access and error logs.
  - Pure-ASGI trace middleware (`X-Request-ID` in, `X-Trace-ID` out) and the `/healthz` router.
  - `auth/`, `streams/`, `presign.py` and `idempotency.py` are docstring-only stubs for Phase 1.
- **Services `identity`, `civic`, `emergency`.** `create_app()` serves OpenAPI 3.1 at `/api/<svc>/openapi.json`, docs at `/api/<svc>/docs`, and ReDoc is off. The tags from CLAUDE.md §4.1 are pre-declared with descriptions. Problem handlers and tracing are installed, `/healthz` is at the root, and the `api/`, `domain/` and `adapters/` packages carry the layer rule in their docstrings. There are no business routes.
- **Worker.** `python -m worker.main` logs `worker started` with its module list, idles, and on SIGTERM/SIGINT (SIGBREAK on Windows) logs `worker stopped` and exits 0. `python -m worker.healthcheck` exits 0. There is no Dockerfile, because P0-03 owns it.
- **Architecture checks.** `.importlinter` encodes the six rules of CLAUDE.md §4.2 as 9 contracts, all KEPT. AC2 literally expects 6 contracts, so it is marked ⚠️ (see §6 #1). A deliberate `import sqlalchemy` in `civic/domain` breaks contract 4 (AC3).
- **Images, OpenAPI and CI.**
  - Three service Dockerfiles follow the P0-01 build contract: multi-stage uv on `python:3.15-slim`, `curl`, a non-root user, port 8000, and the exact CMD.
  - `scripts/export_openapi.py` writes the three committed `docs/api/openapi-*.json` files, and `--check` fails if they are stale.
  - `.github/workflows/backend.yml` (job `backend`) and `repo.yml` (`AGENTS.md` must equal `CLAUDE.md`) both pass actionlint.

## 2. Files created / edited
| Path | Action | What changed |
|---|---|---|
| `backend/pyproject.toml` | created | Virtual workspace root (`members = ["packages/*"]`). Dev group: pytest, pytest-asyncio, respx, testcontainers[postgres,redis], ruff, mypy, import-linter. Shared ruff, mypy (strict-flag overrides for `citypulse_common.*` and `*.domain.*`) and pytest (`--import-mode=importlib`) config |
| `backend/uv.lock` | created | 119 packages locked |
| `backend/.python-version` | created | `3.15` |
| `backend/.importlinter` | created | Contracts 1, 2, 3, 4, 5a–5d, 6 |
| `backend/packages/common/pyproject.toml` | created | `citypulse-common` (fastapi[standard]==0.163.*, pydantic-settings) |
| `backend/packages/common/src/citypulse_common/{__init__,problems,settings,logging,tracing,health,presign,idempotency}.py`, `auth/__init__.py`, `streams/__init__.py` | created | Shared kernel (R2). The last four are docstring-only stubs |
| `backend/packages/common/tests/{conftest,test_problems,test_settings,test_logging_redaction,test_tracing,test_health}.py` | created | 71 tests |
| `backend/packages/{identity,civic,emergency}/pyproject.toml` | created | `citypulse-<svc>` with the front-loaded dependencies from R1 |
| `backend/packages/{identity,civic,emergency}/Dockerfile` | created | P0-01 build contract (R7) |
| `backend/packages/{identity,civic,emergency}/src/<svc>/{__init__,main,config}.py`, `api/{__init__,health}.py`, `domain/__init__.py`, `adapters/__init__.py` | created | Service skeletons (R3, R4) |
| `backend/packages/{identity,civic,emergency}/tests/test_<svc>_app.py` | created | 6 tests per service (R8) |
| `backend/packages/worker/pyproject.toml` | created | `citypulse-worker`: service dependencies plus `firebase-admin`, and the three service packages |
| `backend/packages/worker/src/worker/{__init__,main,healthcheck}.py`, `{runtime,civic,identity,emergency}/__init__.py` | created | Worker skeleton (R5) |
| `backend/packages/worker/tests/test_worker_lifecycle.py` | created | Start/stop with a real signal; healthcheck |
| `backend/tests/integration/{__init__,conftest,test_placeholder}.py` | created | Folder plus an automatic `integration` marker. The placeholder runs without Docker |
| `backend/scripts/export_openapi.py` | created | Writes the OpenAPI files, or `--check`s them (LF output; CRLF-tolerant compare) |
| `docs/api/openapi-{identity,civic,emergency}.json` | created | Generated |
| `.github/workflows/backend.yml` | created | Job `backend` (R6) |
| `.github/workflows/repo.yml` | created | Job `agent-docs`: `cmp CLAUDE.md AGENTS.md` on every PR |
| `docs/m3/reports/P0-02_REPORT.md` | created | This report |

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| `backend/.dockerignore` | The build context is `./backend`. Without this file, every image build sends the local `.venv` (hundreds of MB, Windows binaries), the caches, the tests and P0-03's `packages/worker/spike/` into the context. It excludes only those; it changes nothing at runtime. |

`backend/empty.txt` (a pre-existing placeholder) was left untouched; the reviewer may delete it. No P0-01, P0-03, P0-04 or P0-05 paths were touched.

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 `uv sync --all-packages` on a clean clone (Windows + Linux) | ✅ | Windows: a fresh `git clone` of the branch, then `uv sync --all-packages` → `92 passed`, `--check` up to date, clean `git status`. Linux: a clean `python:3.15-slim` container, `uv sync --all-packages --frozen` → the full CI sequence passes (§4) |
| AC2 ruff, format, mypy (strict scopes), lint-imports | ⚠️ (contract count, see §6 #1; architect accepted 9 contracts) | `All checks passed!` · `52 files already formatted` · mypy `Success: no issues found in 48 source files` (also with `--platform linux`) · `mypy --strict -p citypulse_common -p identity.domain -p civic.domain -p emergency.domain` → `Success … 13 source files` · `Contracts: 9 kept, 0 broken.` The six CLAUDE.md rules all hold; rule 5 is four contracts (see §6 #1) |
| AC3 `import sqlalchemy` in `civic/domain` fails lint-imports | ✅ | Output in §4. Reverted; back to `9 kept, 0 broken` |
| AC4 pytest passes; ≥ 1 test per R8 bullet | ✅ | `92 passed`. Per service: `test_healthz_is_ok`, `test_openapi_lists_predeclared_tags`, `test_unknown_api_route_is_404_problem_json`, `test_problem_exception_matches_claude_md_shape` (exact body and member order from CLAUDE.md §5; route registered only in the test fixture). Common: `test_database_url_combines_env_and_secret_file`, `test_read_secret_strips_and_handles_missing`, `test_redact_text_masks_every_pattern[18 cases]`, `test_request_id_round_trips_to_response_header_and_handler`. Worker: `test_worker_starts_and_stops_on_signal` |
| AC5 images build; `docker run` → healthz 200, openapi 200 | ✅ | All 3 build. civic: `{"status":"ok","service":"civic","version":"0.1.0"}`, `200`, 404 problem+json. identity and emergency: healthz OK, openapi `200`. Runs as `uid=10001(app)`; `/usr/bin/curl` is present |
| AC6 `docs/api/openapi-*.json` exist; `--check` passes | ✅ | `OpenAPI files up to date: identity, civic, emergency`. Negative check: appending a byte to the civic file makes `--check` exit 1 and name the file |
| AC7 no phone / JWT / OTP / `X-Amz-` in log lines | ✅ | `test_logging_redaction.py` covers 18 text patterns, the sensitive keys, nested values, message args and extras, tracebacks, and the uvicorn access log. In a real container, `GET /media/x.jpg?X-Amz-Signature=…` was logged as `"GET /media/x.jpg?[REDACTED] HTTP/1.1" 404` |
| AC8 workflows valid; `repo.yml` fails when AGENTS ≠ CLAUDE | ✅ | `rhysd/actionlint:1.7.12` exit 0 with no findings. The `repo.yml` step script, run on a scratch copy with a drifted `AGENTS.md`, gives `::error file=AGENTS.md::…` and exit 1; on identical files, exit 0. `AGENTS.md` itself was not edited |
| AC9 all verification commands pass; report written | ⚠️ | All pass. The last line (`kill %1`) can't deliver SIGTERM on Windows Git Bash, so only `worker started` appears there. The same line in a Linux container shows `stop signal received` (SIGTERM), `worker stopped`, exit 0. See §4 and §5 #3 |

## 4. Verification commands — real results
Run on Windows 11 (Git Bash, uv 0.13.10, CPython 3.15.2, Docker 29.10.1). Key resolved versions: fastapi 0.163.2, starlette 1.10.0, pydantic 2.14.4, pydantic-settings 2.16.3, sqlalchemy 2.1.9, asyncpg 0.32.0, alembic 1.20.1, redis 8.2.0, httpx 0.28.1, boto3 1.44.17, pyjwt 2.15.1, cryptography 51.0.0, firebase-admin 7.8.0, uvicorn 0.55.0, ruff 0.17.6, mypy 2.4.1, import-linter 2.17, pytest 9.2.0, pytest-asyncio 1.5.0, respx 0.23.1, testcontainers 4.15.0.

```text
$ cd backend && uv sync --all-packages
Resolved 119 packages in 3ms
Checked 116 packages in 7ms
$ uv run ruff check . && uv run ruff format --check .
All checks passed!
52 files already formatted
$ uv run mypy packages
pyproject.toml: note: unused section(s): module = ['civic.domain.*', 'emergency.domain.*', 'identity.domain.*']
Success: no issues found in 48 source files
$ uv run lint-imports
1. Services are independent (identity, civic, emergency never import each other) KEPT
2. Layers per service: main -> (api | adapters) -> domain KEPT
3. Controllers (*.api) never import sqlalchemy, asyncpg or redis KEPT
4. Domain packages import no web, persistence, storage or HTTP-client library KEPT
5a. worker.civic imports only civic.domain, civic.adapters, citypulse_common, worker.runtime KEPT
5b. worker.identity imports only identity.domain, identity.adapters, citypulse_common, worker.runtime KEPT
5c. worker.emergency imports only emergency.domain, emergency.adapters, citypulse_common, worker.runtime KEPT
5d. worker.runtime is service-neutral (imports no service package or worker module) KEPT
6. citypulse_common imports no service package (shared kernel, no business rules) KEPT
Contracts: 9 kept, 0 broken.
$ uv run pytest -q
92 passed in 2.09s
$ uv run python scripts/export_openapi.py --check
OpenAPI files up to date: identity, civic, emergency
$ cd .. && for s in identity civic emergency; do docker build -q -t cp-$s -f backend/packages/$s/Dockerfile backend || exit 1; done
sha256:0866404f…  sha256:f3b4b8e2…  sha256:8182f951…   (3 images built)
$ docker run -d --rm -p 18000:8000 --name cp-civic-test cp-civic && sleep 3 && curl … 
{"status":"ok","service":"civic","version":"0.1.0"}
200
HTTP/1.1 404 Not Found
date: Wed, 02 Dec 2026 02:03:03 GMT
server: uvicorn
x-trace-id: 930ccf86eb094c70bef25f9169188cfb
content-length: 198
(body) {"type":"https://citypulse.local/problems/not-found","title":"Not Found","status":404,"instance":"/api/civic/nope","code":"NOT_FOUND","trace_id":"…","retryable":false}
(content-type: application/problem+json, line 6 of the headers, cut by `head -5`, asserted in the tests)
$ uv run --directory backend python -m worker.main & sleep 3; kill %1; wait      # Windows Git Bash
{"ts": "…", "level": "INFO", "service": "worker", "trace_id": null, "msg": "worker started", "logger": "worker", "modules": ["civic", "identity", "emergency"], "version": "0.1.0"}
worker exit=0      # Windows: kill = TerminateProcess, so no "worker stopped" line (see §5 #3)
```

Same worker line on Linux (clean `python:3.15-slim` container, which also ran the full CI sequence: ruff ✔, mypy ✔, `mypy --strict` ✔ 13 files, `9 kept, 0 broken`, `92 passed`, OpenAPI up to date):
```text
{"ts": "…", "level": "INFO", "service": "worker", …, "msg": "worker started", "modules": ["civic", "identity", "emergency"], "version": "0.1.0"}
{"ts": "…", "level": "INFO", "service": "worker", …, "msg": "stop signal received", "signal": "SIGTERM"}
{"ts": "…", "level": "INFO", "service": "worker", …, "msg": "worker stopped", "logger": "worker"}
worker exit=0
```

AC3 (deliberate violation, then reverted):
```text
$ echo 'import sqlalchemy' >> packages/civic/src/civic/domain/__init__.py && uv run lint-imports
4. Domain packages import no web, persistence, storage or HTTP-client library BROKEN
Contracts: 8 kept, 1 broken.
civic.domain is not allowed to import sqlalchemy:
-   civic.domain -> sqlalchemy (l.8)
$ (file restored) && uv run lint-imports
Contracts: 9 kept, 0 broken.
```

AC8:
```text
$ docker run --rm -v "<repo>:/repo" -w /repo rhysd/actionlint:1.7.12 -color
actionlint exit=0           (no findings)
repo.yml step on drifted copy  → ::error file=AGENTS.md::AGENTS.md differs from CLAUDE.md … ; exit 1
repo.yml step on identical copy → AGENTS.md matches CLAUDE.md ; exit 0
```

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | mypy reported `Module has no attribute "CREATE_NEW_PROCESS_GROUP"` on Linux only | mypy narrows `sys.platform` in `if` statements but not in a conditional expression | Rewrote it as an `if sys.platform == "win32":` block. Rechecked with `mypy --platform linux` and in the Linux container |
| 2 | The 500 handler couldn't see the trace id | Starlette runs the `Exception` handler in `ServerErrorMiddleware`, outside user middleware, after the contextvar is reset | `TraceMiddleware` also stores the id in `scope["state"]`. `problem_response` reads it from there and sets `X-Trace-ID` itself. Tested in `test_unhandled_exception_is_500_without_internals` |
| 3 | The task's last verification line can't show `worker stopped` on Windows | Windows has no deliverable SIGTERM; Git Bash `kill` terminates the process | The worker handles SIGTERM, SIGINT and SIGBREAK. The pytest test sends `CTRL_BREAK_EVENT` (with `CREATE_NEW_PROCESS_GROUP`) on Windows and SIGTERM on POSIX; it passes on both. The literal command was also run on Linux (§4). In Docker, compose sends SIGTERM, so production behaviour matches the Linux run |
| 4 | uvicorn's default access log would bypass redaction and leak presigned queries | uvicorn installs its own handlers before importing the app | `configure_logging()`, called in `create_app()`, clears the `uvicorn*` handlers and routes them through the redacting JSON handler. Proven in a container and by `test_configure_logging_takes_over_uvicorn_access_log` |
| 5 | Redaction regexes could mangle hex trace ids and UUIDs | Plain digit look-arounds match runs of digits inside hex | Letter/digit boundaries on the National ID and phone patterns. Negative tests: hex trace id, UUID, coordinates, `status_code=200` all stay unchanged |
| 6 | Same test basenames in several packages | pytest's default `prepend` import mode | `--import-mode=importlib` in the pytest config; test files are also uniquely named |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | AC2 expects "6 contracts KEPT", but the linter reports **9**. A `forbidden` contract applies one forbidden list to all its sources, so "worker.X imports only its owner" can't be one contract for three different owners. It is 5a–5c, plus 5d keeping `worker.runtime` service-neutral | None on enforcement; all six CLAUDE.md rules are enforced | Architect: accept "6 rules / 9 contracts" in the M3 report, or note it in CLAUDE.md §4.2. **Architect decision: accepted.** |
| 2 | **Validation code conflict — resolved.** Task R2 said `VALIDATION_ERROR`; SAD §4.7 and Table 4.10 say `VALIDATION_FAILED`. **Architect: VALIDATION_FAILED** (SAD is authoritative; the task prompt was wrong) | None: `problems.VALIDATION_FAILED` and its test were renamed in `fix(common): use SAD shared code VALIDATION_FAILED [P0-02]` | Resolved |
| 3 | **New generic codes.** The SAD has no code for framework 404/405 or a plain `HTTPException`. Implemented `NOT_FOUND`, `METHOD_NOT_ALLOWED`, `HTTP_ERROR` (CLAUDE.md rule 8 forbids inventing codes, so this is flagged) | Unknown routes and wrong methods need some `code` to satisfy the problem schema | Architect: add them to Table 4.10's "Shared" row, or name replacements. **Architect decision: accepted.** |
| 4 | **`type` URI.** The SAD §4.7 example uses `/errors/<kebab>`; CLAUDE.md §5 and the task use `https://citypulse.local/problems/<kebab>` (implemented) | Docs mismatch only | Note it in the M3 "Design changes" section. **Architect decision: accepted.** |
| 5 | The required check `backend` has a `paths:` filter. A PR that doesn't touch `backend/**` or `docs/api/**` never runs it, so GitHub shows it as "Expected — waiting" and blocks the merge | Docs-only and frontend-only PRs get stuck once branch protection makes `backend` required | Either (a) don't mark `backend` as required and rely on CODEOWNERS review, or (b) a later task adds a path-filter job (e.g. `dorny/paths-filter`) so `backend` always reports. Not done here to keep the workflow as R6 specifies. **Architect decision: accepted.** |
| 6 | `mypy packages` prints `note: unused section(s): module = ['civic.domain.*', …]` | Cosmetic, exit 0. The overrides apply automatically once P1 adds submodules under `*/domain/` | None |
| 7 | Service images are ~484 MB each | They carry all the front-loaded dependencies (boto3, sqlalchemy, cryptography, …) as R1 requires | Optional slimming later |
| 8 | The service `config.py` modules hard-code default DB names and logins (`citypulse_db` / `civic_svc` / `civic_svc_password`, …) matching P0-01 R3/R8 | None if P0-01 keeps those names; every value can be overridden by env | Check at G1 |
| 9 | **Env-var contract with P0-01 is not yet confirmed.** P0-01 R9 says services get "`DATABASE_URL`/`REDIS_URL` style settings without passwords inline". These settings instead read `DB_HOST`/`DB_PORT`/`DB_NAME`/`DB_USER`/`DB_PASSWORD_SECRET` and `REDIS_HOST`/`REDIS_PORT`/`REDIS_DB`/`REDIS_PASSWORD_SECRET` (§10), with `extra="ignore"`. A password-less `DATABASE_URL`/`REDIS_URL` from compose would be dropped without any error. Today it would still connect, only because the per-service defaults match P0-01's hostnames, logins and secret names | Risk at G1 (full-stack check), not now | At G1, either P0-01's compose uses the §10 names, or a small follow-up also accepts a password-less `DATABASE_URL`/`REDIS_URL` and injects the secret-file password (~10 lines + 1 test in `settings.py`) |

## 7. Manual human steps needed
- [ ] Review and open the PR into `dev` (task says the member does this). Merge P0-02 **first** in Phase 0; P0-01 and P0-03 rebase on it.
- [ ] After merge, decide on §6 #5 before adding `backend` to branch protection on `dev` and `main`, and add `agent-docs` (from `repo.yml`) as required as well.
- [ ] Optional: delete the placeholder `backend/empty.txt`.
- [ ] Housekeeping, outside this task: `citypulse-secrets.txt` sits in the repo root. It is gitignored and was **not** opened, but CLAUDE.md §6 says team secrets live outside the repo folder; consider moving it.

## 8. Contract & architecture checks
- [x] Endpoints / fields / error codes match SAD Section 4: no business endpoints yet. The problem body follows SAD §4.9's `Problem` schema (`errors: [{field, code, message}]`). Differences are listed in §6 #2–#4.
- [x] `uv run lint-imports` passes: 9 kept, 0 broken.
- [x] No secrets or PII in code, logs, fixtures or commits. Test fixtures use obviously fake values; secret files are read by name only and error messages name the file, never the value; staged-file scan found no `.env`, `*.pem`, secrets or service-account files. `infra/secrets/` was not read.
- [x] OpenAPI export updated: `docs/api/openapi-{identity,civic,emergency}.json`.
- [ ] Design System tokens: n/a (no UI).

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| ~~Settle the validation code name~~ **Resolved: architect chose `VALIDATION_FAILED`** (SAD) | Task and SAD disagreed (§6 #2) | None in the SAD; the P0-02 task prompt text is outdated |
| Add `NOT_FOUND`, `METHOD_NOT_ALLOWED`, `HTTP_ERROR` to the shared codes | Framework errors need a `code` (§6 #3) | SAD Table 4.10, CLAUDE.md §5 |
| State "contract 5 = one forbidden contract per worker module" | import-linter semantics (§6 #1) | CLAUDE.md §4.2 |

No new containers, technologies or external services were added.

## 10. Notes for the next task / reviewer

### Env vars and secret files the settings expect (for P0-01's compose, checked at G1)

All are read by `citypulse_common.settings.BaseServiceSettings`. Names are case-insensitive.

**Runtime**

| Env var | Default | Notes |
|---|---|---|
| `SERVICE_NAME` | per service | `identity` / `civic` / `emergency` / `worker` |
| `APP_ENV` | `local` | |
| `LOG_LEVEL` | `INFO` | |
| `SECRETS_DIR` | `/run/secrets` | Directory the secret files are read from |

**PostgreSQL**

| Env var | Default | Notes |
|---|---|---|
| `DB_HOST` | `postgres` | |
| `DB_PORT` | `5432` | |
| `DB_NAME` | identity `identity_db`; civic and emergency `citypulse_db` | |
| `DB_USER` | `identity_svc` / `civic_svc` / `emergency_svc` | |
| `DB_PASSWORD_SECRET` | `identity_svc_password` / `civic_svc_password` / `emergency_svc_password` | The secret **file name**, not the password |

**Redis**

| Env var | Default | Notes |
|---|---|---|
| `REDIS_HOST` | `redis` | |
| `REDIS_PORT` | `6379` | |
| `REDIS_DB` | `0` | |
| `REDIS_PASSWORD_SECRET` | `redis_password` | The secret **file name** |

**Storage and providers**

| Env var | Default | Notes |
|---|---|---|
| `STORAGE_PUBLIC_ENDPOINT` | `http://localhost:9000` | |
| `SMS_PROVIDER` | `console` | Or `android_gateway` |
| `VOICE_PROVIDER` | `fake` | Or `webrtc` |
| `PUSH_PROVIDER` | `log` | Or `fcm` |
| `GEOCODER_PROVIDER` | `fake` | Or `nominatim` |
| `WEBRTC_ICE_SERVERS` | `[{"urls":"stun:stun.l.google.com:19302"}]` | JSON |
| `MAP_STYLE_URL` | OpenFreeMap liberty | |
| `NOMINATIM_CONTACT_EMAIL` | none | Empty means none |
| `SMS_GATEWAY_URL` | none | Empty means none |
| `PUBLIC_BASE_URL` | none | Empty means none |

**Secret files**

- Compose must mount these under `/run/secrets/` with exactly these names: `identity_svc_password`, `civic_svc_password`, `emergency_svc_password`, `redis_password`.
- Settings combine each password with the env vars, URL-escaped, into `postgresql+asyncpg://user:pw@host:port/db` and `redis://:pw@host:port/db`.
- `emergency_archive_password`, the SMS gateway credentials, the FCM account and the JWT and AES keys are read later through `settings.secret(name)` / `require_secret(name)`, in the P1 tasks that need them.

### Build contract (P0-01 R2, unchanged)

- Build with `context: ./backend` and `dockerfile: packages/<svc>/Dockerfile`. The container listens on 8000, and `curl -fsS http://localhost:8000/healthz` works inside it.
- The worker health check is `python -m worker.healthcheck`, which exits 0.
- The images ignore inline passwords.

### For P0-03 (worker Dockerfile)

- Distribution name `citypulse-worker` → `uv add --package citypulse-worker …` and `uv sync --frozen --no-dev --no-editable --package citypulse-worker`.
- Copy the service Dockerfile pattern: COPY all five member `pyproject.toml` files, then `packages/`.
- `backend/.dockerignore` excludes `packages/worker/spike/`, `tests/` and `scripts/` from the `./backend` context.
- `backend/.python-version` says `3.15`, and the service Dockerfiles set `UV_PYTHON_DOWNLOADS=never`. They work because they never COPY `.python-version`. On a `python:3.14-slim` worker image, don't copy that file (or set `UV_PYTHON=python3.14`), or `uv sync` won't find an interpreter.

### For Phase 1

- **Indirect imports are checked.** With `include_external_packages = True`, forbidden contracts also follow indirect imports:
  - If `citypulse_common.streams`, `idempotency` or `auth` start importing `redis` or `sqlalchemy`, every `*.api` module that imports them breaks contract 3.
  - A `*.domain` module that imports `citypulse_common.problems` (which imports fastapi) breaks contract 4.
  - Rule: Redis and DB code stays in service adapters, and domain code raises its own plain exceptions (mapped to `ProblemException` in `api/`). It imports nothing FastAPI-facing from common.

- **Raising errors:** use `ProblemException(code=…, status=…, **extensions)`. Document a route's errors with `responses=problem_responses(401, 403, 422)`.
- **Logging:** pass structured context with `logger.info("msg", extra={...})`; sensitive keys are masked automatically.
- **Wiring:** adapters are wired in `<svc>/main.py`, the only place allowed to import both `api` and `adapters`.
- **Integration tests:** go under `backend/tests/integration/` and are auto-marked `integration`. They must skip when Docker is unavailable.
