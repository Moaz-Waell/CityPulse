# P7-02 — Completion Report

| Field | Value |
|---|---|
| Task | P7-02 — QA 5.2 evidence (300 reports/min with faults) and the fault-injection re-run |
| Member | Shahd Osama |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `feat/P7-02-qa52-evidence` @ `234d608` (last code and evidence commit; only report commits follow) |
| PR | https://github.com/Moaz-Waell/CityPulse/pull/73 |
| Rebased on `origin/dev` at | `da9dc18` |
| Overall status | ⚠️ Complete with open issues: F3 FAILS in the official resilience run because no `503` occurred (§6 #1) |

## 1. Summary (3–6 bullets)
- **QA 5.2 passes:** baseline and 3 official fault runs, each from a fresh stack: 6,004 reports, 0 lost, 100 % availability. Intake p95 is 305 ms with faults and 7.3 ms without.
- **Resilience: F1, F2, F4 PASS, F3 FAIL.** Redis was away for only 0.6 s, civic's one retry covered the gap, and all 37 probes got `202`. The scenario needs a `503` to judge its limits. It was not run again to get a pass.
- `run-qa52.sh` has `--timeseries` and `--evidence`; `qa52_series.py` and two plot scripts turn the runs into CSV, JSON and 14 graphs.
- F3 now uses the architecture §18 rule: 4 s for requests sent before the first `503`, 1 s for every later one, with `202`s and `503`s counted separately.
- No product code, infra file, limit, timeout or k6 threshold changed.

**Verdict lines** (all runs at commit `a1fbcbb`)
```text
Baseline  QA 5.2: PASS — sent=1501 final=1501 lost=0 extra=0 failed=0 queued_left=0 dup_tickets=0 step_failed=0 availability=100% drain_s=-0.1 (k6 exit 0, verifier exit 0)
Run 1     QA 5.2: PASS — sent=1501 final=1501 lost=0 extra=0 failed=0 queued_left=0 dup_tickets=0 step_failed=0 availability=100% drain_s=-0.4 (k6 exit 0, verifier exit 0)
Run 2     QA 5.2: PASS — sent=1501 final=1501 lost=0 extra=0 failed=0 queued_left=0 dup_tickets=0 step_failed=0 availability=100% drain_s=-0.4 (k6 exit 0, verifier exit 0)
Run 3     QA 5.2: PASS — sent=1501 final=1501 lost=0 extra=0 failed=0 queued_left=0 dup_tickets=0 step_failed=0 availability=100% drain_s=-0.2 (k6 exit 0, verifier exit 0)
Resilience  resilience: FAILED (see docs/m3/qa/resilience/results.md)
```
Resilience by scenario (summary, not script output): F1 PASS, F2 PASS, F3 FAIL, F4 PASS; `make` exit 2.

## 2. Files created / edited
| Path | Action (created / edited / deleted) | What changed |
|---|---|---|
| `tests/load/run-qa52.sh` | edited | `--timeseries`, `--evidence`, measured fault times, evidence for failed runs too |
| `tests/load/qa52_series.py` | created | 5 s buckets, fault events, evidence JSON, `runs.md` row |
| `tests/load/plot_qa52.py` | created | QA 5.2 graphs |
| `tests/load/README.md` | edited | QA 5.2 section: new flags, evidence files |
| `tests/resilience/checks.py` | edited | F3 split; extra raw fields for the F1 and F2 graphs |
| `tests/resilience/README.md` | edited | F3 row and explanation |
| `tests/resilience/plot_resilience.py` | created | F1–F4 graphs |
| `docs/m3/qa/qa52/**` | created | `results.md`, `runs.md`, 4 JSON, 4 series CSV, 4 events CSV, 10 graphs |
| `docs/m3/qa/resilience/**` | regenerated / created | `results.md`, 4 raw JSON, `analysis.md`, 4 graphs |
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
| AC3 | ⚠️ | F3 split implemented, full run done, `results.md` with four scenarios and the new F3 rows, four graphs, `analysis.md`. **F3 FAIL** (§6 #1) |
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

$ printf 'reset\n' | make resilience                exit 2
F1 PASS  lost = 0 · 45 tickets + 5 MERGED · drained 2.4 s after the restart
F2 PASS  10 x 201, p95 64.1 ms · alert.new 10/10, slowest 64.4 ms · archive after 0.3 s
F3 FAIL  POST /tickets during the restart answers 503, nothing else fails  ->  0 x 503 [], 37 x 202, 0 other []
F3 FAIL  first 503 / requests sent before it (that one included): slowest ≤ 4 s  ->  no 503 seen; slowest 2115.0 ms
F3 FAIL  after the first 503: every request answers ≤ 1 s, 202 or 503  ->  no 503 seen
F3 PASS  every probe answered 202 ends ACCEPTED/MERGED (redelivery included)  ->  37/37
F3 PASS  a new report is ACCEPTED ≤ 30 s after Redis is back  ->  ACCEPTED, 1.6 s
F3 PASS  the console gets alert.new ≤ 30 s after Redis is back  ->  5.5 s
F4 PASS  5 deliveries, DLQ after 244.8 s · replay: 5 deliveries, DLQ after 267.6 s
resilience: FAILED (see docs/m3/qa/resilience/results.md)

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

**PR CI (mandatory, D-M3-17):** PR #73 at `74ecf07`: `agent-docs` ✅ · `protected-docs` ✅ · `no-ai-attribution` ✅. `backend`, `web`, `mobile` and `tokens` did not run (path filters). The external `Graphify` app reported "skipping". This commit changes only the report; its own CI run is on the PR.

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
| 1 | **F3 FAIL: no `503` occurred.** Redis refused connections for about 0.6 s. Civic retries once (2 s connect timeout); the three requests caught in the gap took 1.16–2.12 s and then got `202` | The 4 s and 1 s limits have no official measurement in this run. Nothing was lost, nothing hung. Run `20261212T234138Z` ended the same way | Architect decides on §9 #1, then one more `make resilience` |
| 2 | The killed worker held no entry in any run | The 60–90 s `XAUTOCLAIM` path after a kill is not shown by QA 5.2 or F1 | None needed for "0 lost"; F4 and P3-05 show redelivery |
| 3 | Baseline: one stall of about 1 s at +77 s (slowest request 845.6 ms), in the upload-URL, storage and report requests at once | p95 and the verdict are not affected | Cause not proven. Windows logged Bluetooth and Wi-Fi driver events within 10 s of it |
| 4 | In `qa52-runs.png` the four "100.00" labels of the availability panel overlap | Cosmetic; the values are in `results.md` §4 | Left as it is, because a tooling change after the official runs would mean repeating them. One-line fix in `plot_qa52.py` (`%.2f` → `%g`) if the reviewer accepts it without new runs |
| 5 | 42 ruff errors in `tests/security/qa53_live.py` when linted from `backend/` | AC1's literal command is red; CI does not lint this folder | §9 #3 |
| 6 | After a Redis restart of about 1 s, SOS intake answers `503` for about 5 s more | Citizens see the direct-dial screen in that time | Known behaviour (5 s memo); listed for the M4 risks |

## 7. Manual human steps needed
- [ ] Moaz: review and merge.
- [ ] Architect: decide §9 #1 before the PDF quotes F3.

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
| 1 | F3 stimulus: `stop redis`, wait 5 s, `start redis`, in place of `restart redis` | The restart leaves a gap of about 0.6–1 s, so a `503` appears by chance: 2 of the 4 committed runs had none. A fixed outage longer than civic's retry always tests the limits | architecture §21.4, §22.4; `tests/resilience/run_resilience.sh` (not in this task's file list) |
| 2 | Decide whether "no `503`, nothing lost, nothing over 4 s" is a PASS of F3 | R5 does not cover this case; the script keeps it a FAIL | architecture §18 |
| 3 | Lint `tests/` in CI with the ignores that `backend/**/tests/**` already has | The ruff ignores do not match paths outside `backend/` | `backend/pyproject.toml`, `backend.yml` |

## 10. Notes for the next task / reviewer
- Start with `docs/m3/qa/qa52/results.md` and `docs/m3/qa/resilience/analysis.md`; both end with the tables for the PDF and for M4.
- The evidence JSON files name commit `a1fbcbb`. Only evidence and report commits follow it.
- The F3 limit change is in `f3_bounds()` in `checks.py`. Applied to the three older raw files, the new rule gives: `20261212T234138Z` no `503`, `20261213T002116Z` within both limits (2.15 s before, 54 ms after), `20261213T031242Z` within both limits.
- P7-01 can reuse the drawing helpers in `tests/load/plot_qa52.py`.
