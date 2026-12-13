# P6-05 — Completion Report

| Field | Value |
|---|---|
| Task | P6-05 — End-to-end suite through the gateway, resilience fault runs, flaky timing tests |
| Member | Shahd Osama |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `feat/P6-05-e2e-resilience` @ `8f776d2` (last code commit; only report commits follow) |
| PR | https://github.com/Moaz-Waell/CityPulse/pull/67 |
| Rebased on `origin/dev` at | `dabc7e5` (already the tip of `dev`; includes P6-01, P6-02, P6-03, P6-06) |
| Overall status | ⚠️ Complete with open issues: F3 fails its 1 s bound (§6 #1) and one product bug was found (§6 #2) |

## 1. Summary (3–6 bullets)
- `make e2e`: four black-box flows (repair loop + rating, dispute, SOS, live config) through the gateway and storage only, with seeded accounts. **4 of 4 pass** on a fresh `make reset` stack in 61 s. The suite skips without `CP_BASE_URL`.
- `make resilience`: four fault runs with raw evidence. **F1, F2 and F4 pass. F3 (Redis restart) fails** one check: the first `503` took 2.15 s, the limit is 1 s. The limit was not changed.
- **Product bug found:** an SOS accepted while the emergency service reconnects to Redis never shows up on an open dispatcher console. It is stored and archived, but nothing tells the console to re-read. A strict `xfail` test reproduces it.
- Both flaky civic timing tests (R5) pass 20/20 with the stack up; what they prove was checked by mutation.
- Makefile targets `e2e`, `resilience`, `dlq-list`, `dlq-replay`. No product code changed.

## 2. Files created / edited
| Path | Action | What changed |
|---|---|---|
| `backend/tests/e2e/__init__.py`, `conftest.py`, `client.py` | created | Skip rule, fixtures, evidence writer; HTTP + WebSocket client (login per role, upload, receipts, SOS, console, tracker) |
| `backend/tests/e2e/test_e1_repair_loop.py`, `test_e2_dispute.py`, `test_e3_sos.py`, `test_e4_live_config.py` | created | The four flows |
| `tests/resilience/run_resilience.sh`, `checks.py`, `README.md` | created | Fault injection (bash), checks and evidence (Python), how to run |
| `Makefile` | edited | Four targets |
| `backend/pyproject.toml` | edited | `e2e` marker |
| `backend/packages/civic/tests/test_api_intake.py`, `test_category_fallback.py` | edited | Timing only (R5) |
| `docs/m3/qa/e2e/*`, `docs/m3/qa/resilience/*` | created | Results + raw JSON of every run, failed ones included |
| `docs/m3/reports/P6-05_REPORT.md` | created | This report |

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| `backend/packages/emergency/tests/ws/test_ws_redis_gap.py` (new) | §3.3 asks for a strict `xfail` test that proves a product bug. It must cut the subscriber's Redis connection, which the gateway-only e2e tests may not do; the existing WebSocket harness can |

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 static + suites green, e2e skipped without `CP_BASE_URL` | ✅ | §4 |
| AC2 `make e2e` on a fresh `make reset` stack, E4 ≤ 65 s | ✅ | 4 passed; E4 56.5 s; `docs/m3/qa/e2e/results.md` |
| AC3 `make resilience` F1–F4 run, numbers committed | ⚠️ | All four ran and are committed; **F3 FAIL** (1 s bound), kept as measured |
| AC4 both R5 tests 20/20 with the stack up | ✅ | Final version: `second_intake 20/20  fifty_reads 20/20` (§4). An earlier version failed 2 of 120 runs: §5 #3 |
| AC5 PR CI green, report written | ✅ | §4 |

## 4. Verification commands — real results
```text
$ uv run ruff check . && uv run ruff format --check . && uv run mypy packages && uv run lint-imports
All checks passed!
369 files already formatted
Success: no issues found in 338 source files
Contracts: 9 kept, 0 broken.

$ uv run pytest packages -q
2159 passed, 1 skipped, 1 xfailed in 214.81s (0:03:34)

$ uv run pytest tests/integration -q
75 passed in 56.39s

$ uv run pytest tests/e2e -q          (no CP_BASE_URL)
4 skipped in 0.03s

$ R5 loop: each of the two tests 20 times, each run in its own pytest process, 8 containers up
second_intake 20/20  fifty_reads 20/20

$ printf 'reset\n' | make reset       exit 0
$ make smoke                          exit 0, "smoke: done"

$ make e2e                            exit 0
PASSED  E1 repair loop: intake_202_ms=50.1, receipt_accepted_s=0.26, distance_at_80_m=80.0, crew_1_ratings=0 -> 1, total_s=1.7
PASSED  E2 dispute: receipt_accepted_s=0.26, photos_loaded=3/3 (200), total_s=1.2
PASSED  E3 SOS: sos_201_ms=19.5, alert_new_ms=19.7, tracker_close=4000, archive_after_close_s=0.09
PASSED  E4 live config: category_visible_s=56.5, receipt=ACCEPTED, receipt_accepted_s=0.26
4 passed in 61.34s (0:01:01)

$ printf 'reset\n' | make resilience  exit 2 (F3 failed)
F1 PASS · F2 PASS · F3 FAIL · F4 PASS
F3 FAIL  every 503 within 1 s  ->  first 2150.8 ms, slowest 2150.8 ms; 2 of 20 over 1 s, the others ≤ 54.3 ms

$ make dlq-list s=civic.intake        exit 0
1797121291061-0  type=civic.report.submitted  error=PermanentError  deliveries=1  failed_at=2026-12-13T00:21:31.060412Z  source_id=1797121291053-0
1797121816246-0  type=civic.report.submitted  error=DBAPIError  deliveries=5  failed_at=2026-12-13T00:30:16.246259Z  source_id=1797121550200-0
2 dead letter(s) in civic.intake.dlq
```

**PR CI** (PR #67, on `5333931`): `backend` ✅ (4m2s) · `agent-docs` ✅ · `protected-docs` ✅ · `no-ai-attribution` ✅. The third-party "Graphify" checks were skipped. The commit after it changes only this report.
```text
backend job: 2159 passed, 5 skipped, 75 deselected, 1 xfailed in 130.96s · 75 passed in 40.12s
```

### 4b. Live verification by proxy
Not needed: every live run above was made on Shahd's laptop.

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | Second-intake test over its 0.1 s bound (18/20) | Machine load only: 0.025–0.117 s with the stack up, up to 0.138 s with all cores busy. Touching Redis would cost ≥ 0.5 s | Bound 0.2 s. Without the product's Redis memo the test still fails (2.05 s) |
| 2 | Fifty-reads test failed under load | Not the 0.8 s bound: the normal read after the thaw used the 0.3 s product timeout while about 50 held connections reached PostgreSQL at once (0.52–0.84 s loaded) | The two reads that must succeed get 1.0 s: the slowest loaded read measured was 0.84 s, so a tighter bound leaves almost no margin |
| 3 | With that fix the fifty-reads test still failed 2 of 120 runs (loops of 20, 20, 40 and 40). The one failure with a log: one timed-out read took 1.819 s against the 0.8 s bound | The product's own timers cap a read at about 0.82 s, so the event loop must have stood still for about 1 s. **What stopped it is not proven:** 80 instrumented runs showed no stall (worst 0.348 s) | The 0.8 s bound stays, with no tolerance on the **first** read and at most one slower read among the other 49. Measured with the stop logic broken on purpose: only the first read gets slow (2.31 s, the others ≤ 0.32 s), and the test fails on it |
| 4 | First `make reset` failed | `ghcr.io` and GitHub were unreachable from the first network | Repeated after a network change. The runs stamped `20261212T23…` used a fresh stack (volumes wiped) with images built earlier, whose Python sources were compared with the branch (no difference); the runs stamped `20261213T00…` used the exact commands |
| 5 | Own F3 check "every `202` ends ACCEPTED/MERGED" first failed at 30 s | An entry whose handler loses Redis is redelivered after 60 s idle plus the 30 s reclaim pass | That extra check (not in the task) waits 120 s |
| 6 | The new `xfail` test was flaky (2 of 10, then 1 of 20) | The Redis subscriber count can flicker while the dead connection is torn down | It waits for the listener's own "lost redis" log line; 40 of 40 `xfailed` |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | **F3 fails: the first `503` after Redis stops takes over 1 s.** Official run 2.15 s (2 of 20 over 1 s, the rest ≤ 54 ms). Earlier committed run: Redis was back after 0.9 s, so no `503` was seen; two requests waited 2.1 s and got `202` | Requests already waiting when Redis stops are slow; nothing hangs or is lost. Architecture §18 accepts about 4 s for the first request, which contradicts the task's 1 s | Owner: **civic intake (P3-06)**. Architect decides: shorter connect/DNS timeout, or align the QA expectation with §18 |
| 2 | **Bug: an SOS sent while the dispatch subscriber reconnects never appears on an open console.** Run `20261212T234138Z`: subscriber lost Redis at 41.056 s, SOS `201` at 41.525 s, subscriber back at 41.562 s; no `alert.new`. The alert was in Redis and reached the archive. `pubsub.py` relies on "consoles re-read `GET /active` on reconnect", but the socket stays open, and the web console calls `GET /active` only when the socket opens | **Safety:** a dispatcher does not see that SOS until a page reload or a socket reconnect. Depends on timing: 1 SOS in one run, 0 in the official run | Owner: **P4-02 (emergency WebSockets)**. Close the console sockets with `1013` when the subscriber is lost (the console already reconnects and re-reads), or re-send active alerts after a resubscribe. Then remove the `xfail` marker from `test_ws_redis_gap.py` |
| 3 | The task expects the console socket to reconnect after `1013`/close; it never closes on a Redis restart | Same cause as #2. F3 checks "`alert.new` arrives again" instead (5.5 s after Redis is back) | Covered by the first fix in #2 |
| 4 | SOS kept answering `503` for about 5 s after Redis was back (10 in the official run) | The app shows the direct-dial screen and retries | For P4-01/P4-02: confirm the memo time is intended |
| 5 | A malformed entry goes to the DLQ on delivery 1 (`PermanentError`), so the task's F4 example would never give 5 deliveries | None: correct behaviour | F4 uses `category_id = 2^70`, which parses and then fails in the database on every delivery |
| 6 | Rare stalls in the fifty-reads test, cause unknown: one read of 1.819 s, and one of 18.7 s under full CPU load | The test is slightly looser than before: one slow read among the last 49 no longer fails it | Reviewer: accept or reject that tolerance (§5 #3). If a run fails on the **first** read, treat it as a product problem (P3-06) |
| 7 | F1's killed worker held no entry, so F1 does not exercise the 60–90 s redelivery path | F1 proves 0 lost, not slow redelivery. F4 and the trial F3 run do show redelivery | None |

## 7. Manual human steps needed
- [ ] Moaz: review and merge. The architect decides §6 #1 and #2.
- [ ] `make e2e` needs the stack up; `make resilience` deletes local data and asks first.

## 8. Contract & architecture checks
- [x] Endpoints / fields / error codes match SAD Section 4 (no route changed)
- [x] `uv run lint-imports` passes (9 kept)
- [x] No secrets or PII in code, logs, fixtures or evidence (evidence scanned for tokens, phone numbers and presigned URLs: none)
- [x] OpenAPI export: not needed, no route changed
- [x] Design System: no UI work
- [x] No AI attribution in any commit or the PR text
- [x] Commits authored by the member's own git identity

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| Close console sockets with `1013` when the dispatch subscriber loses Redis | §6 #2 | architecture.md §19.7, §19.12 |
| One agreed bound for the first request after Redis stops | The task says 1 s, §18 accepts about 4 s | architecture.md §18, QA scenarios |

## 10. Notes for the next task / reviewer
Measured on the official runs (`20261213T00…Z`), Windows 11, Docker with 4 CPU / 8.3 GB:

| Measure | Limit | Measured |
|---|---|---|
| F1 reports lost / `QUEUED` / `FAILED` | 0 / 0 / 0 | 0 / 0 / 0 (50 × `202`, 45 tickets + 5 `MERGED`) |
| F1 intake `202` p95 / max | — | 51.1 / 52.6 ms |
| F1 time to drain after the worker restart | 120 s | 2.4 s |
| F2 SOS `201` p95 with PostgreSQL paused | 500 ms | 59.7 ms (10 × `201`) |
| F2 slowest `alert.new` | 1 s | 59.8 ms (10/10) |
| F2 archive catch-up after unpause | 60 s | 0.3 s (10 rows) |
| F3 `503` latency, first / slowest / the rest | 1 s | **2150.8 / 2150.8 / ≤ 54.3 ms — FAIL** |
| F3 new report `ACCEPTED` after Redis is back | 30 s | 1.6 s |
| F3 console `alert.new` after Redis is back | 30 s | 5.5 s |
| F3 SOS accepted but not shown live | 0 | 0 here, **1 in run `20261212T234138Z`** |
| F4 deliveries before the DLQ | 5 | 5, after 260.4 s; after the replay 5 again, 267.7 s |
| E1 intake `202` / E3 SOS `201` / E3 `alert.new` | — / 500 ms / 1 s | 50.1 / 19.5 / 19.7 ms |
| E3 archive row after close | 10 s | 0.09 s |
| E4 new category visible | 65 s | 56.5 s |
| R5 second intake / fifty reads | 20/20 | 20/20 / 20/20 |

- `make help` hides targets with digits in the name, so `e2e` is not listed; the regex was left alone (outside this task's Makefile scope).
- P7-02 can reuse the F1 numbers.
- The task prompt names `docs/tasks/`; the task file is in `docs/m3/tasks/`.
