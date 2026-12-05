# P1-04 — Completion Report

| Field | Value |
|---|---|
| Task | P1-04 — Worker runtime, stream envelope, integration harness, gateway finish + console build |
| Member | Moaz Wael |
| Agent / model | Claude Code — Opus 5.5 |
| Branch | `feat/P1-04-gateway-worker-runtime` @ `cdd195d` (last code commit; report commits follow) |
| PR | not opened yet |
| Rebased on `origin/dev` at | `e657bf9` (P1-01 merged; **P1-02 is not**) |
| Overall status | ❌ **Blocked on P1-02.** All code is written; the 2 civic migration tests and the default-profile `docker compose up` cannot pass until it is merged. **Do not merge this branch before it.** |

## 1. Summary
- `citypulse_common.streams`: `Envelope`, `publish`, stream/group names. No `redis` import, so `common` got no new dependency.
- `worker.runtime`: consumer groups, ACK after the handler, retries through `XAUTOCLAIM`, dead letters after 5 deliveries, heartbeat for slow handlers, timers, one pool per module, bounded shutdown. `worker.dlq_cli` lists and replays dead letters.
- Shared PostgreSQL harness (`pg_harness`: real init scripts, real logins, Alembic) for the whole workspace, plus Redis for `tests/integration`; 9 runtime tests.
- Gateway image builds and serves the React console: SPA fallback, caching, CSP and other security headers, safe `X-Request-ID`.
- Smoke, Makefile and CI extended. Modules register **no** consumers or business timers yet.

## 2. Files created / edited
| Path | Action | What changed |
|---|---|---|
| `backend/packages/common/src/citypulse_common/streams/{envelope,publisher}.py` | created | R1 |
| `backend/packages/common/src/citypulse_common/streams/__init__.py` | edited | Exports |
| `backend/packages/common/tests/{test_streams_envelope,test_streams_publisher}.py` | created | R1 tests |
| `backend/packages/worker/src/worker/runtime/{consumer,registry,timers,pools,dlq,shutdown}.py` | created | R2–R4 |
| `backend/packages/worker/src/worker/dlq_cli.py` | created | `list` (metadata only) / `replay` |
| `backend/packages/worker/src/worker/{main,healthcheck}.py`, `{runtime,civic,identity,emergency}/__init__.py` | edited | Wiring; Redis `PING`; empty `register()` per module |
| `backend/packages/worker/tests/{test_consumer,test_registry,test_timers,test_pools,test_dlq_cli,test_shutdown,test_healthcheck}.py` | created | Unit tests |
| `backend/packages/worker/tests/test_worker_lifecycle.py` | edited | Supplies secret files and an unreachable Redis; its always-healthy check moved to `test_healthcheck.py` and now expects exit 1 without Redis |
| `backend/tests/integration/conftest.py` | edited | Redis, worker settings, `migrations`, `engines` on top of `pg_harness` |
| `backend/tests/integration/{test_worker_runtime,test_migrations_all}.py` | created | R5 |
| `infra/nginx/{Dockerfile,render-csp.mjs}`, `infra/nginx/snippets/security-headers.conf`, `.dockerignore` | created | R6, R7 |
| `infra/nginx/nginx.conf`, `conf.d/citypulse.conf`, `snippets/proxy-headers.conf` | edited | R6 |
| `compose.yaml` | edited | `gateway` (build) and `worker` (`depends_on`, `stop_grace_period`) only |
| `infra/scripts/smoke.sh`, `Makefile`, `.github/workflows/backend.yml` | edited | R8, CI step |

`compose.demo.yaml` needed no change. `infra/nginx/html/index.html` (P0-01 placeholder) is kept but no longer served. There was no Twilio handling in nginx to delete.

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| `backend/tests/support/pg_harness.py` | The shared harness. Package tests cannot import from `tests/integration` (pytest runs with `--import-mode=importlib`) |
| `backend/conftest.py` | Loads the harness fixtures for `packages/` and `tests/` |
| `backend/pyproject.toml` | `tests/support` added to pytest `pythonpath`, `mypy_path` and ruff `src`, so `import pg_harness` works. No dependency change |

### Scope deviations approved by Moaz before coding
| Deviation | Reason |
|---|---|
| Groups are created at id `0`, not `$` (R2) | `$` skips everything published before the first worker start, which breaks "0 lost" (QA 5.2) |
| `stop_grace_period: 30s` on `worker` (§3.1 lists only `depends_on`) | Docker kills after 10 s by default, so the 20 s drain (R4) could never finish |

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 worker healthy, after the migrate jobs | ❌ blocked on P1-02 | With `COMPOSE_PROFILES=migrations` (real identity + emergency jobs, placeholder civic): jobs finished 01:40:09–01:40:10, worker started 01:40:11, healthy, `consumers: 0`. With the default profile: `service "worker" depends on undefined service "migrate-civic"` |
| AC2 `make test-integration` | ❌ blocked on P1-02 | 17 pass, 2 fail: (a) identity and emergency reach head, civic has no migrations yet; (b)–(e) and extra cases pass. CI not run (no PR) |
| AC3 `stop worker` | ✅ | `worker stopped`, `ExitCode=0` |
| AC4 console, deep link, 404s | ✅ | `/` and `/civic` 200; `/api/nope`, `/ws/nope`, `/api/emergency/twilio/call-status` 404 `application/problem+json`. Checked in a browser: map renders, no CSP errors |
| AC5 security headers, no CORS `*` | ✅ | §4; asserted by smoke on `/`, a hashed asset, `/civic`, `/api/nope`, `/api/emergency/nope` |
| AC6 lint-imports, strict mypy, PR CI | ⚠️ | 9 kept; strict mypy passes; PR CI not run yet |
| AC7 all commands pass, report written | ❌ blocked | See AC1, AC2 |

## 4. Verification commands — real results
Run on Windows 11 / Git Bash, Docker 29.10.1. `make` is not installed on this laptop, so the commands behind the targets were run directly. The stack ran with `COMPOSE_PROFILES=migrations COMPOSE_PROJECT_NAME=citypulse-p104` on new volumes (see §5 rows 1–2). The first block was rerun after the rebase on P1-01; the `curl` outputs are from before it, and strict smoke covers the same checks after it.

```text
$ uv sync --all-packages                         Resolved 127 packages / Checked 116 packages
$ uv run ruff check .                            All checks passed!
$ uv run ruff format --check .                   86 files already formatted
$ uv run mypy packages scripts                   Success: no issues found in 75 source files
$ uv run mypy --strict -p citypulse_common       Success: no issues found in 12 source files
$ uv run lint-imports                            Contracts: 9 kept, 0 broken.
$ uv run pytest -q packages/common packages/worker          134 passed in 8.65s (before the rebase)
$ uv run pytest -q                               (everything) 196 passed, 2 failed in 39.64s
$ uv run pytest -q -m integration tests/integration
FAILED test_migrations_all.py::test_migrations_reach_head[civic]
FAILED test_migrations_all.py::test_runtime_logins_find_their_tables[civic]
2 failed, 17 passed in 25.18s                    cause: P1-02 not merged, civic has no alembic.ini
$ uv run alembic -c packages/{emergency,identity}/alembic.ini heads
0001_emergency_initial (head) / 0001_identity_initial (head)

$ docker compose config --quiet                  (default profile)
service "worker" depends on undefined service "migrate-civic": invalid compose project

$ docker compose build                           (migrations profile) exit 0; built: gateway, identity,
                                                 civic, emergency, worker, migrate-identity,
                                                 migrate-civic, migrate-emergency, seed
$ docker compose up -d --build                   (migrations profile) exit 0
civic, emergency, gateway, identity, minio, postgres, redis, worker   running  healthy
migrate-civic, migrate-emergency, migrate-identity, minio-init, seed  Exited (0)
$ docker compose logs worker | grep -E 'worker started|consumers'
{"msg": "worker started", "modules": ["civic", "identity", "emergency"], "consumers": 0, "timers": ["dlq-trim"], "version": "0.1.0"}
$ curl -s localhost:8080/ | grep -c 'id="root"'  1
$ curl … localhost:8080/civic                    200
$ curl -si localhost:8080/api/emergency/twilio/call-status
HTTP/1.1 404 Not Found … Content-Type: application/problem+json
$ curl -sI localhost:8080/ | grep -iE 'content-security|x-content-type|referrer|x-frame|access-control'
X-Content-Type-Options: nosniff
Referrer-Policy: no-referrer
X-Frame-Options: DENY
Content-Security-Policy: default-src 'self'; script-src 'self' 'sha256-KdFNXLSNUq3YUasfQrLmbMDLDidl0R5Q2icW+2+paXc='; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob: https://tiles.openfreemap.org; font-src 'self' data:; connect-src 'self' https://tiles.openfreemap.org ws://localhost:8080 wss://localhost:8080; worker-src 'self' blob:; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'
$ SMOKE_STRICT=1 bash infra/scripts/smoke.sh     smoke: done, exit 0 (JWKS 404 = warning until P1-03)
$ docker compose stop worker                     ExitCode=0
{"msg": "stop signal received", "signal": "SIGTERM"}
{"msg": "worker stopped"}
```

Extra checks:
- **Heartbeat test catches regressions:** it fails with the heartbeat removed, and fails with `JUSTID` removed (delivery count 2 instead of 1); passes as written. The runtime tests passed 3 times in a row (17–19 s each).
- **The harness fits P1-01's tests:** temporary copies of both `packages/{identity,emergency}/tests/test_migrations.py` with their container helper replaced by `pg_harness` passed, 27 of 27. The originals are unchanged.
- **Smoke catches regressions:** with `X-Frame-Options` removed from the running gateway, it reports 5 failures.
- **`X-Request-ID`:** a valid id is kept and reaches the service (`X-Trace-ID` is equal); an id with a space or 65 characters is replaced.
- **Pools:** inside the worker container each module logs in as `identity_svc`, `civic_svc`, `emergency_archive`. **Health check:** exits 1 with Redis stopped.

**PR CI (mandatory, D-M3-17):** not run; no PR exists. To be added after the PR is open.

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | Compose rejects `worker` → `migrate-civic` | The job is behind the `migrations` profile until P1-02 | Tested with the profile on; needs the merge |
| 2 | `minio-init`: unknown access key | Existing `citypulse` containers/volumes came from another checkout (`CityPulse-g1`) with other secrets | Tested in a separate compose project; the old volumes were not touched |
| 3 | Idle reads would time out | redis-py 8 default `socket_timeout` is 5 s, equal to `BLOCK 5000` | Client timeout 15 s |
| 4 | One entry with invalid UTF-8 would make every later read or reclaim of it fail | Strict decoding in the client | `surrogateescape`; such entries are dead-lettered byte for byte |
| 5 | CSP blocked the inline theme script and small fonts | `index.html` has an inline script; Vite inlines small fonts as `data:` | Script hash computed from the built `dist/index.html`; `font-src data:` |
| 6 | `X-Request-ID` from clients was always overwritten | nginx `$request_id` ignores the incoming header | `map` that accepts `^[A-Za-z0-9._-]{1,64}$` |
| 7 | Alembic fails inside a running event loop | `migrations/env.py` calls `asyncio.run` | The harness runs it in a worker thread; tested from an async test |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | P1-02 not merged | AC1, AC2, AC7 open; this branch alone breaks `docker compose up`, and a PR opened now would be red in `Tests (unit + api)` and `Integration tests` | Merge it, rebase this branch, rerun §5 of the task |
| 2 | **Redis cannot restart (P0-01 bug, not fixed here: outside the fence).** After `docker compose stop/start redis` or any automatic restart: `sh: cannot create /tmp/redis.conf: Permission denied`, crash loop. Likely cause: the first start leaves the file owned by `redis` in sticky `/tmp`, and with `fs.protected_regular=2` (seen in the container) root may not reopen it for writing | After a Redis crash, `restart: unless-stopped` does not recover it; SOS and all queues stay down until `docker compose up -d --force-recreate redis` | See §9 |
| 3 | A handler that crashes the whole process (e.g. dlib) costs one delivery for every entry read with it | After 5 such crashes, healthy neighbours are dead-lettered unhandled | P2-02: `Consumer(…, batch=1)` |
| 4 | Dead letters keep the original `data` for 7 days; for `notify.outbound` that can be a phone number and OTP | Personal data at rest in Redis | P2-03 should decide how OTP messages are dead-lettered (D6-8 deletes them after sending) |
| 5 | If the worker dies between dead-lettering and `on_dead`, the hook does not run | A receipt could stay QUEUED | Entry is in the DLQ; replay it |
| 6 | CSP has no MinIO origin (R6 does not list it) | Presigned photos/audio and uploads will be blocked in the console | See §9, before the first console photo |
| 7 | Swagger UI at `/api/<service>/docs` loads scripts from a CDN, which the CSP on `/api/*` should block (not tested) | Docs page blank through the gateway | Use the dev ports 8001–8003 |
| 8 | The existing CI step `uv run pytest -q` also collects `tests/integration` | Integration tests run twice (~25 s) | Add `-m "not integration"` there (the fence allowed one new step only) |
| 9 | A stopped service answered 504 here, not 503 | Still problem+json and `retryable: true` | P0-01 behaviour, unchanged |

## 7. Manual human steps needed
- [ ] Merge P1-02, then rebase this branch and rerun the verification.
- [ ] On laptops whose `citypulse` volumes were created with other secrets: use the matching `infra/secrets`, or `make reset` (deletes local data).

## 8. Contract & architecture checks
- [x] Stream fields and names match SAD §4.6 / Table 3.18. Differences from the task text: group start id `0` and `stop_grace_period` (both approved, §2)
- [x] `VITE_API_BASE_URL` in R7 does not exist; the code reads `VITE_API_BASE` with default `/api`. It stays unset, because an empty value would break every API call
- [x] `style-src 'unsafe-inline'` and `font-src data:` were added to the CSP of R6 (Radix scroll lock injects a `<style>`; Vite inlines fonts). Scripts stay `'self'` + hash
- [x] The harness skips without Docker, as R5 asks, except when `CI` is set: there it fails, so CI cannot go green by skipping
- [x] `X-Forwarded-Proto` accepts only `http`/`https` (follow-up from P0-01 §6)
- [x] `uv run lint-imports` passes (9 kept)
- [x] No secrets or PII in code, logs, fixtures, or commits (phone-like strings in tests are invented and check redaction)
- [x] OpenAPI unchanged
- [x] No UI work; `frontend/web/src` not touched
- [x] No AI attribution in any commit
- [x] Commits authored by the member's own git identity

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| Record group start id `0` as the rule | Approved deviation from R2 | CLAUDE.md §4.5 |
| Record `stop_grace_period: 30s` for `worker` | Approved deviation from §3.1 | architecture.md §8 |
| `redis` command in `compose.yaml`: remove a leftover `/tmp/redis.conf` before the `cp` (or write it to a directory owned by `redis`). **Proposed, not tested** | §6 row 2 | `compose.yaml` (P0-01) |
| Add the storage origin (`STORAGE_PUBLIC_ENDPOINT`) to `img-src`, `media-src` and `connect-src`, filled at container start because it differs per environment | §6 row 6 | Task for the first console photo; CLAUDE.md §9 |

## 10. Notes for the next task / reviewer
**How to add a consumer / timer** (in `worker/<module>/__init__.py`):
```python
def register(registry: Registry, settings: BaseServiceSettings) -> None:
    async def handle(envelope: Envelope, ctx: HandlerContext) -> None:
        async with ctx.engine.begin() as conn:      # commits before the runtime ACKs
            await store(conn, envelope.data, source_event_id=ctx.entry_id)   # must be idempotent
    async def on_dead(envelope: Envelope) -> None:  # optional: after the 5th failure
        await mark_failed(registry.engine, envelope.data)
    async def purge() -> None:
        await purge_old(registry.engine)
    registry.add_consumer(Consumer(CIVIC_INTAKE, GROUPS[CIVIC_INTAKE], handle, on_dead=on_dead))
    registry.add_timer(Timer("purge", 3600, purge))
```
- Raise to retry; return to ACK. CPU-heavy work goes through `asyncio.to_thread` or a process pool: a blocked event loop also blocks the heartbeat, and the entry may then run twice.
- `test_registry.py::test_modules_register_nothing_yet`, `consumers == 0` in `test_worker_lifecycle.py` change with the first real consumer.
- Tests in `tests/integration` that need the real tables use the `migrations` fixture; `engines["civic_svc"]` etc. give one engine per login.
- **Reusing the harness in `packages/*/tests/test_migrations.py`** (P1-01 §6 row 1): delete everything from `REPO = …` down to the `db` fixture and add
  ```python
  from pg_harness import ADMIN, PackageDb, Postgres, Statement, no_docker as _no_docker

  @pytest.fixture(scope="module")
  def server(fresh_postgres: Postgres) -> PackageDb:
      return fresh_postgres.package("identity")   # or "emergency", "civic"
  ```
  Use `fresh_postgres`, not `postgres`: those tests downgrade to base and expect no other package in the database.
- After editing `infra/nginx/**`, rebuild: `docker compose up -d --build gateway` (the config is no longer bind-mounted).
