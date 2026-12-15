# QA 5.2 results: 300 civic reports per minute with faults (P7-02)

**Result: 3 of 3 official runs and the baseline PASS.** 6,004 reports were accepted in the four runs, none was lost and every `POST /tickets` got `202`.

## 1. Run header

| | |
|---|---|
| Date (UTC) | 2026-12-14, 14:05–14:28 |
| Commit | `a1fbcbb` for every JSON and CSV file directly in this folder (no uncommitted code change in any run). The graphs were redrawn from these files later; only their labels changed |
| Laptop | Backup demo laptop: Intel i7-1265U, 32 GB RAM, Windows 11 Pro |
| Docker | Engine 29.10.1, Compose 5.8.1, limits 4 CPU / 7.8 GiB |
| Stack | `docker compose up` defaults (local providers), one worker |
| Tools | k6 2.4.0, GNU Make 4.4.1, Git Bash |
| Before every run | `printf 'reset\n' \| make reset`, wait until every container is healthy, `make smoke` |
| Baseline | `make load-qa52 ARGS="--rate 300 --duration 5m --no-faults --timeseries --evidence"` |
| Official runs (× 3) | `make load-qa52 ARGS="--rate 300 --duration 5m --faults 60,90,100,170 --timeseries --evidence"` |

Four evidence runs were started and all four are reported here and in [`runs.md`](runs.md).

## 2. The scenario (SAD Table 3.8)

| Part | QA 5.2 | In this test |
|---|---|---|
| Source | Many citizens reporting in a sudden storm | k6, 50–150 virtual users, all signed in as the seeded citizen Sara |
| Stimulus | 300 reports per minute | 5 reports/s for 5 min: upload URL, photo `PUT` to storage, `POST /tickets` |
| Artifact | Ingestion queue and database | Stream `civic.intake`, the worker's consumer, schema `civic` |
| Environment | High system load | The load plus a killed worker and a paused PostgreSQL |
| Response | Reports go to an async queue, immediate receipt | `202` + `receipt_id` |
| Response measure | 0 lost reports, 99.9 % API availability | `lost` = 0, availability ≥ 99.9 %; also k6 p95 < 500 ms |

## 3. Method

- **Load.** Constant arrival rate, so a slow answer does not lower the load. 80 % of the points are random inside the four seeded Cairo zones, 20 % lie within 15 m of 10 fixed hot spots, so the 30 m duplicate check has work to do.
- **Idempotency.** Every 50th report is sent a second time with the same key and body and must return the same `receipt_id` (31 of 31 in every run).
- **Faults**, in seconds after k6 starts: 60 `SIGKILL` the worker, 90 start it again, 100 pause PostgreSQL, 170 unpause it. The category cache lives 60 s, so a 70 s pause always contains a cache expiry. That is the hard case: the API wants a fresh category list while the database does not answer.
- **Check.** After the load, `verify_qa52.py` reads every receipt of the run in Redis and its ticket in PostgreSQL (read-only).
- **Series.** 5 s buckets by the time a report was sent. The fault bands use the measured times in `…-events.csv`.

## 4. Results

| Measure | Target | Run 1 | Run 2 | Run 3 | Baseline | Pass |
|---|---|---|---|---|---|---|
| Run (UTC stamp) | | 20261214T141119Z | 20261214T141719Z | 20261214T142319Z | 20261214T140526Z | |
| Reports accepted (`202`) | – | 1501 | 1501 | 1501 | 1501 | – |
| `lost` | 0 | 0 | 0 | 0 | 0 | yes |
| `failed` | 0 | 0 | 0 | 0 | 0 | yes |
| `queued_left` | 0 | 0 | 0 | 0 | 0 | yes |
| `dup_tickets` | 0 | 0 | 0 | 0 | 0 | yes |
| Intake availability | ≥ 99.9 % | 100 % | 100 % | 100 % | 100 % | yes |
| Intake p95 | < 500 ms | 305.3 ms | 305.4 ms | 305.2 ms | 7.3 ms | yes |
| `step_failed` (upload steps) | 0 | 0 | 0 | 0 | 0 | yes |
| Drain: last receipt final − k6 end | – | −0.4 s | −0.4 s | −0.2 s | −0.1 s | – |

**A drain of 0 s or less** means the queue was already empty when the load stopped: the worker finished the last receipt before k6's last requests and its shutdown were over, so there was no backlog left to drain. The value is the time of the last final receipt minus the time k6 ended; it is not a negative duration of work.

More detail (no targets):

| Measure | Run 1 | Run 2 | Run 3 | Baseline |
|---|---|---|---|---|
| Intake p50 / max, whole run | 4.1 / 315.6 ms | 4.0 / 315.8 ms | 4.0 / 325.1 ms | 4.0 / 845.6 ms |
| Intake p95 while the worker was down | 5.5 ms | 5.9 ms | 5.4 ms | – |
| Intake p50 / p95 while PostgreSQL was paused | 304.3 / 308.0 ms | 304.4 / 307.3 ms | 304.1 / 307.6 ms | – |
| Intake p95 outside the pause | 5.9 ms | 6.1 ms | 5.7 ms | 7.3 ms |
| Queued → final p95 / max | 55.4 / 69.5 s | 55.3 / 69.5 s | 55.3 / 69.5 s | 0.0 / 0.2 s |
| Receipts that waited over 5 s | 482 | 488 | 474 | 0 |
| `ACCEPTED` / `MERGED` | 1204 / 297 | 1202 / 299 | 1233 / 268 | 1202 / 299 |

The two window rows come from k6's per-request output, which is not committed; the 5 s series in the repository show the same levels.

## 5. Graphs

| Graph | What it shows |
|---|---|
| [`qa52-throughput-run1.png`](graphs/qa52-throughput-run1.png), [`run2`](graphs/qa52-throughput-run2.png), [`run3`](graphs/qa52-throughput-run3.png), [`baseline`](graphs/qa52-throughput-baseline.png) | Every report sent got a `202`, also in both fault windows |
| [`qa52-latency-run1.png`](graphs/qa52-latency-run1.png), [`run2`](graphs/qa52-latency-run2.png), [`run3`](graphs/qa52-latency-run3.png), [`baseline`](graphs/qa52-latency-baseline.png) | No change while the worker is down; a step to about 305 ms 20 s into the PostgreSQL pause, gone when it ends |
| [`qa52-queue-to-final.png`](graphs/qa52-queue-to-final.png) | With faults the queue holds reports for up to 69.5 s; without faults 0.2 s |
| [`qa52-runs.png`](graphs/qa52-runs.png) | The three official runs and the baseline side by side |

## 6. Interpretation

- **The queue levels the load (ADR-002, ADR-003).** `POST /tickets` writes to Redis only. With the worker down, intake latency stayed at its normal level (p95 under 6 ms) and the reports waited in `civic.intake`. The cost of a fault moves from the citizen's request to the time until the receipt is final.
- **Nothing is lost** because the worker acknowledges an entry (`XACK`) only after the database commit. What the killed worker had not finished stays in the stream.
- **The step to about 305 ms during the pause** is the category lookup, not the report. About 20 s into the pause the 60 s cache expired; from then on each request waited 300 ms for PostgreSQL, gave up and used the last good category list (P3-06, one `category catalog stale` warning in each run). Before that fix, P3-05 measured 78.8 % availability with a similar pause. The step makes the p95 of the whole run 305 ms, because 248 of 1501 requests fall into it.
- **The baseline's slowest request, 845.6 ms,** belongs to one stall of about one second, 77 s into the run. The upload-URL requests, the storage `PUT`s and the report requests were all slow in that second, so it was not the intake code alone. The cause is not proven. Windows logged Bluetooth and Wi-Fi driver events within 10 s of it, so the laptop was not fully idle. The run still passes.

**Limits**

- One laptop runs the load generator, the gateway and every service. The numbers show behaviour, not the capacity of a server.
- One worker, synthetic points, one photo file, and Sara as the only reporter. Per-user limits and many different sessions are not covered.
- **The slow redelivery path was not exercised.** No receipt waited longer than the 70 s pause, so the killed worker held no unfinished entry. `XAUTOCLAIM` takes such an entry over only after 60 s idle plus up to 30 s. P3-05 saw it (70.6 s for a few receipts); F4 shows redelivery on purpose.
- **Merge ratio.** 18–20 % of the reports were `MERGED`. The ratio depends on the random points and on starting from an empty database; on a used database more reports merge into older tickets.
- The queued → final graph shows quantiles, because the verifier keeps no time per receipt.

### Regression run after P7-07 (not official evidence)

P7-07 changed how civic behaves when Redis is down: shorter connect timeout, one background `PING`. One more fault run with the same command checked the new code, from a fresh stack at commit `7950c4d`:

```text
QA 5.2: PASS — sent=1501 final=1501 lost=0 extra=0 failed=0 queued_left=0 dup_tickets=0 step_failed=0 availability=100% drain_s=0.1 (k6 exit 0, verifier exit 0)
```

Intake p95 was 305.5 ms, the same level as the official runs (305.2–305.4 ms). The three official runs stay at `a1fbcbb`. Files: [`regression-P7-07/`](regression-P7-07/runs.md); in its graphs this run is labelled "Run 1".

## 7. For the M3 PDF

| Scenario | Method | Stimulus | Measure | Target | Result | Pass |
|---|---|---|---|---|---|---|
| QA 5.2 Availability | k6 through the gateway, 3 runs, each on a fresh stack | 300 reports/min for 5 min; worker killed for 30 s, PostgreSQL paused for 70 s | Reports lost | 0 | 0 of 4,503 | yes |
| | | | Intake availability | ≥ 99.9 % | 100 % in each run | yes |
| | | | Intake p95 | < 500 ms | 305 ms in each run (baseline 7 ms) | yes |
| | | | Duplicate open tickets within 30 m | 0 | 0 | yes |
| | | | Drain after the load | – | ≤ 0 s (queue empty when the load stopped) | – |

Quote all three runs; they agree within 1 ms on p95. Graphs: `qa52-latency-run1.png` and `qa52-throughput-run1.png` side by side, then `qa52-runs.png`.

## 8. For M4 (ATAM)

| Number | Value | Unit |
|---|---|---|
| S2: lost reports (3 fault runs) | 0 of 4,503 | reports |
| S2: intake availability | 100 | % |
| S2: intake p95 during the PostgreSQL pause / baseline | 307.3–308.0 / 7.3 | ms |
| S2: intake p95 while the worker is down | 5.4–5.9 | ms |
| S2: drain after the load ends | ≤ 0 (queue empty when the load stopped; measured −0.4 to −0.2) | s |
| S2: longest wait of a report in the queue | 69.5 | s |

- **Sensitivity point:** the 300 ms limit of the category read sets the intake latency during a database outage.
- **Trade-off:** intake stays available during a database outage, and the citizen's receipt stays `QUEUED` for as long as the outage lasts.
- **R-08 (stream trimming) was not exercised:** the peak queue length was not recorded. An estimate is 70 s of pause × 5 reports/s = 350 entries, minutes of load against the hours of outage that R-08 describes.
