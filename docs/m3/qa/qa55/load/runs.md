# QA 5.2 runs

One row per run, added by `tests/load/run-qa52.sh --evidence`; failed runs stay in the table.

| Run (UTC) | Mode | Commit | Sent | Lost | Failed | Queued left | Dup. tickets | Step failed | Availability | Intake p95 | Drain | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| [20261215T093144Z](qa52-20261215T093144Z-nofaults.json) | 300/min, 10m, no faults | 9e884d9 + changes | 3001 | 0 | 0 | 0 | 0 | 0 | 100 % | 8.0 ms | 0.3 s | PASS |
| [20261215T095629Z](qa52-20261215T095629Z-nofaults.json) | 300/min, 10m, no faults | c8ea7d5 + changes | 3001 | 0 | 0 | 0 | 0 | 0 | 100 % | 7.9 ms | 0.3 s | PASS |
| [20261215T100805Z](qa52-20261215T100805Z-nofaults.json) | 300/min, 10m, no faults | a68174f | 3001 | 0 | 0 | 0 | 0 | 0 | 100 % | 8.3 ms | 0.5 s | PASS |
