# P3-06 — Completion Report

| Field | Value |
|---|---|
| Task | P3-06 — Civic intake never waits on PostgreSQL: last-good category catalog, fast `503` when Redis is down, second VERIFIED demo citizen |
| Member | Moaz Wael (`Moaz-Waell`), running the task in Zeyad's place (agreed in chat) |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `fix/P3-06-civic-category-fallback` @ `75389cc` (code); the report commit follows it |
| PR | not opened (member opens it) |
| Rebased on `origin/dev` at | `910f0e6` (branch created from it; `origin/dev` unchanged at the end of the task) |
| Overall status | ⚠️ Complete with open issues: AC5 (PR CI) is pending until the PR is opened; one out-of-scope fix (uvloop DNS, §2) approved by the member |

## 1. Summary
- **R1 Last-good catalog:** `CachedCategoryCatalog.active()` reads Redis `civic:categories`. On a miss it reads PostgreSQL and writes `civic:categories` (`EX 60`) plus `civic:categories:last_good` (no TTL), and keeps an in-process copy. When PostgreSQL is slow or down it serves the in-process copy, then `last_good`, and logs `category catalog stale` at most once a minute. If neither copy exists, `POST /tickets` answers `503 INTAKE_UNAVAILABLE` and `GET /categories` answers `503 SERVICE_UNAVAILABLE`, both `retryable: true` with `Retry-After: 5`.
- **R2 300 ms bound:** the PostgreSQL read runs as its own task and is cancelled after `CATEGORY_DB_TIMEOUT_S` (0.3 s). SQLAlchemy 2.1 then closes the invalidated asyncpg connection "gracefully", shielded, for up to 2 s, and a paused PostgreSQL never answers. So the read is re-cancelled every 20 ms (for at most 0.5 s), which turns that close into an immediate force close (§5 #1). The connection is invalidated, never reused mid-query.
- **R3 Redis down fast:** `adapters/redis_health.py` holds a 5 s `RedisHealth` memo shared by the category cache and the intake script. While Redis is marked down, both skip Redis entirely. The category cache still reads PostgreSQL (300 ms bound) and its in-process copy. The memo is not applied to `GET /receipts`.
- **"Future exception was never retrieved":** reproduced and fixed. Cause: a uvloop bug triggered by redis-py's 2 s connect timeout during a slow DNS failure (§5 #2). Fix: `adapters/redis_connection.py` resolves the host in the thread executor.
- **R4 Seed:** Nour Citizen (`…0011`, `+201000000011`, CITIZEN, VERIFIED) added to `infra/seed/seed_manifest.json`. `seed-identity` upserts 11 users.
- Live evidence: AC2 shows the second `503` in 0.011 s, no "never retrieved" line, and `202` again 4 s after `docker compose start redis`. AC3 shows `QA 5.2: PASS`, availability 100 %, lost=0, worst `intake_latency` 324 ms through a 70 s PostgreSQL pause.

## 2. Files created / edited
| Path | Action | What changed |
|---|---|---|
| `backend/packages/civic/src/civic/adapters/category_cache.py` | edited | R1 fallback chain (`LAST_GOOD_KEY`, in-process copy, stale warning); R2 bounded read with re-cancel; R3 memo use; separate once-per-minute timers for `category cache unavailable` and `category catalog stale` |
| `backend/packages/civic/src/civic/adapters/redis_health.py` | created | `RedisHealth(memo_s, clock)` with `mark_down()` and `is_down()` |
| `backend/packages/civic/src/civic/adapters/intake_publisher.py` | edited | `RedisIntakeQueue(…, health=)`: raises `IntakeQueueError` at once while Redis is marked down; any `RedisError` in `enqueue` marks it down (`NOSCRIPT` inside `_run` does not) |
| `backend/packages/civic/src/civic/config.py` | edited | `category_db_timeout_s = 0.3` (`CATEGORY_DB_TIMEOUT_S`), `redis_down_memo_s = 5.0` (`REDIS_DOWN_MEMO_S`) |
| `backend/packages/civic/src/civic/main.py` | edited | Wiring only: one `RedisHealth` shared by the queue and the cache, `SqlCategoryCatalog(timeout_s=…)`, `connection_class=ExecutorResolvedConnection` in `create_redis` |
| `backend/packages/civic/tests/test_category_fallback.py` | created | R5 unit tests (hit; miss + DB ok writes both keys; DB down → in-process copy; fresh process → `last_good`; nothing → unavailable; the two 503 codes; memo in the cache); R2 tests on real PostGIS through a freezable TCP proxy |
| `backend/packages/civic/tests/test_redis_health.py` | created | Memo window; intake marks down and skips Redis within 5 s; `NOSCRIPT` does not mark down; stopped Redis → second enqueue < 100 ms |
| `backend/packages/civic/tests/test_redis_connection.py` | created | Executor-resolved connection: real PING by host name, DNS failure → `ConnectionError`, slow DNS → `TimeoutError` bounded by the connect timeout with no unread future |
| `backend/packages/civic/tests/test_api_intake.py` | edited | Added `test_redis_down_second_intake_is_fast_and_leaves_no_future` (API level, asyncio debug + exception-handler/log capture) |
| `backend/packages/civic/tests/test_seed.py` | edited | 3 CITIZEN rows; kyc list `UNVERIFIED, VERIFIED, VERIFIED` |
| `infra/seed/seed_manifest.json` | edited | Nour appended after Ali (so "first CITIZEN" in tests is still Sara) |
| `backend/packages/identity/tests/test_cli_seed.py` | edited | 10 → 11 users (count, return value, printed "11 users upserted") |
| `docs/m3/reports/assets/P3-06-qa52-{run,k6,verify}.txt`, `P3-06-qa52-k6-summary.json` | created | AC3 evidence (checked: no tokens, phone numbers or presigned URLs) |
| `docs/m3/reports/assets/P3-06-ac2-redis-down.txt` | created | AC2 evidence |

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| `backend/packages/civic/src/civic/domain/ports.py` | New port-level `CategoryCatalogUnavailableError` (ruff N818 required the `Error` suffix), so the domain can tell "no list anywhere" from other failures. Approved by the member (plan item 5) |
| `backend/packages/civic/src/civic/domain/categories.py` | `CategoryService` maps that error to `UnavailableError`: `SERVICE_UNAVAILABLE` in `active()` (`GET /categories`), `INTAKE_UNAVAILABLE` in `require_active()` (`POST /tickets`; also reached by `GET /tickets/nearby`). Approved (plan item 5) |
| `backend/packages/identity/tests/test_cli_seed.py` | Counted 10 seed users; R4 makes 11. Approved (plan item 9) |
| `backend/packages/civic/src/civic/adapters/redis_connection.py` (+ its test) | Root-cause fix for "Future exception was never retrieved" (§5 #2). Approved by the member in chat after the AC2 reproduction ("Civic Redis connection fix") |

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ | ruff/format clean, `mypy` "no issues found in 272 source files", `lint-imports` "Contracts: 9 kept, 0 broken"; civic + identity 546 passed; integration 64 passed; strict smoke "done"; OpenAPI export unchanged (§4) |
| AC2 | ✅ | `P3-06-ac2-redis-down.txt`: after `docker compose stop redis`, Sara's two `POST /tickets` → `503 INTAKE_UNAVAILABLE` in 4.038 s, then **0.011 s** (again 4.037 s / 0.011 s after the memo expired); `grep -c "never retrieved"` in civic logs since the stop = **0**; after `docker compose start redis` → `202` at **t+4 s** |
| AC3 | ✅ | `P3-06-qa52-run.txt`: `QA 5.2: PASS — sent=1501 final=1501 lost=0 extra=0 failed=0 … availability=100% drain_s=0.6`; k6 thresholds all PASS; verifier (a)–(f) PASS |
| AC4 | ✅ | `seed-identity`: `seed-users: 11 users upserted (CITIZEN 3, DISPATCHER 2, WORKER 5, MANAGER 1)`; `POST /api/identity/auth/login` as `+201000000011` → token; `GET /api/identity/me` → `full_name: Nour Citizen, role: CITIZEN, kyc_status: VERIFIED` (run against the existing dev stack, not a `down -v` clean stack; see §6 #3) |
| AC5 | ⚠️ pending | PR not opened (instructed to stop before the PR). The member pastes the CI checks here after opening it |

## 4. Verification commands — real results
```text
cd backend
uv run ruff check . && uv run ruff format --check . && uv run mypy packages && uv run lint-imports
  All checks passed!
  287 files already formatted
  Success: no issues found in 272 source files
  Contracts: 9 kept, 0 broken.

uv run pytest packages/civic/tests packages/identity/tests -q
  546 passed in 125.63s

uv run pytest tests/integration -q
  64 passed in 51.41s

cd .. && docker compose up -d --build civic seed-identity && SMOKE_STRICT=1 make smoke
  seed-users: 11 users upserted (CITIZEN 3, DISPATCHER 2, WORKER 5, MANAGER 1)
  ... smoke: done   (rerun on the final code: smoke: done)

make load-qa52 ARGS="--rate 300 --duration 5m --faults 60,90,100,170"
  [20:47:24] FAULT +60s: SIGKILL worker      [20:47:54] FAULT +90s: start worker
  [20:48:04] FAULT +100s: pause postgres     [20:49:14] FAULT +170s: unpause postgres
  intake_202 1501 · intake_non_202 0 · availability 100 %
  intake_latency med 6.4  p95 302.3  p99 303.7  max 324.0 ms
  k6 thresholds: PASS
  VERIFY result=PASS sent=1501 found=1501 final=1501 lost=0 extra=0 failed=0 queued_left=0 dup_tickets=0 xpending=0 dlq_delta=0 drain_s=0.6
  QA 5.2: PASS — ... availability=100% drain_s=0.6 (k6 exit 0, verifier exit 0)

make openapi && git diff --exit-code docs/api   → no change (no OpenAPI shape changed)
```
Civic log during the AC3 window: `category catalog stale` × 1 at 20:48:25.743Z (inside the pause, so the fallback was served), `ticket submission queued` × 1501, `replayed` × 31, `never retrieved` × 0.

**PR CI:** pending (PR not opened yet).

### 4b. Live verification by proxy
Not needed: Moaz ran the stack checks (AC2, AC3, AC4) on his own laptop.

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | Against a frozen PostgreSQL the first timed-out category read took **2.315 s**, not 0.3 s (`test_fifty_timed_out_reads_leak_no_connection` failed) | Pool debug log: pre-ping cancelled at 0.30 s → "Invalidate connection (CancelledError)" → "Hard-closing" for 2.3 s. SQLAlchemy's `AsyncAdapt_terminate.terminate()` first tries `close(timeout=2)` inside `asyncio.shield`; only a *second* cancel force-closes | The read runs as a task; on timeout it is re-cancelled every 20 ms (cap 0.5 s), and any straggler finishes in the background with its outcome read. First timed-out read now 0.346 s; 50 timed-out reads: worst < 0.8 s, `pool.checkedout() == 0`, and a normal read succeeds afterwards |
| 2 | "Future exception was never retrieved … gaierror(-5)" in civic logs with Redis stopped; still there (2 lines) after the memo | **uvloop 0.23** (uvicorn's loop): when redis-py's 2 s `socket_connect_timeout` cancels `loop.create_connection("redis", 6379)` while DNS for the stopped container is still failing, uvloop leaves its internal DNS future to fail later, unread. Plain asyncio does not (stdlib `wrap_future` drops a late result of a cancelled future). One line per connect attempt (`Retry(…, 1)` → 2) | `ExecutorResolvedConnection` resolves via `run_in_executor(socket.getaddrinfo)` bounded by the connect timeout, then lets redis-py connect to the IP (same socket options, retries and error mapping). AC2 rerun: 0 lines |
| 3 | `seed_users` test still asserted the printed "10 users upserted" | Text check besides the counts | Updated to 11 |

What I tried for #2 before the live reproduction (the 30 min budget): a standalone script with the civic Redis settings and `RedisIntakeQueue` + `CachedCategoryCatalog` against a refused port, a black-holed IP and unknown host names, on Windows and in the civic container (asyncio, `-X dev`, loop kept alive 15 s): no warning. A search of civic + `citypulse_common` for fire-and-forget tasks found none on the Redis path. The live AC2 run then showed the warning still present, and the same script under `uvloop.run` reproduced it (future created at `asyncio/streams.py:48`). Executor lookups cancelled under uvloop leave nothing behind.

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | The first request after Redis stops (and the first after each 5 s memo window) still takes ~4 s (2 attempts × 2 s connect timeout while Docker DNS fails) | Accepted limit in architecture §18 ("~4 s … first request only") | None for M3 |
| 2 | The uvloop DNS issue (§5 #2) also affects the identity, emergency and worker Redis clients (same redis-py + uvloop) | Log noise only, while Redis is down | Follow-up: move `ExecutorResolvedConnection` to `citypulse_common` (needs a task touching those services) |
| 3 | AC4 ran on the existing dev stack (`seed-identity` re-run), not on a stack started from empty volumes | `seed-identity` is an idempotent upsert by id, so a clean stack runs the same code path; `down -v` was not allowed on the shared stack | Covered again by the next clean `make reset` / P7-02 run |
| 4 | During a PostgreSQL outage every category-cache miss still tries PostgreSQL for 300 ms before falling back | Visible as p95 302 ms in AC3; well under the 500 ms threshold and the 10 s gateway timeout | If P7-02 needs lower latency: a short "DB down" memo like the Redis one (would need an architect decision) |
| 5 | `GET /tickets/nearby` also uses `require_active`, so with no category list anywhere it answers `503 INTAKE_UNAVAILABLE` | Only when PostgreSQL, the in-process copy and `last_good` are all missing; nearby reads PostgreSQL anyway | None; noted for the architect |
| 6 | The un-retrieved-future tests are guards, not red-to-green proofs | The uvloop/libuv DNS path cannot be slowed down in a test (and uvloop does not run on Windows); AC2 is the real proof | None |

## 7. Manual human steps needed
- [ ] Open the PR from `fix/P3-06-civic-category-fallback` and paste the CI checks (`backend`, `agent-docs`, `protected-docs`, `no-ai-attribution`) into §3/§4. The branch has no upstream set (it was created tracking `origin/dev`; the upstream was removed so a bare `git push` cannot target `dev`), so push it with `git push -u origin fix/P3-06-civic-category-fallback`.

## 8. Contract & architecture checks
- [x] No endpoint, field, state or error code invented: existing `INTAKE_UNAVAILABLE` / `SERVICE_UNAVAILABLE` (Table 4.9 `503`) and the architecture §18 keys (`civic:categories:last_good`)
- [x] `uv run lint-imports` → 9 kept, 0 broken (the new domain error lives in `civic.domain.ports`; adapters import it)
- [x] No secrets or PII in code, logs, fixtures, evidence files or commits (evidence grepped for `eyJ…`, `+20…`, `X-Amz-Signature`, `password`: 0)
- [x] OpenAPI unchanged (`make openapi` + `git diff --exit-code docs/api`)
- [x] Design System: n/a (no UI)
- [x] No AI attribution in any commit (`git log` checked: no trailer, no "Generated with", no link)
- [x] Commits authored by `Moaz Wael <moazwael.dev@gmail.com>` (GitHub `Moaz-Waell`)

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| Shared `ExecutorResolvedConnection` in `citypulse_common` for every service's Redis client | Same uvloop DNS issue in identity/emergency/worker (§6 #2) | architecture.md §18 "as-built" row; CLAUDE.md §2 note on uvloop |
| Note the asyncpg cancel behaviour in CLAUDE.md / architecture | Any future `asyncio.timeout` around SQLAlchemy async reads hits the same 2 s shielded graceful close (§5 #1) | architecture.md §18 |

## 10. Notes for the next task / reviewer
- **Measured (AC3, `--rate 300 --duration 5m --faults 60,90,100,170`, 70 s PostgreSQL pause):** availability **100 %** (1501/1501 `202`), lost 0. Worst `intake_latency` over the run **324.0 ms** (p95 302.3 ms, p99 303.7 ms); the ~300 ms values are the category read timing out during the pause. P3-05 measured 78.8 % with the same kind of pause.
- `CATEGORY_DB_TIMEOUT_S` and `REDIS_DOWN_MEMO_S` can be overridden by env; defaults match §18.
- The worker is unchanged and still authoritative (`CATEGORY_INACTIVE`).
- The 60 s TTL, the gateway timeouts and `POST /tickets` validation are unchanged.
