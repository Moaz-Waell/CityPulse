# P7-07 — Completion Report

| Field | Value |
|---|---|
| Task | P7-07 — Civic fails fast when Redis is down (F3 fix), then re-run F3 and one QA 5.2 regression run |
| Member | Shahd Osama |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `fix/P7-07-civic-redis-fail-fast` @ `7950c4d` (the only code commit; evidence and report commits follow) |
| PR | https://github.com/Moaz-Waell/CityPulse/pull/74 |
| Rebased on `origin/dev` at | `c93bece` (contains P7-02, PR #73) |
| Overall status | ✅ Complete |

## 1. Summary (3–6 bullets)
- **F3 passes.** With Redis stopped for 5 s the slowest intake answer before the first `503` is 2.12 s (P7-02: 4.15 s, limit 4 s); after it 52 of 52 requests answer within 1 s.
- **Recovery is faster:** reports are accepted again 0.31 s after Redis was started (P7-02: 7.36 s).
- The fix: connect timeout 1 s per try; one background `PING` looks for Redis, so no report request does; late failures of old requests are ignored.
- **QA 5.2 regression run passes** at the same commit: 1501 of 1501, 0 lost, 100 % availability.
- The F3 test, its limits, the k6 script and `infra/` were not touched. Each run was made once.

**F3 rows** (`f3-20261214T170730Z.json`, commit `7950c4d`)

| Row | Measured | Limit | Result |
|---|---|---|---|
| First `503` | 1.64 s after the stop was requested | – | – |
| Slowest request sent before it | 2,122.1 ms (0 of 13 over 4 s) | 4 s | PASS |
| Requests sent after it, within 1 s | 52 of 52 (`503`: 24 of 24; `202`: 28 of 28) | 1 s | PASS |
| Slowest request sent after it | 61.3 ms | 1 s | PASS |
| Recovery: first `202`, by send time after Redis was started | 0.31 s | – | – |
| Recovery: new report `ACCEPTED` after Redis was started | 1.6 s | 30 s | PASS |
| Recovery: `alert.new` on the console | 5.9 s | 30 s | PASS |

**QA 5.2 regression verdict line** (commit `7950c4d`, not official evidence)
```text
QA 5.2: PASS — sent=1501 final=1501 lost=0 extra=0 failed=0 queued_left=0 dup_tickets=0 step_failed=0 availability=100% drain_s=0.1 (k6 exit 0, verifier exit 0)
```

## 2. Files created / edited
| Path | Action (created / edited / deleted) | What changed |
|---|---|---|
| `backend/packages/civic/src/civic/config.py` | edited | `redis_connect_timeout_s` 2.0 → 1.0; new `redis_probe_every_s` 1.0 and `redis_probe_timeout_s` 0.5 |
| `backend/packages/civic/src/civic/adapters/redis_health.py` | edited | Background probe, `attempt()` for late failures, `aclose()` |
| `backend/packages/civic/src/civic/adapters/intake_publisher.py`, `category_cache.py` | edited | Take `attempt()` before each Redis call and hand it to `mark_down` |
| `backend/packages/civic/src/civic/main.py` | edited | `ping_redis()`, wiring, the probe is stopped before the clients close |
| `backend/packages/civic/tests/test_redis_probe.py` | created | 16 tests |
| `docs/m3/qa/resilience/**` | regenerated / created | `results.md`, 4 raw JSON, 4 graphs, `analysis.md` with before/after |
| `docs/m3/qa/qa52/regression-P7-07/**` | created | JSON, two CSV, `runs.md`, 4 graphs |
| `docs/m3/qa/qa52/results.md`, `runs.md` | edited | Regression paragraph, linked row. The official graphs are byte-identical |
| `docs/m3/reports/P7-07_REPORT.md` | created | This report |

`tests/test_redis_health.py` needed no change: the P3-06 tests pass as they were.

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| none | |

## 3. Acceptance Criteria check
| AC | Status (✅ / ⚠️ / ❌) | Evidence (test name, command output line, screenshot path) |
|---|---|---|
| AC1 | ✅ | 875 civic tests with `-W error`; ruff, format, import rules, mypy clean (§4). Cases (a)–(f) below |
| AC2 | ✅ | `make resilience` at `7950c4d`: all passed; F3 rows in §1 |
| AC3 | ✅ | Verdict line in §1; files in `docs/m3/qa/qa52/regression-P7-07/` |
| AC4 | ✅ | `CLEAN` |
| AC5 | ✅ | `backend`, `agent-docs`, `protected-docs`, `no-ai-attribution` green (§4) |

| R4 case | Test in `test_redis_probe.py` |
|---|---|
| (a) first failure: intake and cache skip Redis | `test_first_failure_stops_intake_and_cache_from_touching_redis` |
| (b) memo over, Redis still down: one probe, no request | `test_memo_end_with_redis_still_down_runs_one_probe_and_no_request` |
| (c) probe succeeds, next intake reaches Redis | `test_probe_success_lets_the_next_intake_reach_redis` |
| Architect's change: failed probe, next one 1 s later | `test_after_a_failed_probe_the_next_one_runs_one_second_later` |
| (d) late failures | `test_late_failures_do_not_move_the_probe`, `test_a_slow_intake_from_before_the_outage_cannot_reopen_it` |
| (e) shutdown | `test_shutdown_stops_the_probe_without_a_warning` (waiting, probing), `test_shutdown_during_a_slow_dns_lookup_leaves_no_unread_future` |
| (f) P3-06 tests | `test_redis_health.py`, `test_redis_connection.py`, `test_category_fallback.py` unchanged and green |
| Also | Unexpected probe error, hanging probe, second outage, client timeouts, 2 tries < 2.5 s, shutdown order |

## 4. Verification commands — real results
```text
$ cd backend && uv run pytest packages/civic -W error -q      875 passed
$ uv run ruff check                                           All checks passed!
$ uv run ruff format --check                                  378 files already formatted
$ uv run lint-imports                                         Contracts: 9 kept, 0 broken.
$ uv run mypy packages                                        Success: no issues found in 343 source files
$ uv run pytest -q -m integration tests/integration -k "civic or intake or category"      53 passed, 34 deselected

$ printf 'reset\n' | make reset && make smoke                 exit 0 (waited 8 s for healthy containers in between)
  civic runs: connect 1.0 probe every 1.0 memo 5.0 ping_redis True
$ make load-qa52 ARGS="--rate 300 --duration 5m --faults 60,90,100,170 --timeseries --evidence"     exit 0
  (with QA52_EVIDENCE_DIR=docs/m3/qa/qa52/regression-P7-07; verdict line in §1; p95 305.5 ms)

$ printf 'reset\n' | make resilience                          exit 0, "resilience: all passed"
F1 PASS  lost = 0 · 45 tickets + 5 MERGED · drained 2.4 s after the restart
F2 PASS  10 x 201, p95 58.5 ms · alert.new 10/10, slowest 58.7 ms · archive after 0.3 s
F3 PASS  POST /tickets during the outage answers 503, nothing else fails  ->  30 x 503 ['INTAKE_UNAVAILABLE'], 35 x 202, 0 other []
F3 PASS  first 503 / requests sent before it (that one included): slowest ≤ 4 s  ->  first 503 1.64 s after the stop was requested; slowest 2122.1 ms, 6 of 13 over 1 s
F3 PASS  after the first 503: every request answers ≤ 1 s, 202 or 503  ->  slowest 61.3 ms, 52 of 52 in time (503: 24 of 24 in time, slowest 61.3 ms; 202: 28 of 28 in time, slowest 53.2 ms)
F3 PASS  every probe answered 202 ends ACCEPTED/MERGED (redelivery included)  ->  35/35, the last one at most 6.1 s after Redis is back
F3 PASS  a new report is ACCEPTED ≤ 30 s after Redis is back  ->  ACCEPTED, 1.6 s
F3 PASS  the console gets alert.new ≤ 30 s after Redis is back  ->  5.9 s; before it 10 SOS answered 503
F4 PASS  5 deliveries, DLQ after 269.5 s · replay: 5 deliveries, DLQ after 268.8 s

$ uv run --with matplotlib python tests/load/plot_qa52.py                exit 0, official graphs unchanged in git
$ uv run --with matplotlib python tests/resilience/plot_resilience.py    exit 0, 4 graphs
$ grep -rnE '\+20[0-9]{9,}|eyJ[A-Za-z0-9_-]{10,}|X-Amz-' docs/m3/qa/qa52 docs/m3/qa/resilience || echo CLEAN
CLEAN
```

No civic log line of either run contains "never retrieved", "was destroyed" or a traceback.

**PR CI (mandatory, D-M3-17):** PR #74 at `6e82162`: `backend` ✅ (5 min 47 s) · `agent-docs` ✅ · `protected-docs` ✅ · `no-ai-attribution` ✅. `web`, `mobile` and `tokens` did not run (path filters); the external `Graphify` app reported "skipping". The commit that adds this line changes only the report; its own CI run is on the PR.

### 4b. Live verification by proxy (D-M3-22, only when the member's laptop cannot run the stack + emulator)
Not needed: every run was done on Shahd's laptop.

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | Two new tests failed at first | Test mistakes: a fake Redis also failed a later, new call; Windows reports a refused port as a timeout | Tests corrected; the product code did not change |
| 2 | `plot_qa52.py` would show the regression run as "Run 4" in the official graphs, and `tests/**` is off limits | The script draws every run in the folder | Own evidence folder (approved). Its graphs label the run "Run 1" |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | The live run did not need a second probe: the first `PING` came 0.26 s after Redis was ready and succeeded | The 1 s repeat is proven by unit tests, not live. With Redis down a `PING` takes up to 0.5 s to fail, so recovery should take about 1.5 s at most, not exactly 1 s | None, or a longer F3 outage later |
| 2 | The first probe waits for the end of the 5 s memo | After a short outage (about 1 s) that gave one `503`, intake still refuses for the rest of the 5 s | Accepted by the task |
| 3 | `redis_socket_timeout_s` stays 2 s: a Redis that is connected but frozen (not stopped) could still need 2 × 2 s | Not on F3's path (a stopped container), not measured | §9 #2 |
| 4 | `GET /receipts/{id}` does not use the memo (as before) | With Redis down it answers `503` after about 2 s, not at once | None |
| 5 | SOS intake refused for about 5.9 s after Redis was back | The emergency service has its own 5 s memo; out of scope | M4 risk (P7-02 §6 #6) |

## 7. Manual human steps needed
- [ ] Moaz: review and merge.

## 8. Contract & architecture checks
- [x] Endpoints / fields / error codes match SAD Section 4 exactly (none added or changed)
- [x] `uv run lint-imports` (backend) pass
- [x] No secrets or PII in code, logs, fixtures, or commits
- [x] OpenAPI export updated: not applicable, no route changed
- [x] Design System tokens: not applicable, no UI work
- [x] No AI attribution in any commit or the PR text
- [x] Commits authored by the member's own git identity

Timeout overrides: the compose files and the running civic container set none of `REDIS_CONNECT_TIMEOUT_S`, `REDIS_SOCKET_TIMEOUT_S`, `REDIS_RETRIES`, `REDIS_DOWN_MEMO_S`. `.env.example` was not read (blocked by a local rule; the architect accepted this check).

## 9. Proposed design changes (for the architect → ADR)
| # | Proposal | Reason | Affected docs (SAD sections, diagrams, architecture.md) |
|---|---|---|---|
| 1 | Update the as-built text at the Phase 7 wrap-up: connect timeout 1 s × 2 tries (about 2.1 s, DNS included); the "Redis down" state ends only when a background `PING` succeeds, the first after 5 s, then 1 s after each failed one; settings `REDIS_PROBE_EVERY_S`, `REDIS_PROBE_TIMEOUT_S`. The limits of D-M3-34 stay | §18 still describes the old memo and "~4 s to fail DNS" | architecture §18 |
| 2 | Decide whether a frozen Redis needs the same bound (socket timeout 1 s) | Two tries × 2 s would miss the 4 s limit in the same way | architecture §18; `civic/config.py` |

## 10. Notes for the next task / reviewer
- Start with `adapters/redis_health.py` and `docs/m3/qa/resilience/analysis.md` (F3 before/after).
- The memo and the probe are per process. Civic runs one server process, so there is one probe.
- `RedisHealth` without a `probe` behaves as before P7-07; only tests use it that way.
