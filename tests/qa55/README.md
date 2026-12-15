# QA 5.5 — timed modifiability under load (P7-03)

A person in the manager role adds **Park Maintenance** (department, category, crew, member) in the web console while QA 5.2 load runs at 300 reports/min. The scripts here time it and prove that no container restarted. Contract: `docs/project/architecture.md` §22.5; evidence: `docs/m3/qa/qa55/`.

| File | What it does |
|---|---|
| `run_qa55.sh` | `make qa55`: smoke + signing-endpoint check, starts the observer, then the load (`tests/load/run-qa52.sh --rate 300 --duration 10m --no-faults --timeseries --evidence`, evidence redirected to `docs/m3/qa/qa55/load/` with `QA52_EVIDENCE_DIR`), prints the verdict |
| `observer.py` | Signs in as Mona and Nour before k6; snapshots every container (`RestartCount`, `StartedAt`, health) at start, every 30 s and at the end; 60 s countdown from the k6 start, GO on Enter; polls the new objects every 1 s; sends one report in the new category as Nour; waits for the operator's assignment; writes `qa55-<stamp>.json` |
| `plot_qa55.py` | Graphs from the committed JSON + series CSV: `qa55-timeline-<run>.png`, `qa55-restarts.png` |

## Run

```bash
printf 'reset\n' | make reset && make smoke
make qa55 ARGS="--api-mode"     # rehearsal: the script is the manager; never evidence
make qa55 ARGS="--auto-go"      # automated console run: GO at the end of the countdown, a
                                #   Playwright-driven browser does the console steps (no person)
printf 'reset\n' | make reset && make smoke
make qa55                       # human run: press Enter when the operator's stopwatch starts
uv run --with matplotlib python tests/qa55/plot_qa55.py
```

- The stack must sign URLs for `http://localhost:9000` (the default); the runner refuses otherwise.
- `--auto-go` runs are labelled "automated console run (Playwright)" in the JSON, the verdict (`steps_total`, never `human_total`) and the graphs ("Automated run n"). Only a run with a person measures the human operator time.
- Nobody runs a `docker compose` command until the verdict line is printed.
- `make qa55` refuses a demo stack (`require-local-stack`, P7-08) and passes the private `SEED_USER_PASSWORD` from `.env`.
- Times in the JSON are epoch milliseconds or seconds from GO. Nothing written holds a token, a phone number, a presigned URL or a container id; every gateway `429` is recorded with its back-off.

## Verdict

`QA 5.5: PASS — human_total=… dept→citizen_visible=… category→citizen_visible=… report=ACCEPTED assign=done restarts=0 availability=100% lost=0 intake_p95_before/during/after=…`

PASS needs: member added < 2 h after GO; category visible to the citizen ≤ 62 s after the manager first sees it (60 s cache, D5-2, + 1 s polls); the report `ACCEPTED`; no container with a new `RestartCount` or `StartedAt`; QA 5.2 availability ≥ 99.9 % with `lost=0`. "During" = GO → member added (or the end of the load); "after" = member added → end of the load, `n/a` when the exercise outlasted the load.
