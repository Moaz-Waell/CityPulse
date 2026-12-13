# Resilience results (`make resilience`, P6-05)

Written by `tests/resilience/checks.py report`. Each table is the latest run of that scenario; every run keeps its raw JSON file here.

| Scenario | Result | All runs (UTC) |
|---|---|---|
| F1 Worker crash (QA 5.2) | PASS | [20261212T234046Z](f1-20261212T234046Z.json) PASS, [20261213T002024Z](f1-20261213T002024Z.json) PASS, [20261213T031146Z](f1-20261213T031146Z.json) PASS |
| F2 PostgreSQL paused during SOS (QA 5.1) | PASS | [20261212T234114Z](f2-20261212T234114Z.json) PASS, [20261213T002052Z](f2-20261213T002052Z.json) PASS, [20261213T031216Z](f2-20261213T031216Z.json) PASS |
| F3 Redis restart | PASS | [20261212T234138Z](f3-20261212T234138Z.json) FAIL, [20261213T002116Z](f3-20261213T002116Z.json) FAIL, [20261213T031242Z](f3-20261213T031242Z.json) PASS |
| F4 Poison message → DLQ → replay | PASS | [20261212T234745Z](f4-20261212T234745Z.json) PASS, [20261213T002550Z](f4-20261213T002550Z.json) PASS, [20261213T031718Z](f4-20261213T031718Z.json) PASS |

## F1 — Worker crash (QA 5.2)

**Stimulus:** 50 reports at 5/s (45 points ≥ 60 m apart + 5 duplicates 10 m from their original, fixed Idempotency-Keys); after report 20 `docker compose kill -s SIGKILL worker`, 10 s later `up -d worker`.

| Expected | Measured | Result |
|---|---|---|
| 50 x 202, the worker being down or not | 50 x 202 | PASS |
| lost = 0 (every receipt ACCEPTED or MERGED) | 0 | PASS |
| QUEUED = 0 | 0 | PASS |
| FAILED = 0 | 0 | PASS |
| 45 tickets + 5 MERGED | 45 tickets, 45 ACCEPTED, 5 MERGED | PASS |
| no two of these tickets within 30 m | 0 pairs | PASS |
| drained ≤ 120 s after the worker restart | 3.7 s | PASS |
| entries the killed worker held (redelivered after 60-90 s) | 0 | note |
| intake 202 p95 / max | 56.9 ms / 57.1 ms | note |

## F2 — PostgreSQL paused during SOS (QA 5.1)

**Stimulus:** `docker compose pause postgres` for 20 s; 10 panic SOS in that window (Sara, Nour, Ali in turn, each cancelled after its alert.new: one active alert per citizen).

| Expected | Measured | Result |
|---|---|---|
| all 10 sent inside the 20 s pause | 13.6 s | PASS |
| 10 x 201 | 10 x 201 | PASS |
| SOS 201 p95 < 500 ms | 65.1 ms | PASS |
| alert.new on the console for each, < 1 s | 10/10, slowest 62.8 ms | PASS |
| 10 archive rows ≤ 60 s after unpause | 10 rows after 0.4 s | PASS |
| cancel during the pause, slowest | 55.4 ms | note |

## F3 — Redis restart

**Stimulus:** `docker compose restart redis` while `POST /tickets` is sent every 0.2 s and a dispatcher console is connected.

| Expected | Measured | Result |
|---|---|---|
| POST /tickets during the restart answers 503, nothing else fails | 26 x 503 ['INTAKE_UNAVAILABLE'], 9 x 202, 0 other [] | PASS |
| every 503 within 1 s | first 160.8 ms, slowest 160.8 ms; 0 of 26 over 1 s, the others ≤ 160.8 ms | PASS |
| every probe answered 202 ends ACCEPTED/MERGED (redelivery included) | 9/9, the last one at most 5.2 s after Redis is back | PASS |
| a new report is ACCEPTED ≤ 30 s after Redis is back | ACCEPTED, 5.1 s | PASS |
| the console gets alert.new ≤ 30 s after Redis is back | 5.0 s; before it 9 SOS answered 503 | PASS |
| SOS accepted but not shown live: answered 201 after the restart, in neither the feed nor GET /active of the console within 30 s (P6-07) | 0 | note |
| SOS the console got from GET /active after a reconnect instead of the feed | 0 | note |
| console socket | closed [1013, 1013], connected 3 time(s) | note |
| `docker compose restart redis` took | 1.1 s | note |

## F4 — Poison message → DLQ → replay

**Stimulus:** `XADD civic.intake` one valid envelope whose `category_id` is 2^70: it parses, then the category lookup raises on every delivery.

| Expected | Measured | Result |
|---|---|---|
| the first failure is retried, not a FAILED receipt | receipt after delivery 1: none | PASS |
| in civic.intake.dlq after 5 deliveries | deliveries=5, error=DBAPIError, 259.3 s after planting | PASS |
| `make dlq-list` shows its id and no payload | id listed: yes, payload: none | PASS |
| `make dlq-replay id=<id>` puts it back | new entry 1797131837418-0 | PASS |
| the replayed entry fails again and is back in the DLQ | deliveries=5, 266.4 s after the replay | PASS |
| a malformed field (text as `category_id`) instead | dead-lettered on delivery 1 (PermanentError) | note |
