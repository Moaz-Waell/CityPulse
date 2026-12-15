# QA 5.5 results: a new department while citizens keep reporting (P7-03)

**Result: both automated console runs PASS on every system-side measure.** In each run a new department, category, crew and member went live during 300 reports/min with **0 container restarts**, **100 % intake availability, 0 lost**, and the citizen saw the new category **48 s and 23 s** after the manager first saw it (limit 60 s + 2 s). The **human operator time is NOT MEASURED**: no person did the exercise (scope change approved by the architect, 15 Dec 2026). The console steps were done by Playwright, not by a person.

> Every run here is automated. "Automated run 1/2" = an **automated console run (Playwright)**: a browser driven through the Playwright MCP server clicked through the real web console. The "Rehearsal" is the observer acting through the API (`--api-mode`) and is not evidence. None of these numbers stands for a human operator.

## 1. Run header

| | |
|---|---|
| Date (UTC) | 2026-12-15, 09:31–10:18 |
| Commits | Rehearsal `9e884d9` + uncommitted P7-03 scripts; Automated run 1 `c8ea7d5` + uncommitted `--auto-go` change; Automated run 2 `a68174f` (clean). Each JSON records its own |
| Laptop | Demo laptop: Intel i9-11950H, 32 GB RAM, Windows 11 |
| Docker | Engine 29.10.1, Compose 5.8.1, limits 4 CPU / 7.8 GiB |
| Stack | `docker compose up` defaults (local providers, `STORAGE_PUBLIC_ENDPOINT=http://localhost:9000`), one worker. Seed password: the public local default exported in the shell for these runs, because the agent cannot read the private value in `.env` (see the P7-03 report §1) |
| Tools | k6 2.4.0, GNU Make 4.4.1, Git Bash, Playwright MCP (Chromium) |
| Before every run | `printf 'reset\n' \| make reset`, `make smoke`, then Mona signed in to the console in the Playwright browser (before the run, not timed) |
| Rehearsal | `make qa55 ARGS="--api-mode"` |
| Automated runs (× 2) | `make qa55 ARGS="--auto-go"` |
| Load in every run | `run-qa52.sh --rate 300 --duration 10m --no-faults --timeseries --evidence` (started by `make qa55`; evidence in [`load/`](load/)) |

Three runs were started, all three passed, and all three are reported. No `docker compose` command was run during any run.

## 2. The scenario (SAD Table 6.1, ADR-009)

| Part | QA 5.5 | In this test |
|---|---|---|
| Source | City management | The manager role (Mona). Automated runs: Playwright in the web console. Rehearsal: the observer script |
| Stimulus | Add a new municipal department during normal operation | Department **Park Maintenance** (`PARK_MAINT`), category **Damaged playground equipment** (`PLAYGROUND_DAMAGE`, SLA 72 h), crew **Park Maintenance Crew 1** (Downtown), member **Tarek Parks Worker**, then triage and assign a report in the new category |
| Artifact | `departments` + `categories` tables, Admin & Analytics controller, 60 s category cache (D5-2), web console config screens | The running stack, unchanged images |
| Environment | Normal operation | 300 citizen reports/min (QA 5.2 load, k6) for 10 min, the change starting at +60 s |
| Response | The new department is usable without code change, build or restart | The observer polls as Mona and as citizen Nour every 1 s, reports in the new category as Nour, waits for the assignment, and snapshots every container every 30 s |
| Response measure | **< 2 h, zero downtime** | Operator time (not measured: no person); category visible to the citizen ≤ 60 s (+ 2 s polling); report `ACCEPTED`; 0 restarts; availability ≥ 99.9 %, 0 lost; intake p95 before / during / after |

## 3. Method

1. `printf 'reset\n' | make reset && make smoke`; Mona signs in to the console in the Playwright browser.
2. `make qa55 ARGS="--auto-go"` checks smoke and that `civic` and `worker` sign URLs for `http://localhost:9000`. It starts `tests/qa55/observer.py`, which signs in as Mona and Nour and takes the first container snapshot, then starts the QA 5.2 load.
3. The observer counts down 60 s from the k6 start and fires **GO** (`--auto-go`). From GO, the agent drove the console through Playwright: Admin → Departments → New department; Categories → New category; Crews → New crew; Members → Find a worker "Tarek" → Add worker. When the report appeared: Triage → filter the category → open ticket → Triage → Save triage → Assign crew → Park Maintenance Crew 1 → Assign.
4. The observer timestamps the first poll that shows each object (department, category, crew and member as Mona; the category in `GET /categories` as Nour, polled from GO so the 60 s cache entry stays live). It sends one report in the new category as Nour, then waits for `GET /tickets/{id}` to show the new crew.
5. After the load, it takes the final snapshot and computes intake p95 for the "before" (k6 start → GO), "during" (GO → member added) and "after" (member added → end of load) windows from k6's per-request file.
6. Pass: category visible to the citizen ≤ 62 s after the manager first sees it; report `ACCEPTED`; no container with a changed `RestartCount` or `StartedAt`; QA 5.2 availability ≥ 99.9 % and `lost = 0`. "Member added < 2 h after GO" is also computed, but for automated runs it is a script time, not the human measure.

## 4. Results

| Measure | Target | Rehearsal (API, not evidence) | Automated run 1 (Playwright) | Automated run 2 (Playwright) | Pass |
|---|---|---|---|---|---|
| **Human operator time** (GO → member added) | < 2 h | — | **NOT MEASURED** | **NOT MEASURED** | — |
| Script/console steps total (GO → member added) | (context only) | 21 s | 31 s | 30 s | — |
| Department → visible to citizen (via its category) | — | 55 s | 54 s | 25 s | — |
| **Category → visible to citizen** | ≤ 60 s (+ 2 s) | 50 s | **48 s** | **23 s** | ✅ |
| **Report in the new category** | `ACCEPTED` | `ACCEPTED` (0.27 s) | **`ACCEPTED`** (0.26 s) | **`ACCEPTED`** (0.26 s) | ✅ |
| Report assigned to the new crew (from GO) | done | 68.1 s | 92.4 s | 59.3 s | ✅ |
| **Containers restarted or re-created** (14 containers) | 0 | 0 | **0** | **0** | ✅ |
| **Intake availability / lost** (QA 5.2, 3,001 reports) | ≥ 99.9 % / 0 | 100 % / 0 | **100 % / 0** | **100 % / 0** | ✅ |
| **Intake p95 before / during / after** | < 500 ms | 8.7 / 8.1 / 7.9 ms | **7.7 / 8.1 / 7.9 ms** | **8.5 / 9.7 / 8.1 ms** | ✅ |
| Intake max before / during / after | — | 41.7 / 12.2 / 33.4 ms | 14.3 / 12.2 / 23.0 ms | 15.4 / 18.4 / 343.9 ms | — |
| Gateway `429` seen by the observer | 0 | 0 | 0 | 0 | ✅ |

Verdict lines as printed:

```text
QA 5.5 (rehearsal, --api-mode): PASS — human_total=21s dept→citizen_visible=55s category→citizen_visible=50s report=ACCEPTED assign=done restarts=0 availability=100% lost=0 intake_p95_before/during/after=8.7ms/8.1ms/7.9ms
QA 5.5 (automated console run (Playwright)): PASS — steps_total=31s dept→citizen_visible=54s category→citizen_visible=48s report=ACCEPTED assign=done restarts=0 availability=100% lost=0 intake_p95_before/during/after=7.7ms/8.1ms/7.9ms
QA 5.5 (automated console run (Playwright)): PASS — steps_total=30s dept→citizen_visible=25s category→citizen_visible=23s report=ACCEPTED assign=done restarts=0 availability=100% lost=0 intake_p95_before/during/after=8.5ms/9.7ms/8.1ms
```

The rehearsal's line says `human_total` because it ran before the `--auto-go` change, when only human runs were expected. In that run it is the API script's time, not a person's. The automated runs print `steps_total`; only a run with a person prints `human_total`.

Raw data: [`qa55-20261215T093140Z.json`](qa55-20261215T093140Z.json) (rehearsal), [`qa55-20261215T095626Z.json`](qa55-20261215T095626Z.json) (automated run 1), [`qa55-20261215T100802Z.json`](qa55-20261215T100802Z.json) (automated run 2). The QA 5.2 load of each run is in [`load/`](load/) and [`load/runs.md`](load/runs.md).

## 5. Graphs

Drawn by `uv run --with matplotlib python tests/qa55/plot_qa55.py` from the files above.

| File | Caption |
|---|---|
| [`graphs/qa55-timeline-automatedrun1.png`](graphs/qa55-timeline-automatedrun1.png) | Automated run 1 (Playwright): steps from GO with the 60 s cache window from the category's creation, over intake throughput and latency of the same 10-minute load |
| [`graphs/qa55-timeline-automatedrun2.png`](graphs/qa55-timeline-automatedrun2.png) | Automated run 2 (Playwright): the same |
| [`graphs/qa55-timeline-rehearsal.png`](graphs/qa55-timeline-rehearsal.png) | Rehearsal (`--api-mode`, not evidence) |
| [`graphs/qa55-restarts.png`](graphs/qa55-restarts.png) | All 14 containers, `RestartCount` before → after and `StartedAt` unchanged, per run |

## 6. Interpretation

- **Defer binding works as designed (ADR-009, SAD tactic 10).** A department, a category and a crew are rows, so the change needed no code, build, deployment or restart. `docker inspect` shows the same `RestartCount` and `StartedAt` for all 14 containers before and after, including the worker. Intake throughput and p95 stay flat across GO (graphs), so the config writes did not disturb the 300 reports/min.
- **The 60 s category cache (D5-2) is the sensitivity point.** The manager sees a new category at once (`include_inactive=true` reads PostgreSQL). A citizen sees it when the cached list expires: 50 s, 48 s and 23 s here, which is the time left on the cache entry when the category was created. The bound is 60 s; nothing was tuned (CLAUDE.md §17).
- **The report in the new category was usable straight away:** `ACCEPTED` in 0.26 s while k6 sent 5 reports/s. Assignment to the new crew worked from the console in every run.
- **One slow request:** automated run 2 has one "after" intake request at 343.9 ms (max). The p95 stayed at 8.1 ms and every request got `202`. It is below the 500 ms QA 5.2 target and not linked to the config change (it came after the member was added).
- **Rehearsal vs evidence.** The rehearsal (API) and the automated runs (console) show the same system behaviour. The console path adds the real web screens (forms, dialogs, the worker picker, triage queue filter) to what is proven.

### Limits and threats to validity

- **No human operator.** The < 2 h target is about a person learning and using the screens; script times of 30–31 s say nothing about that. It is not measured.
- The agent that drove the console knew the system and the exact labels (it mapped the dialogs before the runs, without saving anything).
- One laptop runs the stack, k6, the observer and the browser; the console shares the gateway's per-IP limits with k6 (no `429` was seen).
- Two automated runs, not three (§22.2 repeat rule): the architect's scope change asked for two.
- The seed password for these runs was the public local default, not the team's private value (local stack only, restored afterwards with a plain `make reset`).

## 7. For the M3 PDF

| Scenario | Method | Stimulus | Measure | Target | Result | Pass |
|---|---|---|---|---|---|---|
| QA 5.5 Modifiability | Automated console run (Playwright) × 2 during QA 5.2 load; observer polls API, `docker inspect` every 30 s | New department + category + crew + member during 300 reports/min | Category visible to citizen | ≤ 60 s | 48 s, 23 s | ✅ |
| | | | Container restarts | 0 | 0, 0 (14 containers) | ✅ |
| | | | Intake availability / lost | ≥ 99.9 % / 0 | 100 % / 0, 100 % / 0 | ✅ |
| | | | Intake p95 before / during / after | < 500 ms | 7.7/8.1/7.9 ms; 8.5/9.7/8.1 ms | ✅ |
| | | | Report in new category | `ACCEPTED` | `ACCEPTED` ×2 | ✅ |
| | | | Human operator time | < 2 h | **NOT MEASURED** (no person) | — |

Graphs: `qa55-timeline-automatedrun1.png`, `qa55-timeline-automatedrun2.png`, `qa55-restarts.png`. Quote the automated runs; never the rehearsal; always say "automated console run (Playwright)".

## 8. For M4 (ATAM)

| Number | Value | Unit |
|---|---|---|
| Time-to-visible (category → citizen), S5 | 48, 23 (rehearsal 50) | s |
| Container restarts during the change | 0, 0 | count |
| Intake availability during the change | 100, 100 | % |
| Intake p95 before / during / after GO | 7.7/8.1/7.9 and 8.5/9.7/8.1 | ms |
| Console steps total (automated, not human) | 31, 30 | s |
| **Open item: human operator total minutes (S5)** | **not measured** — run `make qa55` with a person in the manager role (stopwatch, Enter at GO) | min |
