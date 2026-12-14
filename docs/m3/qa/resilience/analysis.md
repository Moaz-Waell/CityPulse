# Fault injection F1–F4: analysis (P7-02)

The numbers are from the full `make resilience` run of 2026-12-14, 14:52–15:02 UTC, on a fresh stack. Tables: [`results.md`](results.md) (generated).

**Result: F1, F2 and F4 PASS. F3 FAILS one row:** requests sent before the first `503` took up to 4.15 s; the limit is 4 s. Every request after the first `503` answered within 58 ms, nothing accepted was lost and the system recovered. The run was not repeated to get a pass.

| | |
|---|---|
| Commit | `e0ea6c4` (also in each raw JSON file and on each graph) |
| Command | `printf 'reset\n' \| make resilience` (exit 2) |
| Laptop | Backup demo laptop: Intel i7-1265U, 32 GB RAM, Windows 11 Pro |
| Docker | Engine 29.10.1, Compose 5.8.1, limits 4 CPU / 7.8 GiB, `docker compose up` defaults |
| Graphs | `uv run --with matplotlib python tests/resilience/plot_resilience.py` |

An earlier full run of the same day (files stamped `20261214T1429`–`1434`, commit `a1fbcbb`) used the old F3 stimulus. F1, F2 and F4 passed there too; its F3 failed because no `503` occurred (see F3). Files from before P7-02 do not name their commit.

## F1 — Worker crash: PASS

- **Stimulus:** `SIGKILL` the worker after 20 of 50 reports, start it again 10 s later.
- **Expected:** every report ends `ACCEPTED` or `MERGED`, drained within 120 s of the restart.
- **Measured:** 50 × `202` (p95 52.9 ms), 0 lost, 45 tickets + 5 merges, drained 2.4 s after the restart.
- **Why:** queue-based load levelling (ADR-002, ADR-003). The API needs only Redis; the worker acknowledges after the commit.
- **Limit:** the killed worker held no entry, so the 60–90 s redelivery path did not run here. F4 shows redelivery.
- **Graph:** [`f1-drain.png`](graphs/f1-drain.png)

## F2 — PostgreSQL paused during SOS: PASS

- **Stimulus:** pause PostgreSQL for 20 s and send 10 SOS.
- **Expected:** `201` with p95 < 500 ms, `alert.new` < 1 s, archive complete within 60 s.
- **Measured:** 10 × `201`, p95 58.7 ms (with 10 values this is the slowest one); 10 of 10 alerts on the console, slowest 59.0 ms; 10 archive rows 0.2 s after the unpause.
- **Why:** the emergency service keeps live state in Redis and never writes PostgreSQL (D4-6); the worker archives it later from `emergency.archive`. An SOS never waits for the database.
- **Graph:** [`f2-sos-during-pause.png`](graphs/f2-sos-during-pause.png)

## F3 — Redis outage: FAIL (first answers 4.15 s, limit 4 s)

- **Stimulus:** stop Redis, start it again 5 s later, while one report is sent every 0.2 s.
- **Expected:** requests sent before the first `503` answer within 4 s, every request after it within 1 s, nothing hangs, nothing accepted is lost, recovery within 30 s.

| Row | Measured | Limit | Result |
|---|---|---|---|
| First `503` | 4.63 s after the stop was requested | – | – |
| Requests sent before it, slowest | **4,153.5 ms** (19 of 28 over 4 s) | 4 s | **FAIL** |
| Requests sent after it, in time | 44 of 44, slowest 57.7 ms (`503`: 42 of 42; `202`: 2 of 2) | 1 s | PASS |
| Accepted reports that became final | 9 of 9 | all | PASS |
| New report `ACCEPTED` after Redis is back | 7.7 s | 30 s | PASS |
| `alert.new` on the console after Redis is back | 7.4 s | 30 s | PASS |

- **Measured outage:** stop requested at 0 s, stopped at 0.6 s, start requested at 5.6 s, started at 6.1 s. Redis's own log: gone at 14:53:30.486, ready at 14:53:36.225 (5.7 s).
- **Cause of the FAIL:** civic tries Redis twice, with a connect timeout of 2 s each (`redis_connect_timeout_s` 2.0, `redis_retries` 1). With the container stopped, each try ran into the full timeout. Two timeouts plus the short pause between them and the normal request time add up to 4.11–4.15 s. The 4 s limit leaves no room for that pause, so a request that runs into both timeouts misses it by 0.1–0.15 s.
- **Why the `503`s went on after the restart:** every failed request renews the 5 s "Redis is down" memo. The slow requests kept failing until 2.3 s after Redis was started, so intake refused reports until about 7.2 s after the start.
- **SOS:** the emergency service answered 11 SOS with `503` after the start; the first one accepted was sent 6.5 s after it.
- **Graph:** [`f3-redis-restart.png`](graphs/f3-redis-restart.png)

### Why the stimulus changed

Until P7-02, F3 used `docker compose restart redis`. Its gap (about 0.6 s in the run at `a1fbcbb`) is shorter than civic's own retry. A request caught in the gap either failed or was saved by the retry, so a `503` only appeared by chance: two of the four committed restart runs had none. Those runs could not judge the limits. The architect approved a fixed outage (stop, 5 s, start), which is longer than the retry. A run without any `503` stays a FAIL, "stimulus not observed".

### What a trial run showed in addition

One trial of the new script, before its commit and outside the repository (not evidence), failed the *other* limit. Redis refused connections at once there, so the first `503` came after 0.44 s and the first limit held. But the 5 s memo ran out while Redis was still starting: four requests tried Redis again, waited up to 2.15 s and got `202`. So 62 of 66 requests after the first `503` were in time (`503`: 24 of 24, `202`: 38 of 42). Which limit breaks depends on how quickly the connection attempt fails. The committed run shows only the first case.

### The F3 limits

Architecture §18 (D-M3-34) accepts up to 4 s for requests sent before civic knows that Redis is down, and 1 s for every later one. The script splits the probes at the moment the first `503` arrives. After it every answer counts, `202` or `503`, and the table shows the two kinds separately. Until P6 the script allowed 1 s for every `503`; the earlier runs keep the verdict of that rule. No product limit changed.

## F4 — Poison message: PASS

- **Stimulus:** one `civic.intake` entry that parses and then fails in the database on every delivery.
- **Expected:** in `.dlq` after 5 deliveries; `make dlq-list` and `make dlq-replay` work; the replayed entry ends in `.dlq` again.
- **Measured:** dead-lettered after 5 deliveries, 246.3 s after planting; after the replay 5 deliveries again, 267.4 s. A malformed entry went to the DLQ on delivery 1.
- **Why:** at-least-once delivery with `XAUTOCLAIM` and a dead-letter stream (ADR-002, ADR-003): a bad message is set aside and kept for replay.
- **Graph:** [`f4-dlq.png`](graphs/f4-dlq.png) (the count is read about once a second, so the first point is later than the first delivery)

## For the M3 PDF

| Fault | Stimulus | Target | Result | Pass |
|---|---|---|---|---|
| F1 Worker crash | `SIGKILL` during 50 reports, restart after 10 s | 0 lost, drain ≤ 120 s | 0 lost, drained in 2.4 s | yes |
| F2 PostgreSQL pause | 20 s pause, 10 SOS | SOS p95 < 500 ms, `alert.new` < 1 s, archive ≤ 60 s | 58.7 ms, slowest 59.0 ms, 0.2 s | yes |
| F3 Redis outage | Redis stopped for 5 s, one report per 0.2 s | before the first `503` ≤ 4 s, later answers ≤ 1 s, 0 lost, recovery ≤ 30 s | before: slowest 4.15 s; after: 44 of 44 in time, slowest 58 ms; 0 lost; recovery 7.7 s (report) / 7.4 s (alert) | **no** (4.15 s > 4 s) |
| F4 Poison message | Entry that fails on every delivery | DLQ after 5 deliveries, replay works | 5 deliveries, 246.3 s; replay 5 deliveries, 267.4 s | yes |

Graphs: `f1-drain.png`, `f2-sos-during-pause.png`, `f3-redis-restart.png`, `f4-dlq.png`.

## For M4 (ATAM)

| Number | Value | Unit |
|---|---|---|
| S3: SOS `201` p95 with PostgreSQL paused (F2) | 58.7 | ms |
| S3: slowest `alert.new` with PostgreSQL paused (F2) | 59.0 | ms |
| S3: archive catch-up after the unpause (F2) | 0.2 | s |
| Redis: first `503` after the stop was requested (F3) | 4.63 | s |
| Redis: slowest answer before / after the first `503` (F3) | 4.15 / 0.058 | s |
| Redis: recovery, new report `ACCEPTED` / `alert.new` (F3) | 7.7 / 7.4 | s |
| DLQ: deliveries before parking, first time / after replay (F4) | 5 / 5 | deliveries |
| DLQ: time until parked, first time / after replay (F4) | 246.3 / 267.4 | s |

- **Risk:** Redis is a single point for both intakes. After an outage of about 6 s, SOS intake stayed refused for up to 6.5 s more and civic intake for about 7 s more. The app shows the direct-dial screen in that time.
- **Sensitivity point:** civic's 2 s connect timeout × 2 tries sets how long the first requests hang when Redis is gone; the 5 s memo sets how long intake stays refused after Redis is back.
