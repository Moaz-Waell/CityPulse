"""Analytics latency probe (P7-01 R7, M4 #9): ``make probe-analytics``.

30 sequential requests to each analytics endpoint as Mona through the gateway, default window.
Writes ``docs/m3/qa/qa51/analytics-probe-<UTC stamp>.json``: times only, no response body.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(Path(__file__).resolve().parent)]

from tests.e2e.client import CIVIC, StackClient, StackError  # noqa: E402
from verify_qa51 import EVIDENCE, stats  # noqa: E402

REQUESTS = 30
GAP_S = 0.05  # at most 20 requests/s: the gateway allows 30/s per IP
ENDPOINTS = {
    "heatmap": {},
    "response-times": {"group_by": "crew"},
    "crew-ratings": {},
}


def main() -> int:
    started = datetime.now(UTC)
    stack = StackClient()
    stack.token("mona")
    commit = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, encoding="utf-8"
    ).stdout.strip()
    results = {}
    for name, params in ENDPOINTS.items():
        times = []
        for _ in range(REQUESTS):
            times.append(stack.call("mona", "GET", f"{CIVIC}/analytics/{name}", params=params).ms)
            time.sleep(GAP_S)
        results[name] = {"requests": REQUESTS, "params": params, **stats(times), "ms": times}
        s = results[name]
        print(f"{name:<15} p50={s['p50']} ms  p95={s['p95']} ms  max={s['max']} ms")
    stack.close()
    stamp = started.strftime("%Y%m%dT%H%M%SZ")
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    target = EVIDENCE / f"analytics-probe-{stamp}.json"
    body = {"run": stamp, "commit": commit, "endpoints": results}
    target.write_text(json.dumps(body, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {os.path.relpath(target, ROOT)}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except StackError as exc:  # safe to print: method, path, status, code
        print(f"analytics_probe: {exc}", file=sys.stderr)
        sys.exit(1)
