# Load tests

| Script | Scenario | Owner |
|---|---|---|
| `qa-5-2-civic-spike.js` + `run-qa52.sh` + `verify_qa52.py` | **QA 5.2**: storm, 300 civic reports/min, 0 lost, 99.9 % intake availability (SAD Table 3.8, Figure 9) | P3-05 (harness), P7-02 (evidence run) |
| `qa-5-1-sos.js` + `qa51_console.py` + `verify_qa51.py` + `run-qa51.sh` + `plot_qa51.py` | **QA 5.1**: 2 SOS/s, receipt p95 < 500 ms, `alert.new` on two consoles p95 < 1 s, 0 missing (SAD Table 3.7, Figure 8) | P7-01 |
| `analytics_probe.py` | Latency of the three analytics endpoints (M4) | P7-01 |

## QA 5.2 in one command

Stack up and healthy first (`docker compose up -d --build && make smoke`), then:

```bash
# 5-minute evidence run, default faults at +60/+90/+150/+170 s (P7-02)
make load-qa52

# 2-minute dry run: the faults must fit inside the run, so use the short timeline
make load-qa52 ARGS="--rate 300 --duration 2m --faults 20,40,70,90"
make load-qa52 ARGS="--rate 300 --duration 2m --no-faults"
```

No `make` (Git Bash on Windows)? Run the script directly with the same arguments:
`bash tests/load/run-qa52.sh --rate 300 --duration 2m --faults 20,40,70,90`.

What one run does:

1. Checks `k6 version` and `make smoke` (`infra/scripts/smoke.sh`); `SKIP_SMOKE=1` skips it.
2. Reads `XLEN civic.intake.dlq` (the baseline for check (f)) through the verifier in `MODE=baseline`.
3. Starts k6 in the background. Each iteration is one report: `POST /media/upload-urls`, `PUT` the
   fixture **straight to MinIO** with exactly the returned headers, `POST /tickets` with a fresh
   `Idempotency-Key`. That is 2 gateway requests per report (≈ 10 r/s at 300/min, under the
   gateway's 30 r/s per-IP limit). Points: 80 % random inside the 4 seeded Cairo zones, 20 %
   within 15 m of 10 fixed hot spots, so merges happen. Random active category per report.
4. Fault injection, in seconds after k6 starts: `SIGKILL` the worker, start it again
   (`docker compose up -d --no-deps worker`), `pause` PostgreSQL, `unpause` it.
5. Waits for k6, then runs `verify_qa52.py` inside the worker container (read-only).
6. Prints one verdict line and exits non-zero if k6's thresholds or the verifier failed.

Options and env knobs:

| Flag / env | Default | Meaning |
|---|---|---|
| `--rate N` / `SPIKE_RATE` | 300 | Reports per minute (`constant-arrival-rate`, 50–150 VUs) |
| `--duration D` / `DURATION` | `5m` | Run length (`90s`, `2m`, `1m30s`). Must fit in one 15-min access token (k6 refuses longer runs, see below) |
| `--faults K,S,P,U` / `FAULT_KILL_AT`, `FAULT_START_AT`, `FAULT_PAUSE_AT`, `FAULT_UNPAUSE_AT` | `60,90,150,170` | Fault times. The script **refuses to start** if any is ≥ the duration |
| `--no-faults` | — | Same run without fault injection |
| `--timeseries` | off | Keep k6's per-request output and aggregate it to 5 s buckets (see "Evidence") |
| `--evidence` | off | Copy the verdict and the numbers behind it to `docs/m3/qa/qa52/`, for a failed run too |
| `CP_LAPTOP` | — | Optional laptop name in the evidence header |
| `QA52_EVIDENCE_DIR` | `docs/m3/qa/qa52` | Another evidence folder, e.g. for a trial run |
| `BASE_URL` | `http://localhost:8080` | Gateway |
| `SEED_USER_PASSWORD` | `CityPulse-dev-2026` | Password of Sara, the VERIFIED seed citizen (`SEED_PHONE` overrides her login; default in the k6 script, from `infra/seed/seed_manifest.json`) |
| `POST_TIMEOUT` | `30s` | Client timeout of `POST /tickets` |
| `DRAIN_TIMEOUT_S` | 600 | How long the verifier waits for `QUEUED` receipts to finish |

## Reading the result

```
QA 5.2: PASS — sent=601 final=601 lost=0 extra=0 failed=0 queued_left=0 dup_tickets=0 availability=100% drain_s=-1.2
```

| Field | Meaning | Pass if |
|---|---|---|
| `sent` | `intake_202`: first-time `POST /tickets` that returned 202. Idempotency replays are **not** counted (they return the same receipt) | — |
| `final` | Receipts of the run that reached `ACCEPTED`, `MERGED` or `FAILED` | = found |
| `lost` | `max(0, sent − receipts found)`: a 202 whose receipt does not exist | **0** |
| `extra` | `max(0, found − sent)`: receipts k6 never counted (see below) | informational |
| `failed` | Receipts `FAILED` (any `failure_code`). `on_dead` already turns committed work into ACCEPTED/MERGED, so every FAILED one is a real failure | **0** |
| `queued_left` | Receipts still `QUEUED` after the drain wait | **0** |
| `dup_tickets` | Pairs of open tickets, same category, ≤ 30 m apart, at least one created in the run (ASR-02 under load) | **0** |
| `availability` | `1 − http_req_failed{name:post_tickets}` from k6 | ≥ 99.9 % (threshold) |
| `step_failed` | Iterations that stopped at `upload-urls` or the storage `PUT` (no report sent) | 0 expected (thresholds above) |
| `drain_s` | Last receipt's `updated_at` − the moment k6 stopped. Negative = the worker had caught up before k6 ended | informational |

The verifier also checks that every `ACCEPTED` receipt's ticket has `intake_receipt_id` = that
receipt, every `MERGED` receipt's ticket exists, `XPENDING civic.intake civic-workers` = 0 and the
DLQ length did not change. It prints the queued → final time (median, p95, p99, max): with faults
this shows the backlog the outage built up.

k6 thresholds (the run fails if one breaks): `http_req_failed{name:post_tickets} < 0.001`,
`intake_latency p(95) < 500 ms`, `idem_replay_ok > 0.999` (every 50th report is re-sent with the
same key and body and must get the same `receipt_id`), and the same 99.9 % for the two steps before
the report (`http_req_failed{name:upload_urls}`, `http_req_failed{name:put_media}`): a failed
upload means no report was sent, so it would not show in `sent` or `lost`. Their count is the
verdict's `step_failed`.

### Why `extra` is not a failure

During a fault a `POST /tickets` can time out **on the client** after the API already ran the
atomic Lua step (idempotency claim + `QUEUED` receipt + `XADD`). k6 then counts it as a failed
request, not a 202, but the report is in the stream and gets processed. Such a report has an
unknown outcome for the client (the app would retry with the same `Idempotency-Key` and get the
same receipt). So the verifier only fails when receipts are **missing** (`lost`); surplus
receipts are shown as `extra`. They still count against availability through `http_req_failed`.

## Output

Everything goes to `tests/load/out/` (gitignored): `qa52-<UTC stamp>-<faults|nofaults>-run.txt`
(whole run incl. fault timeline), `-k6.txt`, `-verify.txt`, `-summary.json`. The k6 log is passed
through a redactor (bearer tokens, `X-Amz-*` values, URLs with a query string, Egyptian phone
numbers), and the summary JSON is a curated object, never k6's raw data (which would hold the
token from `setup()`). `--evidence` copies what the report needs.

## Evidence (P7-02)

The official runs, each from a fresh stack (`printf 'reset\n' | make reset`, then `make smoke` once
every container is healthy) with nothing else running on the laptop:

```bash
make load-qa52 ARGS="--rate 300 --duration 5m --no-faults --timeseries --evidence"                # baseline
make load-qa52 ARGS="--rate 300 --duration 5m --faults 60,90,100,170 --timeseries --evidence"     # x 3
uv run --with matplotlib python tests/load/plot_qa52.py                                           # graphs
```

| File | Content |
|---|---|
| `out/qa52-<stamp>-<mode>-series.csv.gz` | k6's per-request output (gitignored). Its `url` and `error` tags are switched off, so no presigned URL is in it |
| `docs/m3/qa/qa52/qa52-<stamp>-<mode>.json` | Run header (commit, k6, Docker, fault plan), k6 summary, verifier numbers, verdict |
| `…-series.csv` | Per 5 s since k6 started, by the time the report was sent: `posts_sent`, `intake_202`, `intake_non_202`, `intake_p50_ms`, `intake_p95_ms`, `intake_max_ms`, `upload_failed` |
| `…-events.csv` | When k6 and each fault command really started and ended |
| `runs.md` | One row per run, failed ones included |
| `graphs/*.png` | Throughput and latency per run, queued → final quantiles, all runs side by side |

`qa52_series.py` writes these files (standard library only). Without `--evidence`, `--timeseries`
puts the two CSV files into `out/`. The graphs use the committed files only. The verifier prints
quantiles of the queued → final time, not one time per receipt, so that graph is a quantile bar chart.

## Token lifetime

`setup()` logs Sara in once and every VU uses that access token (15 min). Refresh tokens are
single-use and rotated; presenting one twice revokes all sessions (D6-2). k6 VUs share no mutable
state, so many VUs cannot refresh one token pair, and per-VU logins would hit the gateway's login
limit (10/min per IP). `setup()` therefore refuses a `DURATION` that does not fit in one token
(about 12 min). The per-VU refresh code stays as a guard and never fires in a valid run.

## Windows notes

- Install k6: `winget install k6 --source winget` (installs to `C:\Program Files\k6`; open a new
  terminal, or `export PATH="/c/Program Files/k6:$PATH"` in Git Bash).
- Run the scripts from **Git Bash** (they are `bash`, LF line endings via `.gitattributes`).
- The Docker Desktop VM clock can lag the host by a second or two; the runner pads the receipt
  window by 5 s on each side. Only Sara's receipts are counted, so the padding cannot pick up
  other users' reports.

## QA 5.1 in one command

Stack up and healthy, laptop quiet, then:

```bash
make load-qa51 ARGS="--mode normal"   # R1: 2 SOS/s for 3 min, 20 citizens (about 6 min in total)
make load-qa51 ARGS="--mode busy"     # R2: the same during a 5-minute civic spike (about 8 min)
make probe-analytics                  # 30 requests to each analytics endpoint
uv run --with matplotlib python tests/load/plot_qa51.py
```

What one run does:

1. `python -m identity.cli load-citizens` upserts the load citizens (fixed ids, `UNVERIFIED`). It
   refuses any `APP_ENV` other than `local` or `test`; `make reset` removes the users.
2. `qa51_console.py` opens the console channel for two dispatchers and records when each
   `alert.new` arrives. It reconnects as a console must (CLAUDE.md §5) and records every reconnect.
3. k6 logs the citizens in, one every 6.5 s (gateway limit 10/min), and cancels any active alert
   left from an earlier run.
4. In `busy` mode `run-qa52.sh --rate 300 --duration 5m --no-faults` starts now; the SOS load
   follows about 30 s into the spike.
5. Every SOS: `POST /sos` with a fresh `Idempotency-Key`, 2 s later `POST /{id}/cancel`. One VU owns
   one citizen, so a citizen never has two active alerts.
6. `verify_qa51.py` joins both records on `emergency_id`, writes
   `docs/m3/qa/qa51/qa51-<stamp>-<R1|R2>.json`, rebuilds `runs.md` and prints the verdict.

Flags: `--mode`, `--rate` (2 per second), `--duration` (`3m`), `--citizens` (20). Env: `CYCLE_S` (2),
`SKIP_SMOKE=1`, `SEED_USER_PASSWORD`, `BASE_URL`, `CIVIC_DURATION` (`5m`), and `QA51_EVIDENCE_DIR` to
keep a trial run out of `docs/`.

```
QA 5.1: PASS — run=R1 sos=360 created=360 receipt_p95=16.0ms alert_p95=15.9ms missing=0 non201=0 reattach=0 reconnects=0
```

| Field | Meaning | Pass if |
|---|---|---|
| `receipt_p95` | `POST /sos` sent → answer received (k6 `http_req_duration`) | **< 500 ms** |
| `alert_p95` | SOS sent → `alert.new` on the console; the slower console is shown | **< 1000 ms** on each |
| `missing` | `201`s not seen within 5 s, summed over both consoles | **0** |
| `non201` | Answers other than `201` and `200` | **0** |
| `reattach` | `200`: the citizen still had an active alert. Documented answer; if it appears after a cancel, lengthen `CYCLE_S` | informational |
| `reconnects` | Console connections opened again | informational |

A k6 or listener that did not end normally also fails the run. k6 and the listener share one wall
clock (same host).
