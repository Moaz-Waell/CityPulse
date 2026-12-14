# QA 5.1 results: SOS receipt and console alert under load (P7-01)

**Result: PASS.** All six runs met every target. With 2 SOS per second the citizen had the receipt in **15.8 ms** (p95, median of three normal runs; target 500 ms) and both dispatcher consoles showed the alert in **16.5 ms** (target 1 s). With 300 civic reports per minute running at the same time the values were **9.9 ms** and **11.2 ms**. All 2165 SOS were answered `201`, and every one reached both consoles.

Per-run table: [`runs.md`](runs.md). Raw data: one JSON per run, one row per SOS. Aggregates: [`runs.csv`](runs.csv).

## 1. Run header

| | |
|---|---|
| Date and time (UTC) | 2026-12-14, 14:19 to 14:58, six runs and the analytics probe back to back |
| Commit | `66a00d6` (branch `feat/P7-01-qa51-demo`) |
| Laptop | Intel Core i9-11950H @ 2.60 GHz, 32 GB RAM, Windows 11 Pro (10.0.26300), nothing else in use |
| Docker Desktop | Engine 29.10.1, limits 4 CPUs / 7.76 GiB |
| Stack | `docker compose up` defaults (development stack: `uvicorn --reload`, fake voice provider), fresh from `printf 'reset\n' \| make reset`, `make smoke` green |
| Commands | 3 × `make load-qa51 ARGS="--mode normal"`, 3 × `make load-qa51 ARGS="--mode busy"`, `make probe-analytics` |
| Tools | k6 v2.4.0, uv 0.13.10, Python 3.15 |

No reset between the runs: the busy runs added about 3300 tickets in total.

## 2. Scenario (SAD Table 3.7)

| Part | Value |
|---|---|
| Source | Citizen reporting an active emergency |
| Stimulus | Submits an SOS: `POST /api/emergency/sos`, body < 10 KB, fresh `Idempotency-Key` |
| Artifact | Emergency Realtime Service: SOS Intake Handler, Realtime Gateway, Dispatcher Feed Hub; Realtime Store (Redis) |
| Environment | R1: normal operation. R2: the same during a civic spike of 300 reports/min |
| Response | The server stores the coordinates and alerts the dispatchers |
| Response measure | Citizen receipt < 500 ms; alert on the dispatcher map < 1.0 s (both as p95) |

## 3. Method

- **Load:** k6 sends 2 SOS per second for 3 minutes (`constant-arrival-rate`) through the gateway. Each is the panic button: `UNCLASSIFIED`, a random point in Downtown.
- **Citizens:** 20 load citizens, all `UNVERIFIED`, made by `python -m identity.cli load-citizens`. Each sends an SOS and cancels it 2 s later, so a citizen has one active alert at a time and about 4 alerts are active at any moment. Alerts left from an earlier run are cancelled before each run.
- **Consoles:** two dispatchers (Dina, Karim) keep `/ws/emergency/console` open through the gateway and note when each `alert.new` arrives.
- **Busy mode:** the QA 5.2 load (300 reports/min for 5 min, no faults) starts first; the SOS load runs from about 33 s to 213 s of that window.
- **Measures:** receipt = k6 `http_req_duration` of the `POST`. Alert = arrival of the frame minus the moment k6 sent the SOS. k6 and the consoles run on the same laptop and read the same wall clock, which resolves about 1 ms. Missing = a `201` that a console did not show within 5 s.

## 4. Results

| Measure | Target | R1 normal (median of 3) | R2 busy (median of 3) | Pass |
|---|---|---|---|---|
| SOS receipt p50 | — | 8.0 ms | 7.3 ms | — |
| **SOS receipt p95** | **< 500 ms** | **15.8 ms** | **9.9 ms** | ✅ |
| SOS receipt p99 | — | 17.9 ms | 12.1 ms | — |
| SOS receipt, slowest of all runs | — | 22.0 ms | 168.6 ms | — |
| **`alert.new` p95, console 1 (Dina)** | **< 1000 ms** | **16.3 ms** | **10.9 ms** | ✅ |
| **`alert.new` p95, console 2 (Karim)** | **< 1000 ms** | **16.5 ms** | **11.2 ms** | ✅ |
| `alert.new` p99, both consoles | — | 18.9 ms | 13.9 ms | — |
| `alert.new`, slowest of all runs | — | 23.8 ms | 170.2 ms | — |
| **Missing alerts** | **0** | **0** of 1083 | **0** of 1082 | ✅ |
| **Answers other than `201`** | **0** | **0** | **0** | ✅ |
| `200` re-attach after a cancel | reported | 0 | 0 | — |
| Console reconnects, failed cancels, SOS k6 could not send | reported | 0 / 0 / 0 | 0 / 0 / 0 | — |
| Civic load during R2 (QA 5.2 verdict) | PASS | — | 3 × PASS: 1501 reports each, 0 lost, 100 % availability | ✅ |

Verdict lines:

```text
QA 5.1: PASS — run=R1 sos=361 created=361 receipt_p95=16.3ms alert_p95=16.5ms missing=0 non201=0 reattach=0 reconnects=0
QA 5.1: PASS — run=R1 sos=361 created=361 receipt_p95=15.7ms alert_p95=16.7ms missing=0 non201=0 reattach=0 reconnects=0
QA 5.1: PASS — run=R1 sos=361 created=361 receipt_p95=15.8ms alert_p95=16.1ms missing=0 non201=0 reattach=0 reconnects=0
QA 5.1: PASS — run=R2 sos=361 created=361 receipt_p95=9.4ms alert_p95=10.9ms missing=0 non201=0 reattach=0 reconnects=0
QA 5.1: PASS — run=R2 sos=361 created=361 receipt_p95=9.9ms alert_p95=11.8ms missing=0 non201=0 reattach=0 reconnects=0
QA 5.1: PASS — run=R2 sos=360 created=360 receipt_p95=10.2ms alert_p95=11.2ms missing=0 non201=0 reattach=0 reconnects=0
```

**Where the time goes** (p50 / p95 in ms, from the service and gateway logs of the same requests):

| Run | Emergency service | At the gateway | At k6 |
|---|---|---|---|
| R1 #1 | 3.4 / 11.6 | 7 / 15 | 8.0 / 16.3 |
| R1 #2 | 3.4 / 11.4 | 7 / 15 | 8.0 / 15.7 |
| R1 #3 | 3.3 / 11.3 | 7 / 15 | 8.0 / 15.8 |
| R2 #1 | 3.0 / 3.7 | 6 / 7 | 7.3 / 9.4 |
| R2 #2 | 3.1 / 4.0 | 6 / 8 | 7.4 / 9.9 |
| R2 #3 | 3.0 / 3.8 | 6 / 8 | 7.3 / 10.2 |

**Analytics probe (M4 #9):** 30 sequential requests each, as the manager, default window, about 3300 tickets in the database.

| Endpoint | p50 | p95 | max |
|---|---|---|---|
| `GET /api/civic/analytics/heatmap` | 12.9 ms | 24.2 ms | 44.8 ms |
| `GET /api/civic/analytics/response-times?group_by=crew` | 8.8 ms | 12.7 ms | 13.2 ms |
| `GET /api/civic/analytics/crew-ratings` | 8.4 ms | 11.8 ms | 14.3 ms |

Raw data: [`analytics-probe-20261214T145757Z.json`](analytics-probe-20261214T145757Z.json).

## 5. Graphs

"Best" and "worst" are the runs with the lowest and highest p99. Time axes are logarithmic, because the targets are more than 30 times the measured p95.

![SOS receipt time, normal and busy](graphs/qa51-receipt-cdf.png)
*`qa51-receipt-cdf.png`: receipt time of the best and worst run of each mode, with the 500 ms target.*

![Alert latency per console](graphs/qa51-alert-cdf.png)
*`qa51-alert-cdf.png`: time from the SOS to `alert.new` on each console, with the 1 s target.*

![Every SOS of the worst busy run](graphs/qa51-busy-timeline.png)
*`qa51-busy-timeline.png`: every SOS of R2 #2, the busy run with the slowest requests; the civic spike is shaded.*

![All six runs](graphs/qa51-runs.png)
*`qa51-runs.png`: p50, p95 and p99 of all six runs, against the targets (top) and zoomed (bottom).*

## 6. Interpretation

**Why the receipt is fast.** The SOS path writes nothing to PostgreSQL and calls no other service. The emergency service checks the token itself, does one Redis transaction (`MULTI … EXEC`: alert, position, archive event, `alert.new`) and answers (ADR-001, ADR-006, ADR-008). Half of the requests spent at most 3.4 ms in the service.

**Why the alert comes at about the same time as the receipt.** That transaction also publishes `alert.new`. Redis hands it to the feed hub, which writes it to every open console. No polling or second step follows, so the alert needs the same 8 to 17 ms as the receipt.

**What R2 shows.** Civic load did not slow SOS. The emergency service runs in its own process, and civic work waits in a stream for the worker (ADR-001, ADR-002).

**R2 was faster than R1, and that is not a benefit of the design.** R1 has a group of slower requests (9 to 16 % took more than 12 ms), and the logs place the extra 7 ms inside the emergency service. Under the civic load this group almost disappears. A likely cause is power saving: an idle CPU or virtual machine needs a moment to wake up, and a busy one is already awake. We did not prove this. The difference of 6 ms is far below the target.

**The slowest requests.** Five SOS in the first 7 s of R2 #2 took 32 to 169 ms. For each of them the service needed about 3 ms and the gateway 6 to 8 ms. The rest passed between k6 and the gateway, on the laptop or in Docker's port forwarding. The cause is not known. They stay in all figures.

**Limits and threats to validity.**

- One laptop and a loopback connection: no mobile network. On 3G the radio adds far more than these numbers. They show the cost of our system, not what a citizen on the street will see.
- "On the map" is measured as the arrival of the frame in a test client. Drawing the pin in the browser is not included.
- Two consoles and about 4 active alerts at a time. SAD open point O-02 mentions 50 alerts and 10 consoles as an example; that load was not tested. 20 citizens took turns.
- Panic SOS only, without audio. The other branches use the same path with a different priority.
- Development stack with auto-reload, 4 CPUs. The built images of the demo stack were not load-tested.
- k6, the consoles and the stack share the laptop's CPU.

## 7. For the M3 PDF

| Scenario | Method | Stimulus | Measure | Target | Result | Pass |
|---|---|---|---|---|---|---|
| QA 5.1, normal | k6 through the gateway, 2 dispatcher WebSockets, 3 runs of 3 min | 2 SOS/s, 20 citizens | SOS receipt p95 | < 500 ms | **15.8 ms** | ✅ |
| | | | `alert.new` p95, slower console | < 1 s | **16.5 ms** | ✅ |
| | | | Alerts not shown | 0 | **0 of 1083** | ✅ |
| QA 5.1, busy | The same during 300 civic reports/min | 2 SOS/s + 5 reports/s | SOS receipt p95 | < 500 ms | **9.9 ms** | ✅ |
| | | | `alert.new` p95, slower console | < 1 s | **11.2 ms** | ✅ |
| | | | Alerts not shown | 0 | **0 of 1082** | ✅ |

Values are the median of three runs. Runs closest to the medians: R1 `20261214T143020Z`, R2 `20261214T144310Z` (receipt p95 15.8 and 9.9 ms).

Graphs: `qa51-receipt-cdf.png`, `qa51-alert-cdf.png` (main text); `qa51-busy-timeline.png`, `qa51-runs.png` (appendix or second page).

## 8. For M4 (ATAM)

| Number | Value | Unit |
|---|---|---|
| S1: SOS `201` p95, normal (median of 3) | 15.8 | ms |
| S1: SOS `201` p95, busy (median of 3) | 9.9 | ms |
| S1: change from normal to busy, p95 | −5.9 | ms |
| S1: `alert.new` p95, slower console, normal / busy | 16.5 / 11.2 | ms |
| S1: slowest SOS / slowest alert in six runs | 168.6 / 170.2 | ms |
| S1: missing alerts, normal / busy | 0 of 1083 / 0 of 1082 | alerts |
| #9: analytics p95, heatmap / response times / crew ratings | 24.2 / 12.7 / 11.8 | ms |
| #10: time to healthy, clean clone | see [`../clean-clone/results.md`](../clean-clone/results.md) | min:s |
