"""QA 5.1 verifier (P7-01 R4): join the SOS rows of k6 with the arrivals on both consoles.

    python tests/load/verify_qa51.py --rows K6.jsonl --console CONSOLE.jsonl --k6-summary S.json \
        --label R1 --mode normal --stamp 20261214T120000Z [--spike-summary qa52-summary.json …]

Standard library only. Per SOS, ``alert_ms`` = arrival of ``alert.new`` on a console minus the
moment k6 sent the request (both wall clock, same host). Writes
``docs/m3/qa/qa51/qa51-<stamp>-<label>.json`` and rebuilds ``runs.md`` from every JSON there, then
prints the verdict line. Exit 0 only for PASS:

* SOS receipt p95 < 500 ms, ``alert.new`` p95 < 1000 ms on **each** console;
* ``missing`` = 0: every ``201`` reached every console within 5 s;
* ``non201`` = 0; a ``200`` re-attach is a documented answer, shown as ``reattach``;
* k6 and the listener ended normally, so a cut-off run never passes on the rows it has.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = Path(os.environ.get("QA51_EVIDENCE_DIR") or ROOT / "docs" / "m3" / "qa" / "qa51")
CONSOLES = ("dina", "karim")
RECEIPT_LIMIT_MS = 500.0
ALERT_LIMIT_MS = 1000.0
SEEN_WITHIN_MS = 5000.0


def read_lines(path: Path) -> list[dict[str, Any]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.startswith("{")]


def percentile(values: list[float], pct: float) -> float | None:
    """Linear interpolation, the same rule as k6's ``p(N)``."""
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * pct / 100
    low, high = math.floor(position), math.ceil(position)
    return round(ordered[low] + (ordered[high] - ordered[low]) * (position - low), 1)


def stats(values: list[float]) -> dict[str, float | None]:
    return {
        "p50": percentile(values, 50),
        "p95": percentile(values, 95),
        "p99": percentile(values, 99),
        "max": percentile(values, 100),
    }


def below(value: float | None, limit: float) -> bool:
    return value is not None and value < limit


def ms(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.1f}"


def command(*args: str) -> str:
    done = subprocess.run(args, cwd=ROOT, capture_output=True, encoding="utf-8", check=False)
    return done.stdout.strip()


def build(args: argparse.Namespace) -> dict[str, Any]:
    k6_rows = read_lines(args.rows)
    console = read_lines(args.console)
    k6 = json.loads(args.k6_summary.read_text(encoding="utf-8"))

    arrivals: dict[str, dict[str, float]] = {who: {} for who in CONSOLES}
    for line in console:
        if line["event"] == "alert":
            arrivals[line["console"]].setdefault(line["emergency_id"], line["recv_ms"])

    rows = []
    for sos in (line for line in k6_rows if line["event"] == "sos"):
        row = {key: sos[key] for key in ("emergency_id", "sent_ms", "receipt_ms", "status")}
        if sos["code"]:
            row["code"] = sos["code"]
        for who in CONSOLES:
            at = arrivals[who].get(sos["emergency_id"]) if sos["status"] == 201 else None
            row[f"{who}_ms"] = None if at is None else round(at - sos["sent_ms"], 1)
        rows.append(row)

    created = [row for row in rows if row["status"] == 201]
    seen = {
        who: [row[f"{who}_ms"] for row in created if row[f"{who}_ms"] is not None]
        for who in CONSOLES
    }
    on_time = {who: [v for v in seen[who] if v <= SEEN_WITHIN_MS] for who in CONSOLES}
    summary: dict[str, Any] = {
        "sos": len(rows),
        "created": len(created),
        "reattach_200": sum(row["status"] == 200 for row in rows),
        "non_201": sum(row["status"] not in (200, 201) for row in rows),
        "cancel_failed": sum(line["event"] == "cancel_failed" for line in k6_rows),
        "dropped_iterations": k6["dropped_iterations"],
        "receipt_ms": stats([row["receipt_ms"] for row in rows]),
        "alert_ms": {
            **{who: stats(seen[who]) for who in CONSOLES},
            "both": stats([v for who in CONSOLES for v in seen[who]]),
        },
        "missing": {who: len(created) - len(on_time[who]) for who in CONSOLES},
        "reconnects": {
            who: sum(line["event"] == "open" and line["console"] == who for line in console)
            for who in CONSOLES
        },
        "k6_exit": args.k6_exit,
        "listener_ended": any(line["event"] == "end" for line in console),
    }
    summary["checks"] = {
        "receipt p95 < 500 ms": below(summary["receipt_ms"]["p95"], RECEIPT_LIMIT_MS),
        **{
            f"alert.new p95 < 1000 ms ({who})": below(
                summary["alert_ms"][who]["p95"], ALERT_LIMIT_MS
            )
            for who in CONSOLES
        },
        "missing = 0": sum(summary["missing"].values()) == 0,
        "non-201 = 0": summary["non_201"] == 0,
        "k6 and listener ended normally": args.k6_exit == 0 and summary["listener_ended"],
    }
    summary["verdict"] = "PASS" if all(summary["checks"].values()) else "FAIL"

    run: dict[str, Any] = {
        "stamp": args.stamp,
        "label": args.label,
        "mode": args.mode,
        "commit": command("git", "rev-parse", "--short", "HEAD"),
        "k6_version": args.k6_version,
        "rate_per_s": args.rate,
        "duration": args.duration,
        "citizens": args.citizens,
        "cycle_s": args.cycle,
        "consoles": len(CONSOLES),
    }
    if args.spike_summary is not None and args.spike_summary.is_file():
        spike = json.loads(args.spike_summary.read_text(encoding="utf-8"))
        run["civic_spike"] = {
            "start": spike["run_start"],
            "end": spike["run_end"],
            "rate_per_min": spike["spike_rate_per_min"],
            "intake_202": spike["intake_202"],
            "intake_p95_ms": round(spike["intake_latency_ms"]["p95"], 1),
            "verdict": args.spike_verdict,
        }
    return {"run": run, "summary": summary, "rows": rows}


def verdict_line(data: dict[str, Any]) -> str:
    run, s = data["run"], data["summary"]
    worst = max(
        (s["alert_ms"][who]["p95"] for who in CONSOLES if s["alert_ms"][who]["p95"] is not None),
        default=None,
    )
    return (
        f"QA 5.1: {s['verdict']} — run={run['label']} sos={s['sos']} created={s['created']} "
        f"receipt_p95={ms(s['receipt_ms']['p95'])}ms alert_p95={ms(worst)}ms "
        f"missing={sum(s['missing'].values())} non201={s['non_201']} "
        f"reattach={s['reattach_200']} reconnects={sum(s['reconnects'].values())}"
    )


def write_runs(folder: Path) -> None:
    table = []
    for file in sorted(folder.glob("qa51-*-R*.json"), reverse=True):
        data = json.loads(file.read_text(encoding="utf-8"))
        run, s = data["run"], data["summary"]
        receipt, dina, karim = s["receipt_ms"], s["alert_ms"]["dina"], s["alert_ms"]["karim"]
        civic = run.get("civic_spike")
        table.append(
            f"| [`{run['stamp']}`]({file.name}) | {run['label']} {run['mode']} | `{run['commit']}` "
            f"| {s['verdict']} | {s['created']} / {s['sos']} "
            f"| {' / '.join(ms(receipt[k]) for k in receipt)} "
            f"| {' / '.join(ms(dina[k]) for k in dina)} "
            f"| {' / '.join(ms(karim[k]) for k in karim)} "
            f"| {sum(s['missing'].values())} | {s['non_201']} | {s['reattach_200']} "
            f"| {sum(s['reconnects'].values())} | {civic['verdict'] if civic else '—'} |"
        )
    (folder / "runs.md").write_text(
        "# QA 5.1 runs\n\n"
        "Written by `tests/load/verify_qa51.py` from the JSON files in this folder, latest first. "
        "Times in ms, p50 / p95 / p99 / max. Analysis: [`results.md`](results.md).\n\n"
        "| Run (UTC) | Mode | Commit | Verdict | `201` / sent | Receipt | `alert.new` Dina "
        "| `alert.new` Karim | Missing | Non-`201` | `200` re-attach | Reconnects | Civic spike |\n"
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|\n" + "\n".join(table) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=Path, required=True)
    parser.add_argument("--console", type=Path, required=True)
    parser.add_argument("--k6-summary", type=Path, required=True)
    parser.add_argument("--k6-exit", type=int, required=True)
    parser.add_argument("--k6-version", required=True)
    parser.add_argument("--label", choices=("R1", "R2"), required=True)
    parser.add_argument("--mode", choices=("normal", "busy"), required=True)
    parser.add_argument("--stamp", required=True)
    parser.add_argument("--rate", type=int, required=True)
    parser.add_argument("--duration", required=True)
    parser.add_argument("--citizens", type=int, required=True)
    parser.add_argument("--cycle", type=float, required=True)
    parser.add_argument("--spike-summary", type=Path)
    parser.add_argument("--spike-verdict", default="n/a")
    args = parser.parse_args()

    data = build(args)
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    # One row per line: the file stays readable and its diff small.
    rows = ",\n".join("    " + json.dumps(row) for row in data["rows"])
    head = json.dumps({"run": data["run"], "summary": data["summary"]}, indent=2)
    text = f'{head[:-2]},\n  "rows": [\n{rows}\n  ]\n}}\n'
    json.loads(text)
    name = f"qa51-{args.stamp}-{args.label}.json"
    (EVIDENCE / name).write_text(text, encoding="utf-8", newline="\n")
    write_runs(EVIDENCE)

    summary = data["summary"]
    for check, ok in summary["checks"].items():
        print(f"  {'PASS' if ok else 'FAIL'}  {check}")
    print(f"  receipt   {summary['receipt_ms']}")
    for who in CONSOLES:
        print(f"  alert.new {who}: {summary['alert_ms'][who]}")
    print(
        f"  dropped iterations {summary['dropped_iterations']}, "
        f"cancel failed {summary['cancel_failed']}, raw data {name}"
    )
    print(verdict_line(data))
    return 0 if summary["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    sys.exit(main())
