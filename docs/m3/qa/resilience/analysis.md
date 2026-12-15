# Fault injection F1–F4: analysis (P7-02, updated by P7-07)

The numbers are from the full `make resilience` run of 2026-12-14, 17:06–17:17 UTC, on a fresh stack, after the civic fix of P7-07. Tables: [`results.md`](results.md) (generated).

**Result: F1, F2, F3 and F4 PASS.** F3 had failed in P7-02 and found a real defect in civic: intake failed too slowly when Redis was gone. P7-07 fixed the code; the F3 test and its limits are unchanged. This is the only full run made with the fix.

| | |
|---|---|
| Commit | `7950c4d` (also in each raw JSON file and on each graph) |
| Command | `printf 'reset\n' \| make resilience` (exit 0) |
| Laptop | Backup demo laptop: Intel i7-1265U, 32 GB RAM, Windows 11 Pro |
| Docker | Engine 29.10.1, Compose 5.8.1, limits 4 CPU / 7.8 GiB, `docker compose up` defaults |
| Graphs | `uv run --with matplotlib python tests/resilience/plot_resilience.py` |

Two earlier full runs of the same day stay in this folder. F1, F2 and F4 passed in both; F3 failed in both:

- files `20261214T1429`–`1434`, commit `a1fbcbb`: old F3 stimulus, no `503` occurred;
- files `20261214T1452`–`1457`, commit `e0ea6c4`: F3 as it is now, before the civic fix (see F3).

Files from before P7-02 do not name their commit.

## F1 — Worker crash: PASS

- **Stimulus:** `SIGKILL` the worker after 20 of 50 reports, start it again 10 s later.
- **Expected:** every report ends `ACCEPTED` or `MERGED`, drained within 120 s of the restart.
- **Measured:** 50 × `202` (p95 54.0 ms), 0 lost, 45 tickets + 5 merges, drained 2.4 s after the restart.
- **Why:** queue-based load levelling (ADR-002, ADR-003). The API needs only Redis; the worker acknowledges after the commit.
- **Limit:** the killed worker held no entry, so the 60–90 s redelivery path did not run here. F4 shows redelivery.
- **Graph:** [`f1-drain.png`](graphs/f1-drain.png)

## F2 — PostgreSQL paused during SOS: PASS

- **Stimulus:** pause PostgreSQL for 20 s and send 10 SOS.
- **Expected:** `201` with p95 < 500 ms, `alert.new` < 1 s, archive complete within 60 s.
- **Measured:** 10 × `201`, p95 58.5 ms (with 10 values this is the slowest one); 10 of 10 alerts on the console, slowest 58.7 ms; 10 archive rows 0.3 s after the unpause.
- **Why:** the emergency service keeps live state in Redis and never writes PostgreSQL (D4-6); the worker archives it later from `emergency.archive`. An SOS never waits for the database.
- **Graph:** [`f2-sos-during-pause.png`](graphs/f2-sos-during-pause.png)

## F3 — Redis outage: PASS (FAIL before the fix)

- **Stimulus:** stop Redis, start it again 5 s later, while one report is sent every 0.2 s.
- **Expected:** requests sent before the first `503` answer within 4 s, every request after it within 1 s, nothing hangs, nothing accepted is lost, recovery within 30 s.

| Row | Limit | Before: P7-02, `e0ea6c4` | After: P7-07, `7950c4d` |
|---|---|---|---|
| Run | | `f3-20261214T145328Z` **FAIL** | `f3-20261214T170730Z` PASS |
| First `503`, after the stop was requested | – | 4.63 s | 1.64 s |
| Requests sent before it, slowest | 4 s | **4,153.5 ms** (19 of 28 over 4 s) | 2,122.1 ms (0 of 13 over 4 s) |
| Requests sent after it, in time | 1 s | 44 of 44, slowest 57.7 ms | 52 of 52, slowest 61.3 ms (`503`: 24 of 24; `202`: 28 of 28) |
| Accepted reports that became final | all | 9 of 9 | 35 of 35 |
| First probe answered `202`, sent after Redis was started | – | 7.36 s | 0.31 s |
| New report `ACCEPTED` after Redis was started | 30 s | 7.7 s | 1.6 s |
| `alert.new` on the console after Redis was started | 30 s | 7.4 s | 5.9 s |

**Before.** Two defects in civic:

1. It tried Redis twice with a connect timeout of 2 s each (DNS included). Two timeouts plus the pause between them are just over 4 s.
2. Each slow failure renewed the 5 s "Redis is down" memo, so intake went on refusing for about 7 s after Redis was back. When the memo ran out, ordinary requests tested Redis again and could wait for it.

**The fix (P7-07).** The connect timeout is 1 s, still with one retry. Requests never test Redis while it is marked down. One background `PING` does: the first 5 s after the first failure, the next ones 1 s after each failed one. Failures of old requests no longer count.

**After.** The slowest request met two timeouts of 1 s and the pause: 2.12 s. Measured outage: stop requested at 0 s, stopped at 0.7 s, start requested at 5.8 s, started at 6.4 s. From the logs:

| Time (UTC) | Event |
|---|---|
| 17:07:33.211 | Redis gone |
| 17:07:34.380 | civic marks Redis down |
| 17:07:39.129 | Redis ready (outage 5.9 s) |
| 17:07:39.390 | civic: "redis is back", 0.26 s after Redis was ready |

**What this run does not show.** The first background `PING` came just after Redis was ready and succeeded, so no second one was needed. The 1 s repeat is covered by unit tests only. With Redis still down a `PING` fails after up to 0.5 s and the next starts 1 s later, so intake should be back about 1.5 s after Redis at the latest. A short outage is different: the first `PING` waits for the end of the 5 s memo.

- **SOS:** the emergency service answered 10 SOS with `503` after the start. Its own 5 s memo was not changed, so `alert.new` recovered after 5.9 s.
- **Graph:** [`f3-redis-restart.png`](graphs/f3-redis-restart.png)

### Why the stimulus changed

Until P7-02, F3 used `docker compose restart redis`. Its gap (about 0.6 s in the run at `a1fbcbb`) is shorter than civic's own retry. A request caught in the gap either failed or was saved by the retry, so a `503` only appeared by chance: two of the four committed restart runs had none. Those runs could not judge the limits. The architect approved a fixed outage (stop, 5 s, start), which is longer than the retry. A run without any `503` stays a FAIL, "stimulus not observed".

### What a trial run showed in addition

One trial of the new script, before its commit and outside the repository (not evidence), failed the *other* limit. Redis refused connections at once there, so the first `503` came after 0.44 s and the first limit held. But the 5 s memo ran out while Redis was still starting: four requests tried Redis again, waited up to 2.15 s and got `202`. So 62 of 66 requests after the first `503` were in time (`503`: 24 of 24, `202`: 38 of 42). Which limit breaks depends on how quickly the connection attempt fails. The P7-02 run shows only the first case. P7-07 removes both: requests no longer test Redis when the memo runs out (unit tests; in the run above 52 of 52 were in time).

### The F3 limits

Architecture §18 (D-M3-34) accepts up to 4 s for requests sent before civic knows that Redis is down, and 1 s for every later one. The script splits the probes at the moment the first `503` arrives. After it every answer counts, `202` or `503`, and the table shows the two kinds separately. Until P6 the script allowed 1 s for every `503`; the earlier runs keep the verdict of that rule. No product limit changed.

## F4 — Poison message: PASS

- **Stimulus:** one `civic.intake` entry that parses and then fails in the database on every delivery.
- **Expected:** in `.dlq` after 5 deliveries; `make dlq-list` and `make dlq-replay` work; the replayed entry ends in `.dlq` again.
- **Measured:** dead-lettered after 5 deliveries, 269.5 s after planting; after the replay 5 deliveries again, 268.8 s. A malformed entry went to the DLQ on delivery 1.
- **Why:** at-least-once delivery with `XAUTOCLAIM` and a dead-letter stream (ADR-002, ADR-003): a bad message is set aside and kept for replay.
- **Graph:** [`f4-dlq.png`](graphs/f4-dlq.png) (the count is read about once a second, so the first point is later than the first delivery)

## For the M3 PDF

| Fault | Stimulus | Target | Result | Pass |
|---|---|---|---|---|
| F1 Worker crash | `SIGKILL` during 50 reports, restart after 10 s | 0 lost, drain ≤ 120 s | 0 lost, drained in 2.4 s | yes |
| F2 PostgreSQL pause | 20 s pause, 10 SOS | SOS p95 < 500 ms, `alert.new` < 1 s, archive ≤ 60 s | 58.5 ms, slowest 58.7 ms, 0.3 s | yes |
| F3 Redis outage | Redis stopped for 5 s, one report per 0.2 s | before the first `503` ≤ 4 s, later answers ≤ 1 s, 0 lost, recovery ≤ 30 s | before: slowest 2.12 s; after: 52 of 52 in time, slowest 61 ms; 0 lost; recovery 1.6 s (report) / 5.9 s (alert) | yes |
| F4 Poison message | Entry that fails on every delivery | DLQ after 5 deliveries, replay works | 5 deliveries, 269.5 s; replay 5 deliveries, 268.8 s | yes |

F3 passes after a fix. The first run at `e0ea6c4` failed (4.15 s before the first `503`, limit 4 s); say so in the PDF.

Graphs: `f1-drain.png`, `f2-sos-during-pause.png`, `f3-redis-restart.png`, `f4-dlq.png`.

## For M4 (ATAM)

| Number | Value | Unit |
|---|---|---|
| S3: SOS `201` p95 with PostgreSQL paused (F2) | 58.5 | ms |
| S3: slowest `alert.new` with PostgreSQL paused (F2) | 58.7 | ms |
| S3: archive catch-up after the unpause (F2) | 0.3 | s |
| Redis: first `503` after the stop was requested (F3), before / after the fix | 4.63 / 1.64 | s |
| Redis: slowest answer before the first `503` (F3), before / after the fix | 4.15 / 2.12 | s |
| Redis: slowest answer after the first `503` (F3), before / after the fix | 0.058 / 0.061 | s |
| Redis: recovery, new report `ACCEPTED` (F3), before / after the fix | 7.7 / 1.6 | s |
| Redis: recovery, `alert.new` (F3) | 5.9 | s |
| DLQ: deliveries before parking, first time / after replay (F4) | 5 / 5 | deliveries |
| DLQ: time until parked, first time / after replay (F4) | 269.5 / 268.8 | s |

- **The story:** F3 found a real fail-slow defect that unit tests and a short Redis restart had not shown. The limit was kept, the product was fixed and the same test verified the fix: slowest answer 4.15 s → 2.12 s, reports accepted again 7.7 s → 1.6 s after Redis was back.
- **Tactics:** timeout, retry once, circuit breaker with a background ping/echo.
- **Risk:** Redis is a single point for both intakes. SOS intake stayed refused for about 5.9 s after Redis was back, because the emergency service keeps its own 5 s memo. The app shows the direct-dial screen in that time.
- **Sensitivity point:** civic's 1 s connect timeout × 2 tries sets how long the first requests hang when Redis is gone; the 5 s memo sets the shortest refusal, even for a shorter outage.
