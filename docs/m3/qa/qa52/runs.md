# QA 5.2 runs

One row per run, added by `tests/load/run-qa52.sh --evidence`; failed runs stay in the table.

| Run (UTC) | Mode | Commit | Sent | Lost | Failed | Queued left | Dup. tickets | Step failed | Availability | Intake p95 | Drain | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| [20261214T140526Z](qa52-20261214T140526Z-nofaults.json) | 300/min, 5m, no faults | a1fbcbb | 1501 | 0 | 0 | 0 | 0 | 0 | 100 % | 7.3 ms | -0.1 s | PASS |
| [20261214T141119Z](qa52-20261214T141119Z-faults.json) | 300/min, 5m, faults 60/90/100/170 s | a1fbcbb | 1501 | 0 | 0 | 0 | 0 | 0 | 100 % | 305.3 ms | -0.4 s | PASS |
| [20261214T141719Z](qa52-20261214T141719Z-faults.json) | 300/min, 5m, faults 60/90/100/170 s | a1fbcbb | 1501 | 0 | 0 | 0 | 0 | 0 | 100 % | 305.4 ms | -0.4 s | PASS |
| [20261214T142319Z](qa52-20261214T142319Z-faults.json) | 300/min, 5m, faults 60/90/100/170 s | a1fbcbb | 1501 | 0 | 0 | 0 | 0 | 0 | 100 % | 305.2 ms | -0.2 s | PASS |
| [20261214T170038Z](regression-P7-07/qa52-20261214T170038Z-faults.json) **P7-07 regression, not official** | 300/min, 5m, faults 60/90/100/170 s | 7950c4d | 1501 | 0 | 0 | 0 | 0 | 0 | 100 % | 305.5 ms | 0.1 s | PASS |
