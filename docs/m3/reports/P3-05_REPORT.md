# P3-05 — Completion Report

| Field | Value |
|---|---|
| Task | P3-05 — QA 5.2 harness: k6 civic spike (300 reports/min) + worker kill / DB pause fault injection + 0-lost verifier, and 30 m spatial edge-case & concurrency tests |
| Member | Zeyad Mohamed (`zeyadx911`) |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `feat/P3-05-civic-qa52-tests` @ `561ecb4` (before this report commit) |
| PR | not opened yet (per instructions) |
| Rebased on `origin/dev` at | `eb8da45` (P3-02 merged; `git fetch` showed nothing newer) |
| Overall status | ⚠️ Complete with open issues: harness + suite done and green; one real QA 5.2 finding (§6 #1); CI pending until the PR is opened |

## 1. Summary
- **k6 spike** `tests/load/qa-5-2-civic-spike.js`: `constant-arrival-rate` 300 reports/min. Each report = `upload-urls` → direct `PUT` to MinIO → `POST /tickets` with a fresh `Idempotency-Key`. 80 % random points in the 4 seeded zones, 20 % ≤ 15 m from 10 hot spots, random category. Every 50th report is replayed with the same key + body (must get the same `receipt_id`). Replays are **not** counted in `intake_202`. The summary JSON is curated (no token, no URL).
- **Runner** `tests/load/run-qa52.sh`: preflight (k6, smoke), DLQ baseline (`DLQ_START`), k6 in the background, fault timeline (worker `SIGKILL` → start, PostgreSQL `pause` → `unpause`), verifier, one verdict line.
  - It refuses fault times ≥ the duration, so a 2 m dry run uses `--faults 20,40,70,90`; the defaults 60/90/150/170 are kept for the 5 m run.
  - The k6 log is redacted.
- **Verifier** `tests/load/verify_qa52.py`: runs inside the worker and only reads. It applies R5 checks (a)–(f), with `lost = max(0, sent − found)` and `extra = found − sent` reported but not failed. It also prints the queued → final latency and the drain time.
- **Edge suite** `backend/tests/integration/test_civic_dedup_edges.py`: 32 tests covering all 7 R6 cases. All points come from `ST_Project`, and the suite uses the `conftest.py` fixtures unchanged. Green 3× in a row; a lock-removal mutation turns every concurrency test red (§10).
- **Dry runs (300/min, 2 m), final code:** with faults → **PASS**, sent 601 / final 601 / lost 0 / failed 0 / dup 0 / availability 100 %. Without faults → **PASS**, same counts.
- **Finding:** `POST /tickets` reads PostgreSQL on a `civic:categories` cache miss (60 s TTL). A PostgreSQL pause that contains an expiry blocks intake. Measured: **78.8 % availability** (127 gateway 504s), still 0 lost (§6 #1, §9).

## 2. Files created / edited
| Path | Action | What changed |
|---|---|---|
| `tests/load/qa-5-2-civic-spike.js` | created | k6 spike (R1–R3), curated `handleSummary` |
| `tests/load/run-qa52.sh` | created (mode 100755, LF) | Orchestration + fault injection (R4) |
| `tests/load/verify_qa52.py` | created | Read-only 0-lost verifier (R5) + `MODE=baseline` for the DLQ length |
| `tests/load/fixtures/report.jpg` | created | Synthetic 640×480 pattern JPEG, 51.8 KB, no EXIF |
| `tests/load/fixtures/README.md` | created | How the fixture was made (script inline) |
| `tests/load/README.md` | created | How to run, every knob, how to read the verdict, `extra`, token lifetime, Windows notes |
| `tests/load/.gitignore` | created | `out/` |
| `Makefile` | edited | One target `load-qa52` (+ `.PHONY`) |
| `backend/tests/integration/test_civic_dedup_edges.py` | created | R6 suite, 32 tests |
| `docs/m3/reports/assets/P3-05-dryrun-{faults,nofaults}-run.txt` | created | Full run output: fault timeline, k6 summary, verifier, verdict |
| `docs/m3/reports/assets/P3-05-dryrun-{faults,nofaults}-k6-summary.json` | created | Curated k6 summary |
| `docs/m3/reports/assets/P3-05-experiment-long-pg-pause-{run.txt,k6-summary.json}` | created | Extra run for the §6 #1 finding (65 s pause) |
| `docs/m3/reports/P3-05_REPORT.md` | created | This report |

### Out-of-scope edits
| Path | Why it was necessary |
|---|---|
| none | — (no civic/worker code changed; the two mutation checks in §10 were local and reverted with `git checkout`, never committed) |

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ | `32 passed` × 3 (before and after the rebase, §4); ruff, format, mypy and lint-imports clean |
| AC2 | ✅ (deviation in the command) | `--rate 300 --duration 2m --faults 20,40,70,90` → `QA 5.2: PASS — sent=601 final=601 lost=0 extra=0 failed=0 queued_left=0 dup_tickets=0 step_failed=0 availability=100% drain_s=-0.6`. The literal AC2 command (default faults at 150/170 s in a 2 m run) is now **refused by design** (your item 1). Run as `bash tests/load/run-qa52.sh …` because `make` is not installed in this Git Bash; the target is a one-line passthrough. Assets: `P3-05-dryrun-faults-*` |
| AC3 | ✅ | `--no-faults` → `PASS`, same counts, `drain_s=-0.6`. Drain times in §10 |
| AC4 | ✅ | §8a maps all six Table 3.8 parts |
| AC5 | ✅ | `grep -rEi "bearer\|x-amz-signature\|\+2010" tests/load/out docs/m3/reports/assets/P3-05-*` → `clean`. The only committed `+2010…` is the k6 default `SEED_PHONE`, Sara's **seed** number, already public in `infra/seed/seed_manifest.json`; it is needed to log in and is never printed |
| AC6 | ⏳ pending | PR not opened (per instructions), so CI has not run. Local equivalents of `backend` are green (§4) |

## 4. Verification commands — real results
```text
$ cd backend
$ uv run ruff check . && uv run ruff format --check . && uv run mypy packages && uv run lint-imports
All checks passed!
247 files already formatted
Success: no issues found in 232 source files
Contracts: 9 kept, 0 broken.
$ uv run ruff check ../tests/load/verify_qa52.py && uv run mypy --strict ../tests/load/verify_qa52.py
All checks passed!
Success: no issues found in 1 source file

$ uv run pytest tests/integration/test_civic_dedup_edges.py -q     # x3, after the rebase
32 passed in 39.11s
32 passed in 35.90s
32 passed in 37.50s
(also 3x before the rebase: 32 passed in 35.62s / 34.64s / 33.11s)

$ k6 version
k6.exe v2.4.0 (commit/dd9395906d, go1.26.11, windows/amd64)      # winget, k6 v2

$ docker compose up -d --build && SMOKE_STRICT=1 make smoke       # run as bash infra/scripts/smoke.sh
... all containers healthy, gateway/services/console/worker checks OK ... smoke: done

$ bash tests/load/run-qa52.sh --rate 300 --duration 2m --faults 20,40,70,90
[13:53:11] FAULT +20s: SIGKILL worker
[13:53:31] FAULT +40s: start worker
[13:54:01] FAULT +70s: pause postgres
[13:54:21] FAULT +90s: unpause postgres
  availability      100 %  (POST /tickets, http_req_failed)
  intake_latency    med 9.4  p95 15.6  p99 17.8  max 24.8 ms
  idem replays      13, ok rate 1
  PASS x5 thresholds (post_tickets, upload_urls, put_media 99.9 %; intake_latency p95; idem_replay_ok)
receipts by status: ACCEPTED=427, MERGED=174
queued -> final: med 0.1 s, p95 19.5 s, p99 23.5 s, max 70.6 s (196 receipts > 5 s)
  PASS (a)..(f)
QA 5.2: PASS — sent=601 final=601 lost=0 extra=0 failed=0 queued_left=0 dup_tickets=0 step_failed=0 availability=100% drain_s=-0.6 (k6 exit 0, verifier exit 0)

$ bash tests/load/run-qa52.sh --rate 300 --duration 2m --no-faults
  availability      100 %   intake_latency med 9.6  p95 15.0  p99 20.9  max 29.2 ms
receipts by status: ACCEPTED=407, MERGED=194
queued -> final: med 0.0 s, p95 0.1 s, p99 0.1 s, max 0.1 s (0 receipts > 5 s)
QA 5.2: PASS — sent=601 final=601 lost=0 extra=0 failed=0 queued_left=0 dup_tickets=0 step_failed=0 availability=100% drain_s=-0.6 (k6 exit 0, verifier exit 0)

$ grep -rEi "bearer|x-amz-signature|\+2010" tests/load/out docs/m3/reports/assets/P3-05-* || echo "clean"
clean
```
Full outputs: `docs/m3/reports/assets/P3-05-dryrun-faults-run.txt`, `P3-05-dryrun-nofaults-run.txt`.
`make` is not installed in this Git Bash, so `make smoke` / `make load-qa52` were run as the scripts they wrap (identical arguments).

**PR CI:** pending — PR not opened per instructions (`backend`, `agent-docs`, `protected-docs`, `no-ai-attribution` to be pasted after the PR).

### 4b. Live verification by proxy
Not needed: Zeyad's laptop ran the stack and k6 (16 GB). No emulator step in this task.

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | R1 "refresh the token per VU" cannot work as written | Refresh tokens rotate and reuse revokes all sessions (D6-2). k6 VUs share no state, so many VUs would present one refresh token; per-VU logins hit the gateway login limit (10/min per IP) | `setup()` refuses a `DURATION` that does not fit in one 15-min token (limit ≈ 12 min). The per-VU refresh code is kept only as a guard and never fires in a valid run (`token_refresh_attempts = 0`). See §6 #3 |
| 2 | Default fault times do not fit a 2 m dry run | Spec timeline 60/90/150/170 s | Runner refuses any fault ≥ duration; `--faults K,S,P,U` / `FAULT_*_AT` env; docs use 20,40,70,90 for 2 m |
| 3 | First fault run: `docker compose start worker` also re-ran migrate/seed/minio-init (~10 s extra outage) | `start` starts the service's `depends_on` jobs | Use `docker compose up -d --no-deps worker` |
| 4 | Drain time showed −5.3 s | Measured against the padded window end | Verifier takes `K6_END` (unpadded) for the drain |
| 5 | A run where `upload-urls` or the `PUT` failed would still print PASS (no report sent, so it is not "lost") | Only `POST /tickets` had a threshold | Added `http_req_failed{name:upload_urls}` and `{name:put_media}` < 0.001, and `step_failed` in the verdict |
| 6 | k6 is v2.4.0 (winget), newer than the docs I know | — | Checked with `k6 inspect` and a probe that `handleSummary` still receives `setup_data` (it does) |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | **`POST /tickets` waits on PostgreSQL on a category-cache miss.** `IntakeService.submit` → `CategoryService.require_active` → `civic:categories` (Redis, `EX 60`). A miss reads PostgreSQL. SAD Table 3.8 *Environment/Response measure* says "Intake Controller + Event Publisher write only to Redis … no request waits on the DB". | Measured (`P3-05-experiment-long-pg-pause-*`, pause +30 → +95 s, so it must contain an expiry): availability **78.833 %** (127/600 non-202; all were gateway `proxy_read_timeout 10s` 504s, the first at 13:49:39, about 60 s after `setup()` filled the cache), `intake_latency` p95 10.0 s. **0 lost**: 118 of the 127 were still queued once PostgreSQL came back (`extra=118`); 9 never reached the stream (the client would retry). The spec's 20 s pause hits an expiry only by chance (≈ 1 in 3); the dry runs at 70–90 s were lucky. | Owner of P3-01 (Youstina) / Shahd: serve the last good category list when PostgreSQL is slow or down (stale-while-error copy in Redis or in process, short DB timeout). Not changed here (out of scope, §3.3). P7-02 must report this, not tune it away. See §9 |
| 2 | In-flight entries of a killed worker wait for `XAUTOCLAIM` (`min_idle_ms` 60 s, reclaim every 30 s) | Fault run: max queued → final 70.6 s for a few receipts (read-ahead = concurrency = 4); 0 lost | None needed for 0-lost. P7-02: expect `drain_s` up to ~90 s if the kill is late in the run. The verifier's `DRAIN_TIMEOUT_S` 600 is ample |
| 3 | Runs are capped at ≈ 12 min (one access token) | Fine for the 5 m evidence run | If a longer soak is needed: `setup()` could pre-issue several sessions (login burst 5) and hand one to each VU group, each refreshed by exactly one VU — needs design |
| 4 | `make help` does not list `load-qa52` | The help regex `^[a-z-]+:` skips names with digits | Cosmetic; widen the regex in a later Makefile PR (I may add only one target here) |
| 5 | Merge ratio drifts between runs (MERGED 128 → 174 → 194 of ~600) | Open tickets from earlier runs stay open; hot-spot reports merge into them | P7-02: start from a reset DB (`make reset`) or report the ratio with this caveat |

## 7. Manual human steps needed
- [ ] Install k6 once: `winget install k6 --source winget`, then open a new terminal (or `export PATH="/c/Program Files/k6:$PATH"` in Git Bash).
- [ ] Open the PR and paste the CI checks into §4.

## 8. Contract & architecture checks
- [x] No endpoint, field, state or error code invented; the harness uses SAD Table 4.4 routes and the §17 receipt shape. One contract gap found and reported (§6 #1)
- [x] `uv run lint-imports` → 9 kept, 0 broken
- [x] No secrets or PII in code, logs, fixtures, or commits (AC5 grep clean; the fixture is synthetic, no EXIF; summary JSON is curated)
- [x] OpenAPI unchanged (no routes changed)
- [x] Design System: n/a (no UI)
- [x] No AI attribution in any commit (`git log` checked: no trailer, no "Generated with", no link)
- [x] Commits authored by `zeyadx911`

### 8a. QA 5.2 (SAD Table 3.8) → what the harness measures (AC4)
| Scenario part | Table 3.8 (M1 scenario / Figure 9 answer) | What P3-05 measures |
|---|---|---|
| **Source** | Many citizens reporting in a sudden storm; many app copies on the same path | k6 VUs (50 pre-allocated, up to 150) all run Figure 9's client path: `upload-urls` → presigned `PUT` → `POST /tickets`. One seed citizen (Sara) is used for all (one token; per-IP gateway limits respected: 2 gateway requests/report ≈ 10 r/s < 30 r/s) |
| **Stimulus** | 300 reports per minute (~5 per second, steps 19–29 per report) | `constant-arrival-rate` `SPIKE_RATE`=300/min; `dropped_iterations` 0 (the rate was really delivered); `intake_202` = 601 in 2 m |
| **Artifact** | Ingestion queue (Redis Streams `civic.intake`) and the civic schema, written only by the `civic.intake` consumer | Verifier reads `civic:receipt:*` (Redis), `XPENDING civic.intake civic-workers`, `XLEN civic.intake.dlq`, and `civic.tickets` (PostgreSQL) |
| **Environment** | High system load; API writes only Redis; worker drains at its own pace, PostgreSQL never sees the full spike | Load + faults: worker `SIGKILL` and restart, PostgreSQL `pause`/`unpause`. Queued → final latency shows the backlog (fault run p95 19.5 s, max 70.6 s; no-fault max 0.1 s). **Gap found:** the API does wait on PostgreSQL on a category-cache miss (§6 #1) |
| **Response** | Report goes to the async queue; immediate receipt (202 + `receipt_id`) | `intake_202` counter, `intake_latency` p95 < 500 ms threshold (measured p95 15.6 ms); idempotent replay returns the same `receipt_id` (`idem_replay_ok` = 1.0, 13 replays) |
| **Response measure** | 0 lost reports (100 % saved); 99.9 % API availability; XACK after COMMIT, DLQ + FAILED receipt, idempotency blocks duplicates | (a) `lost = max(0, sent − found)` = 0; (b) `queued_left` 0; (c) `FAILED` 0; (d) every ACCEPTED receipt's ticket has that `intake_receipt_id`, every MERGED ticket exists; (e) no two open same-category tickets ≤ 30 m (ASR-02 under load) = 0; (f) `XPENDING` 0 and DLQ unchanged. Availability = `1 − http_req_failed{name:post_tickets}` with threshold `< 0.001` → 100 % in both dry runs, **78.8 %** when a pause covers a cache expiry |

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| Category validation in `POST /tickets` must not block on PostgreSQL: serve the last known active list when the DB is slow or unreachable, and leave the authoritative check to the worker (it already re-checks `CATEGORY_INACTIVE`, §17 step 3) | SAD Table 3.8 promises "no request waits on the DB"; measured 78.8 % availability with a 65 s PostgreSQL pause (§6 #1) | architecture.md §17 (`GET /categories` cache, `POST /tickets` validation), SAD Table 3.8 wording if the team keeps the current behaviour |
| QA 5.2 harness: the evidence run should include one PostgreSQL pause that straddles a 60 s cache expiry (e.g. `--faults 60,90,100,170` in 5 m), so the finding is measured on purpose, not by chance | Present default (150→170 s) catches an expiry only sometimes | P7-02 task prompt |

## 10. Notes for the next task / reviewer
**For P7-02 (5-minute evidence run):**
```bash
docker compose up -d --build && make smoke          # stack healthy (optional: make reset for a clean DB)
make load-qa52                                       # 300/min, 5m, faults +60/+90/+150/+170 s
make load-qa52 ARGS="--no-faults"                    # baseline
# no make (Git Bash): bash tests/load/run-qa52.sh [same args]
```
- **Env knobs:**
  - `SPIKE_RATE` / `--rate` (300)
  - `DURATION` / `--duration` (5m, max ≈ 12 min)
  - `FAULT_KILL_AT` / `FAULT_START_AT` / `FAULT_PAUSE_AT` / `FAULT_UNPAUSE_AT` or `--faults K,S,P,U` (60,90,150,170; each must be < duration)
  - `--no-faults`
  - `BASE_URL` (`http://localhost:8080`)
  - `SEED_USER_PASSWORD` (`CityPulse-dev-2026`), `SEED_PHONE` (Sara)
  - `POST_TIMEOUT` (30s)
  - `DRAIN_TIMEOUT_S` (600)
  - `SKIP_SMOKE=1`
- **Reading the verdict:** `QA 5.2: PASS|FAIL — sent final lost extra failed queued_left dup_tickets step_failed availability drain_s`. PASS needs:
  - k6 thresholds green (availability ≥ 99.9 % for `post_tickets`, `upload_urls` and `put_media`; p95 < 500 ms; replays ok)
  - `lost` = `failed` = `queued_left` = `dup_tickets` = 0
  - no pending entries and DLQ unchanged

  `extra` > 0 is not a failure: the client timed out after the API queued the report (README § "Why `extra` is not a failure").
- **Outputs** go to `tests/load/out/`: `*-run.txt` (everything), `*-k6.txt`, `*-verify.txt` and `*-summary.json`. Copy the curated ones into the evidence folder.
- **Measured drain times** (last receipt final − k6 end), final code:
  - With faults: **−0.6 s**.
  - Without faults: **−0.6 s**.

  Earlier builds of the script measured −1.2 s (faults) and +0.1 s (no faults). Negative means the worker had caught up before k6 stopped; the Docker VM clock may differ from the host by about 1 s.

  The backlog shows in queued → final instead: p95 19.5 s and max 70.6 s with faults, against max 0.1 s without.
- **Bottlenecks seen:**
  - **No gateway 429s:** `intake_non_202` and `step_failed` were 0 in both dry runs.
  - **Worker has headroom at 300/min:** with no faults, p99 queued → final was 0.1 s, and with faults it caught up before k6 ended.
  - **PostgreSQL** is only a bottleneck through §6 #1.
  - **Worker CPU** was not measured. A single `docker stats` sample at +25 s of the long-pause run missed the worker while it was restarting. The same sample showed civic 15 %, redis 9 % and gateway 1.3 %. P7-02 should sample `docker stats` during the run.
- **Edge suite (R6):**
  - **Edge distances:** every requested distance is asserted to be within 1 cm of PostGIS `ST_Distance` (spheroid, the same measure `ST_DWithin` uses). The 29.9 m and 30.1 m cases sit 10 cm from the edge, so no case falls within 1 cm of it and no special spheroid note is needed.
  - **Mutation checks**, done locally and reverted, never committed:
    1. Worker `keys = []` (no advisory locks): 9 of the 9 concurrency tests went red (test_3 ×6, test_4 ×2, test_5 concurrent).
    2. `lock_cells` returning only the point's own cell: both geohash border and corner tests went red.

    So the suite detects both a lost lock and a too-small lock block.
  - Uses only P3-02's public API (`handle_intake`, `IntakeDeps`, `build_intake_consumer`) plus its own fakes: a present-media inspector, a recording notifier, and a receipt store that fails once after the commit.
- **Git:** two commits, `test(load)` and `test(civic)`, plus this report commit. The runner is stored as 100755 with LF; I checked the committed blobs and they hold 0 CR bytes. The branch has no upstream, so a bare `git push` cannot reach `dev`. Push it with `git push -u origin feat/P3-05-civic-qa52-tests`.
