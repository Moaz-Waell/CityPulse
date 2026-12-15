# QA 5.2 runs

One row per run, added by `tests/load/run-qa52.sh --evidence`; failed runs stay in the table.

| Run (UTC) | Mode | Commit | Sent | Lost | Failed | Queued left | Dup. tickets | Step failed | Availability | Intake p95 | Drain | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| [20261214T170038Z](qa52-20261214T170038Z-faults.json) | 300/min, 5m, faults 60/90/100/170 s | 7950c4d | 1501 | 0 | 0 | 0 | 0 | 0 | 100 % | 305.5 ms | 0.1 s | PASS |
