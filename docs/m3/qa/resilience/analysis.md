# Fault injection F1–F4: analysis (P7-02)

The numbers are from the full `make resilience` run of 2026-12-14, 14:29–14:39 UTC, on a fresh stack. Tables: [`results.md`](results.md) (generated).

**Result: F1, F2 and F4 PASS. F3 FAILS:** Redis came back before civic gave up, so no `503` was seen and the two limits could not be judged. Nothing was lost and nothing hung. The run was not repeated to get a pass.

| | |
|---|---|
| Commit | `a1fbcbb` |
| Command | `printf 'reset\n' \| make resilience` (exit 2) |
| Laptop | Backup demo laptop: Intel i7-1265U, 32 GB RAM, Windows 11 Pro |
| Docker | Engine 29.10.1, Compose 5.8.1, limits 4 CPU / 7.8 GiB, `docker compose up` defaults |
| Graphs | `uv run --with matplotlib python tests/resilience/plot_resilience.py` |

## F1 — Worker crash: PASS

- **Stimulus:** `SIGKILL` the worker after 20 of 50 reports, start it again 10 s later.
- **Expected:** every report ends `ACCEPTED` or `MERGED`, drained within 120 s of the restart.
- **Measured:** 50 × `202` (p95 52.1 ms), 0 lost, 45 tickets + 5 merges, drained 2.4 s after the restart.
- **Why:** queue-based load levelling (ADR-002, ADR-003). The API needs only Redis; the worker acknowledges after the commit.
- **Limit:** the killed worker held no entry, so the 60–90 s redelivery path did not run here. F4 shows redelivery.
- **Graph:** [`f1-drain.png`](graphs/f1-drain.png)

## F2 — PostgreSQL paused during SOS: PASS

- **Stimulus:** pause PostgreSQL for 20 s and send 10 SOS.
- **Expected:** `201` with p95 < 500 ms, `alert.new` < 1 s, archive complete within 60 s.
- **Measured:** 10 × `201`, p95 64.1 ms (with 10 values this is the slowest one); 10 of 10 alerts on the console, slowest 64.4 ms; 10 archive rows 0.3 s after the unpause.
- **Why:** the emergency service keeps live state in Redis and never writes PostgreSQL (D4-6); the worker archives it later from `emergency.archive`. An SOS never waits for the database.
- **Graph:** [`f2-sos-during-pause.png`](graphs/f2-sos-during-pause.png)

## F3 — Redis restart: FAIL (the `503` case did not occur)

- **Stimulus:** `docker compose restart redis` while one report is sent every 0.2 s.
- **Expected:** requests sent before the first `503` answer within 4 s, every request after it within 1 s, nothing hangs, nothing accepted is lost, recovery within 30 s.
- **Measured:** 37 × `202` and **no `503`**. Three requests took 1.16 s, 2.11 s and 2.12 s, the rest at most 118.6 ms. All 37 accepted reports became final. A new report was `ACCEPTED` 1.6 s and the console got `alert.new` 5.5 s after Redis was back.
- **Failed rows:** the three that need a `503`: "answers 503", "first 503 … ≤ 4 s" and "after the first 503 … ≤ 1 s".
- **Cause:** Redis refused connections for only about 0.6 s (its log: exit at 14:30:28.162, ready at 14:30:28.806). Civic retries a failed Redis call once, with a 2 s connect timeout. The requests caught in the gap were still inside that retry when Redis came back, so they succeeded late with `202`. The civic log has no Redis error for this window. Run `20261212T234138Z` (P6-05) ended the same way.
- **Reading:** for the citizen this is the better outcome. As a test it is a miss: a restart of about 1 s gives either outcome by chance, so this run says nothing about the 1 s limit after the first `503`. P7-02 report §9 proposes a fixed, longer Redis outage.
- **SOS is stricter:** in the same run the emergency service refused 10 SOS with `503` until about 5 s after Redis was back, because it remembers "Redis is down" for 5 s.
- **Graph:** [`f3-redis-restart.png`](graphs/f3-redis-restart.png)

### The F3 limit changed in P7-02

Until P6 the script allowed 1 s for every `503`. Architecture §18 (D-M3-34) accepts up to 4 s for requests sent before civic knows that Redis is down, and 1 s for every later one. The script now splits the probes at the moment the first `503` arrives. After that moment every answer counts, `202` or `503`, and the table shows the two kinds separately. No product limit changed. The earlier runs keep the verdict of the old rule.

## F4 — Poison message: PASS

- **Stimulus:** one `civic.intake` entry that parses and then fails in the database on every delivery.
- **Expected:** in `.dlq` after 5 deliveries; `make dlq-list` and `make dlq-replay` work; the replayed entry ends in `.dlq` again.
- **Measured:** dead-lettered after 5 deliveries, 244.8 s after planting; after the replay 5 deliveries again, 267.6 s. A malformed entry went to the DLQ on delivery 1.
- **Why:** at-least-once delivery with `XAUTOCLAIM` and a dead-letter stream (ADR-002, ADR-003): a bad message is set aside and kept for replay.
- **Graph:** [`f4-dlq.png`](graphs/f4-dlq.png) (the count is read about once a second, so the first point is later than the first delivery)

## For the M3 PDF

| Fault | Stimulus | Target | Result | Pass |
|---|---|---|---|---|
| F1 Worker crash | `SIGKILL` during 50 reports, restart after 10 s | 0 lost, drain ≤ 120 s | 0 lost, drained in 2.4 s | yes |
| F2 PostgreSQL pause | 20 s pause, 10 SOS | SOS p95 < 500 ms, `alert.new` < 1 s, archive ≤ 60 s | 64.1 ms, slowest 64.4 ms, 0.3 s | yes |
| F3 Redis restart | Restart during one report per 0.2 s | first `503` ≤ 4 s, later answers ≤ 1 s, 0 lost, recovery ≤ 30 s | no `503` seen: 37 × `202`, slowest 2.12 s, 0 lost, recovery 1.6 s (report) / 5.5 s (alert) | **no** |
| F4 Poison message | Entry that fails on every delivery | DLQ after 5 deliveries, replay works | 5 deliveries, 244.8 s; replay 5 deliveries, 267.6 s | yes |

Graphs: `f1-drain.png`, `f2-sos-during-pause.png`, `f3-redis-restart.png`, `f4-dlq.png`.

## For M4 (ATAM)

| Number | Value | Unit |
|---|---|---|
| S3: SOS `201` p95 with PostgreSQL paused (F2) | 64.1 | ms |
| S3: slowest `alert.new` with PostgreSQL paused (F2) | 64.4 | ms |
| S3: archive catch-up after the unpause (F2) | 0.3 | s |
| Redis: first `503` (F3) | not observed in this run; 2.15 (P6-05) and 0.16 (P6-07) in committed runs | s |
| Redis: slowest intake answer during the restart (F3) | 2.12 | s |
| Redis: recovery, new report `ACCEPTED` / `alert.new` (F3) | 1.6 / 5.5 | s |
| DLQ: deliveries before parking, first time / after replay (F4) | 5 / 5 | deliveries |
| DLQ: time until parked, first time / after replay (F4) | 244.8 / 267.6 | s |

- **Risk:** Redis is a single point for both intakes. A restart of about 1 s kept SOS intake refused for about 5 s, and the app then shows the direct-dial screen.
