# P7-02 — Completion Report

| Field | Value |
|---|---|
| Task | P7-02 — QA 5.2 evidence (300 reports/min with faults) and the fault-injection re-run |
| Member | Shahd Osama |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `feat/P7-02-qa52-evidence` @ `e0ea6c4` (last code commit; only evidence and report commits follow) |
| PR | https://github.com/Moaz-Waell/CityPulse/pull/73 |
| Rebased on `origin/dev` at | `da9dc18` |
| Overall status | ⚠️ Complete with open issues: F3 FAILS: the first `503`s take up to 4.15 s, the limit is 4 s (§6 #1b) |

## 1. Summary (3–6 bullets)
- **QA 5.2 passes:** baseline and 3 official fault runs, each from a fresh stack: 6,004 reports, 0 lost, 100 % availability. Intake p95 is 305 ms with faults and 7.3 ms without.
- **Resilience: F1, F2, F4 PASS, F3 FAIL.** With the architect's new stimulus (Redis stopped for 5 s) requests sent before the first `503` took up to 4.15 s; the limit is 4 s. After it, 44 of 44 answered within 1 s. The first full run had failed because the old restart caused no `503`. Both runs are kept; neither was repeated to get a pass.
- `run-qa52.sh` has `--timeseries` and `--evidence`; `qa52_series.py` and two plot scripts turn the runs into CSV, JSON and 14 graphs.
- F3 now uses the architecture §18 rule: 4 s for requests sent before the first `503`, 1 s for every later one, with `202`s and `503`s counted separately.
- No product code, infra file, limit, timeout or k6 threshold changed.

**Verdict lines** (QA 5.2 at commit `a1fbcbb`, resilience at `e0ea6c4`)
```text
Baseline  QA 5.2: PASS — sent=1501 final=1501 lost=0 extra=0 failed=0 queued_left=0 dup_tickets=0 step_failed=0 availability=100% drain_s=-0.1 (k6 exit 0, verifier exit 0)
Run 1     QA 5.2: PASS — sent=1501 final=1501 lost=0 extra=0 failed=0 queued_left=0 dup_tickets=0 step_failed=0 availability=100% drain_s=-0.4 (k6 exit 0, verifier exit 0)
Run 2     QA 5.2: PASS — sent=1501 final=1501 lost=0 extra=0 failed=0 queued_left=0 dup_tickets=0 step_failed=0 availability=100% drain_s=-0.4 (k6 exit 0, verifier exit 0)
Run 3     QA 5.2: PASS — sent=1501 final=1501 lost=0 extra=0 failed=0 queued_left=0 dup_tickets=0 step_failed=0 availability=100% drain_s=-0.2 (k6 exit 0, verifier exit 0)
Resilience  resilience: FAILED (see docs/m3/qa/resilience/results.md)
```
Resilience by scenario (summary, not script output): F1 PASS, F2 PASS, F3 FAIL, F4 PASS; `make` exit 2. The first run at `a1fbcbb` had the same line and the same four results.

## 2. Files created / edited
| Path | Action (created / edited / deleted) | What changed |
|---|---|---|
| `tests/load/run-qa52.sh` | edited | `--timeseries`, `--evidence`, measured fault times, evidence for failed runs too |
| `tests/load/qa52_series.py` | created | 5 s buckets, fault events, evidence JSON, `runs.md` row |
| `tests/load/plot_qa52.py` | created | QA 5.2 graphs |
| `tests/load/README.md` | edited | QA 5.2 section: new flags, evidence files |
| `tests/resilience/run_resilience.sh` | edited | F3 only: stop Redis, 5 s, start (allowed by the architect after the first round) |
| `tests/resilience/checks.py` | edited | F3 split, "stimulus not observed" text, measured stop/start times; extra raw fields for the F1 and F2 graphs; commit in every raw file |
| `tests/resilience/README.md` | edited | F3 row and explanation |
| `tests/resilience/plot_resilience.py` | created | F1–F4 graphs |
| `docs/m3/qa/qa52/**` | created | `results.md`, `runs.md`, 4 JSON, 4 series CSV, 4 events CSV, 10 graphs |
| `docs/m3/qa/resilience/**` | regenerated / created | `results.md`, 8 raw JSON (two full runs), `analysis.md`, 4 graphs |
| `docs/m3/reports/P7-02_REPORT.md` | created | This report |

`qa-5-2-civic-spike.js` and `verify_qa52.py` were not changed.

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| none | |

## 3. Acceptance Criteria check
| AC | Status (✅ / ⚠️ / ❌) | Evidence (test name, command output line, screenshot path) |
|---|---|---|
| AC1 | ⚠️ | `bash -n` clean; both plot scripts run from a fresh clone and reproduce the committed PNGs byte for byte. Ruff is green on `tests/load` and `tests/resilience`. The full `../tests` command has 42 errors, all in `tests/security/qa53_live.py`; they were there before this task and are out of scope |
| AC2 | ✅ | Four verdict lines in §1; files in `docs/m3/qa/qa52/` |
| AC3 | ⚠️ | F3 split implemented, full run done, `results.md` with four scenarios and the new F3 rows, four graphs, `analysis.md`. **F3 FAIL** (§6 #1b) |
| AC4 | ✅ | `CLEAN` |
| AC5 | ✅ | `agent-docs`, `protected-docs`, `no-ai-attribution` green (§4); `backend` did not run, no path it watches changed |

## 4. Verification commands — real results
```text
$ bash -n tests/load/run-qa52.sh && bash -n tests/resilience/run_resilience.sh     no output, exit 0

$ printf 'reset\n' | make reset && make smoke      before each of the four runs: exit 0
  (waited 8-10 s between the two until every container was healthy, see §5 #1; smoke with SMOKE_STRICT=1)

$ make load-qa52 ARGS="--rate 300 --duration 5m --no-faults --timeseries --evidence"                  exit 0
$ make load-qa52 ARGS="--rate 300 --duration 5m --faults 60,90,100,170 --timeseries --evidence"  x 3  exit 0, 0, 0
  verdict lines: §1. k6 thresholds and verifier checks (a)-(f): all PASS in all four runs

$ printf 'reset\n' | make resilience                exit 2   (at e0ea6c4, with the new F3 stimulus)
F1 PASS  lost = 0 · 45 tickets + 5 MERGED · drained 2.4 s after the restart
F2 PASS  10 x 201, p95 58.7 ms · alert.new 10/10, slowest 59.0 ms · archive after 0.2 s
F3 PASS  POST /tickets during the outage answers 503, nothing else fails  ->  63 x 503 ['INTAKE_UNAVAILABLE'], 9 x 202, 0 other []
F3 FAIL  first 503 / requests sent before it (that one included): slowest ≤ 4 s  ->  first 503 4.63 s after the stop was requested; slowest 4153.5 ms, 21 of 28 over 1 s
F3 PASS  after the first 503: every request answers ≤ 1 s, 202 or 503  ->  slowest 57.7 ms, 44 of 44 in time (503: 42 of 42 in time, slowest 57.7 ms; 202: 2 of 2 in time, slowest 48.4 ms)
F3 PASS  every probe answered 202 ends ACCEPTED/MERGED (redelivery included)  ->  9/9, the last one at most 7.7 s after Redis is back
F3 PASS  a new report is ACCEPTED ≤ 30 s after Redis is back  ->  ACCEPTED, 7.7 s
F3 PASS  the console gets alert.new ≤ 30 s after Redis is back  ->  7.4 s; before it 11 SOS answered 503
F3 NOTE  Redis: stop requested / stopped / start requested / started  ->  0 / 0.6 / 5.6 / 6.1 s
F4 PASS  5 deliveries, DLQ after 246.3 s · replay: 5 deliveries, DLQ after 267.4 s
resilience: FAILED (see docs/m3/qa/resilience/results.md)

First full run, at a1fbcbb with the old stimulus (`restart redis`):  exit 2
F1, F2, F4 PASS · F3 FAIL: no 503 seen, 37 x 202, slowest 2115.0 ms, 37/37 final

$ uv run --with matplotlib python tests/load/plot_qa52.py                exit 0, 10 graphs
$ uv run --with matplotlib python tests/resilience/plot_resilience.py    exit 0, 4 graphs
$ grep -rnE '\+20[0-9]{9,}|eyJ[A-Za-z0-9_-]{10,}|X-Amz-' docs/m3/qa/qa52 docs/m3/qa/resilience || echo CLEAN
CLEAN

$ cd backend && uv run ruff check ../tests/load ../tests/resilience      All checks passed!
$ uv run ruff format --check ../tests                                    11 files already formatted
```

<details><summary><code>uv run ruff check ../tests</code>: 42 existing errors, all in <code>tests/security/qa53_live.py</code> (not touched)</summary>

```text
tests/security/qa53_live.py:59:12: S603 `subprocess` call: check for execution of untrusted input
tests/security/qa53_live.py:60:9: S607 Starting a process with a partial executable path
tests/security/qa53_live.py:198:5: S101 Use of `assert` detected
tests/security/qa53_live.py:199:5: S101 Use of `assert` detected
tests/security/qa53_live.py:230:5: S101 Use of `assert` detected
tests/security/qa53_live.py:231:5: S101 Use of `assert` detected
tests/security/qa53_live.py:236:5: S101 Use of `assert` detected
tests/security/qa53_live.py:267:5: S101 Use of `assert` detected
tests/security/qa53_live.py:268:5: S101 Use of `assert` detected
tests/security/qa53_live.py:270:9: S101 Use of `assert` detected
tests/security/qa53_live.py:272:9: S101 Use of `assert` detected
tests/security/qa53_live.py:321:5: S101 Use of `assert` detected
tests/security/qa53_live.py:322:5: S101 Use of `assert` detected
tests/security/qa53_live.py:323:5: S101 Use of `assert` detected
tests/security/qa53_live.py:324:5: S101 Use of `assert` detected
tests/security/qa53_live.py:347:9: S608 Possible SQL injection vector through string-based query construction
tests/security/qa53_live.py:375:5: S101 Use of `assert` detected
tests/security/qa53_live.py:376:5: S101 Use of `assert` detected
tests/security/qa53_live.py:377:5: S101 Use of `assert` detected
tests/security/qa53_live.py:393:27: S608 Possible SQL injection vector through string-based query construction
tests/security/qa53_live.py:393:70: S608 Possible SQL injection vector through string-based query construction
tests/security/qa53_live.py:395:20: S603 `subprocess` call: check for execution of untrusted input
tests/security/qa53_live.py:402:40: S608 Possible SQL injection vector through string-based query construction
tests/security/qa53_live.py:409:5: S101 Use of `assert` detected
tests/security/qa53_live.py:410:5: S101 Use of `assert` detected
tests/security/qa53_live.py:456:5: S101 Use of `assert` detected
tests/security/qa53_live.py:457:5: S101 Use of `assert` detected
tests/security/qa53_live.py:458:5: S101 Use of `assert` detected
tests/security/qa53_live.py:459:5: S101 Use of `assert` detected
tests/security/qa53_live.py:484:5: S101 Use of `assert` detected
tests/security/qa53_live.py:485:5: S101 Use of `assert` detected
tests/security/qa53_live.py:486:5: S101 Use of `assert` detected
tests/security/qa53_live.py:487:5: S101 Use of `assert` detected
tests/security/qa53_live.py:488:5: S101 Use of `assert` detected
tests/security/qa53_live.py:493:5: S101 Use of `assert` detected
tests/security/qa53_live.py:494:5: S101 Use of `assert` detected
tests/security/qa53_live.py:496:5: S101 Use of `assert` detected
tests/security/qa53_live.py:497:5: S101 Use of `assert` detected
tests/security/qa53_live.py:541:5: S101 Use of `assert` detected
tests/security/qa53_live.py:554:5: S101 Use of `assert` detected
tests/security/qa53_live.py:583:5: S101 Use of `assert` detected
tests/security/qa53_live.py:592:5: S101 Use of `assert` detected
Found 42 errors.
```
</details>

**Trial runs of the new tooling** (before the tooling commit, output outside the repo, not evidence): a 2-minute fault run PASS (600 of 600), a 1-minute run without faults PASS, a run with a wrong password on purpose (recorded as FAIL, as intended), F1, F2 and F3 once on a used stack, and F3 a second time. Both F3 trials did get a `503` and passed the new rule:

| F3 trial | First `503` after the restart began | Before it: slowest (limit 4 s) | After it: in time (limit 1 s) | Slowest after it |
|---|---|---|---|---|
| `20261214T140309Z` | 2.67 s | 2.16 s | 19 of 19 (all `503`) | 53.0 ms |
| `20261214T140415Z` | 2.63 s | 2.15 s | 18 of 18 (all `503`) | 54.5 ms |

**Trial of the new F3 stimulus** (F3 only, used stack, before commit `e0ea6c4`, output outside the repo, not evidence): **FAIL, on the other limit.** First `503` 0.44 s after the stop; before it slowest 152.2 ms, 0 over 4 s; after it 62 of 66 in time (`503`: 24 of 24; `202`: 38 of 42, slowest 2,153.1 ms). Cause: the 5 s memo ran out while Redis was still starting, and four requests waited for a new connection. Nothing was changed because of it except one line break in a text for the linter.

**PR CI (mandatory, D-M3-17):** PR #73, second round at `5c144d2`: `agent-docs` ✅ · `protected-docs` ✅ · `no-ai-attribution` ✅. First round at `6d7b2a1`: the same three ✅. `backend`, `web`, `mobile` and `tokens` did not run (path filters); the external `Graphify` app reported "skipping". The commit that adds this line changes only the report; its own CI run is on the PR.

### 4b. Live verification by proxy (D-M3-22, only when the member's laptop cannot run the stack + emulator)
Not needed: every run was done on Shahd's laptop.

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | `make smoke` right after `make reset` fails (`503`) | `reset.sh` returns while the services are still starting | Waited until every container was healthy, then ran `make smoke`. No script in `infra/` was changed |
| 2 | k6's per-request output would hold presigned URLs | k6 adds `url` and `error` tags to every request | `--system-tags` without these two, only with `--timeseries`. The raw file was searched: 0 hits |
| 3 | A run in which nothing was sent showed "100 %" and "0 ms" in `runs.md` | k6 reports a rate without samples as 0 failures | Such a row now shows `n/a`. Found with the wrong-password trial |
| 4 | F1 and F2 raw files had no send or fault times | Not needed before P7-02 | Added to `checks.py`: F1 `timeline`, `kill_requested_at_s`, `worker_started_at_s`; F2 `alerts`, `paused_at_s`, `unpaused_at_s`. Load and limits unchanged |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | First F3 run: no `503` occurred, because the restart gap was shorter than civic's retry | The limits could not be judged | **Decided by architect:** F3 now stops Redis for 5 s; a run without a `503` stays a FAIL. Done at `e0ea6c4` |
| 1b | **F3 FAIL with the new stimulus:** requests sent before the first `503` took up to 4.15 s (19 over 4 s). Civic's two connect tries of 2 s each, plus the pause between them, are just over the 4 s limit | The limit is missed by 0.15 s. Nothing accepted was lost; after the first `503` 44 of 44 were in time | Architect decides on §9 #4 |
| 1c | After a Redis outage, civic intake goes on answering `503` for about 7 s, because each slow failure renews the 5 s memo. In the trial, four `202`s took 2.15 s when the memo ran out too early | Reports are refused although Redis is back (clients retry with the same key) | Architect decides on §9 #4 |
| 2 | The killed worker held no entry in any run | The 60–90 s `XAUTOCLAIM` path after a kill is not shown by QA 5.2 or F1 | None needed for "0 lost"; F4 and P3-05 show redelivery |
| 3 | Baseline: one stall of about 1 s at +77 s (slowest request 845.6 ms), in the upload-URL, storage and report requests at once | p95 and the verdict are not affected | Cause not proven. Windows logged Bluetooth and Wi-Fi driver events within 10 s of it |
| 4 | Overlapping availability labels in `qa52-runs.png` | – | **Fixed** at `2d36218`; graphs redrawn from the committed data, no new QA 5.2 run |
| 5 | 42 ruff errors in `tests/security/qa53_live.py` when linted from `backend/` | AC1's literal command is red; CI does not lint this folder | §9 #3 |
| 6 | After a Redis restart of about 1 s, SOS intake answers `503` for about 5 s more | Citizens see the direct-dial screen in that time | Known behaviour (5 s memo); listed for the M4 risks |

## 7. Manual human steps needed
- [ ] Moaz: review and merge.
- [ ] Architect: decide §9 #4 before the PDF quotes F3.

## 8. Contract & architecture checks
- [x] Endpoints / fields / error codes match SAD Section 4 exactly (none added or changed)
- [x] `uv run lint-imports` (backend) / layer check (mobile) / eslint boundaries (web): not applicable, no product code changed
- [x] No secrets or PII in code, logs, fixtures, or commits
- [x] OpenAPI export updated: not applicable, no route changed
- [x] Design System tokens: not applicable, no UI work
- [x] No AI attribution in any commit or the PR text
- [x] Commits authored by the member's own git identity

## 9. Proposed design changes (for the architect → ADR)
| # | Proposal | Reason | Affected docs (SAD sections, diagrams, architecture.md) |
|---|---|---|---|
| 1 | F3 stimulus: `stop redis`, wait 5 s, `start redis` | The restart gap gave a `503` only by chance | **Decided by architect: approved and done.** For the wrap-up: architecture §21.4, §22.4 still say "restarted" |
| 2 | How to judge an F3 run without a `503` | R5 did not cover this case | **Decided by architect:** FAIL, "stimulus not observed: no 503 during the Redis outage". Done |
| 3 | Lint `tests/` in CI with the ignores that `backend/**/tests/**` already has | The ruff ignores do not match paths outside `backend/` | **Deferred to the Phase 7 wrap-up** (`backend/pyproject.toml`, `backend.yml`) |
| 4 | New: choose one for the F3 miss. (a) Product: a shorter civic connect timeout, e.g. 1 s, so two tries end in about 2 s. (b) Contract: raise the first limit in §18 to 4.5 s. Either way, consider letting only one request test Redis when the memo runs out | 2 × 2 s plus the pause cannot fit into 4 s; the memo's end causes slow answers or a longer refusal | architecture §18; `civic/config.py`, `redis_health.py` |

## 10. Notes for the next task / reviewer
- Start with `docs/m3/qa/qa52/results.md` and `docs/m3/qa/resilience/analysis.md`; both end with the tables for the PDF and for M4.
- QA 5.2 evidence names `a1fbcbb`, the latest resilience evidence `e0ea6c4`. The two commits between them change graph labels and `tests/resilience` only, not the QA 5.2 runner.
- The F3 limit change is in `f3_bounds()` in `checks.py`. Applied to the three older raw files, the new rule gives: `20261212T234138Z` no `503`, `20261213T002116Z` within both limits (2.15 s before, 54 ms after), `20261213T031242Z` within both limits.
- P7-01 can reuse the drawing helpers in `tests/load/plot_qa52.py`.
