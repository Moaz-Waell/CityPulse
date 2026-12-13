# Resilience runs (P6-05)

Fault injection against the real compose stack, through the gateway (architecture.md §21.4).

| Scenario | Fault | Must hold |
|---|---|---|
| F1 | `SIGKILL` the worker after 20 of 50 reports, start it again 10 s later | every report ends `ACCEPTED`/`MERGED` (45 tickets + 5 merges), 0 lost, drained ≤ 120 s after the restart |
| F2 | pause PostgreSQL for 20 s while 10 SOS are sent | 10 × `201`, p95 < 500 ms, every `alert.new` < 1 s, 10 archive rows ≤ 60 s after the unpause |
| F3 | `docker compose restart redis` while reports are sent | `503` within 1 s, nothing accepted is lost, a new report `ACCEPTED` and a new `alert.new` ≤ 30 s after Redis is back |
| F4 | one `civic.intake` entry that fails on every delivery | `.dlq` after 5 deliveries, `make dlq-list`, `make dlq-replay`, `.dlq` again |

## Run

```bash
make keys          # once
make resilience    # DELETES all local data: type "reset" when asked; about 20 min
```

Development runs on the stack as it is, without deleting anything and without touching the evidence:

```bash
OUT_DIR=/tmp/resilience bash tests/resilience/run_resilience.sh --no-reset f2 f3
```

Needs Docker, `make` and `uv`. `CP_BASE_URL` (default `http://localhost:8080`), `CP_STORAGE_URL`
(`http://localhost:9000`) and `SEED_USER_PASSWORD` (the `compose.yaml` default) can be set. Do not run
it beside the load tests or the app: they share the gateway's per-IP limits and the demo accounts.

## How it works

`run_resilience.sh` injects the faults with `docker compose`; `checks.py` sends the load with the e2e
client (`backend/tests/e2e/client.py`), measures and judges. They signal each other with files in a
temporary folder. Redis and PostgreSQL are only read, except for the planted poison entries. When the
script ends, for any reason, it unpauses PostgreSQL and starts Redis and the worker again.

Evidence goes to `docs/m3/qa/resilience/`: `results.md` (the latest run of each scenario) and one raw
JSON file per scenario and run, passed or failed. The files hold ids, codes and timings, never a token,
a phone number, a presigned URL or a stream payload.

## Reading the numbers

- **F1 drain is either a few seconds or 60–90 s.** Entries the killed worker was holding (0–4, shown in
  the table) are redelivered only after 60 s idle, at the next 30 s reclaim pass
  (`worker/runtime/consumer.py`). If it held none, only the backlog has to drain.
- **F3 and the 1 s limit.** Requests sent before the first Redis failure is known wait for their own
  connect timeout; architecture.md §18 accepts about 4 s for them. The limit here stays 1 s, so such a
  run is a FAIL.
- **F4 needs an entry that parses and then fails.** A malformed entry is a `PermanentError` and goes to
  the DLQ on delivery 1. The planted `category_id` is 2^70: a valid integer for the message, too large
  for PostgreSQL. Five deliveries take 4–6 minutes, and the replay starts a new count.
- p95 is nearest rank; with 10 SOS it is the slowest one.
