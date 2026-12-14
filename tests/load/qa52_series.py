"""QA 5.2 evidence files (P7-02 R1, R2). ``run-qa52.sh`` calls it; standard library only.

``series``   k6 ``--out csv`` file -> ``<run>-series.csv`` (5 s buckets) + ``<run>-events.csv``.
``evidence`` run header + k6 summary + verifier numbers + verdict -> ``<run>.json`` and one row in
             ``runs.md``. A failed run whose summary or verifier output is missing works too.

Times are seconds since k6 was started, the same origin as the ``--faults`` offsets. A report is
counted in the bucket in which its ``POST /tickets`` was **sent** (k6 stamps the end of a request,
so send time = stamp - duration): the answers of one bucket belong to the reports of that bucket.
Idempotency replays have another request name and are not counted. Nothing written here holds a
token, a URL or a phone number; text is redacted once more before it is saved.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import math
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
BUCKET_S = 5
SERIES_FIELDS = [
    "t_s",
    "posts_sent",
    "intake_202",
    "intake_non_202",
    "intake_p50_ms",
    "intake_p95_ms",
    "intake_max_ms",
    "upload_failed",
]
SECRETS = (
    (re.compile(r"eyJ[A-Za-z0-9_.-]{10,}"), "<redacted>"),
    (re.compile(r"https?://[^\" ]*\?[^\" ]*"), "<url-redacted>"),
    (re.compile(r"X-Amz-[A-Za-z-]+(=[^&\" ]*)?"), "<redacted>"),
    (re.compile(r"\+20[0-9]{9,}"), "<phone>"),
)


def redact(text: str) -> str:
    for pattern, mask in SECRETS:
        text = pattern.sub(mask, text)
    return text


def percentile(ordered: list[float], pct: float) -> float:
    """Nearest rank on a sorted list."""
    return ordered[max(0, math.ceil(len(ordered) * pct / 100) - 1)]


# ---------------------------------------------------------------- series
def read_events(path: Path) -> list[dict[str, Any]]:
    """``event,planned_s,start_ms,end_ms,ok`` lines of the runner (epoch milliseconds)."""
    events = []
    with path.open(encoding="utf-8", newline="") as file:
        for name, planned, start, end, ok in csv.reader(file):
            events.append(
                {
                    "event": name,
                    "planned_s": planned,
                    "start_ms": int(start),
                    "end_ms": int(end) if end else None,
                    "ok": ok,
                }
            )
    return events


def aggregate(series: Path, origin_ms: int) -> list[dict[str, Any]]:
    latencies: dict[int, list[float]] = defaultdict(list)
    accepted: Counter[int] = Counter()
    refused: Counter[int] = Counter()
    failed_steps: Counter[int] = Counter()
    with gzip.open(series, "rt", encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            metric = row["metric_name"]
            at_ms = int(row["timestamp"]) - origin_ms
            value = float(row["metric_value"])
            if metric == "http_req_duration" and row["name"] == "post_tickets":
                bucket = int((at_ms - value) // (BUCKET_S * 1000))
                latencies[bucket].append(value)
                (accepted if row["status"] == "202" else refused)[bucket] += 1
            elif metric == "step_failed":
                failed_steps[at_ms // (BUCKET_S * 1000)] += int(value)
    if not latencies and not failed_steps:
        raise SystemExit("qa52_series: no POST /tickets in the series file")
    rows = []
    for bucket in range(max([*latencies, *failed_steps]) + 1):
        values = sorted(latencies[bucket])
        rows.append(
            {
                "t_s": bucket * BUCKET_S,
                "posts_sent": len(values),
                "intake_202": accepted[bucket],
                "intake_non_202": refused[bucket],
                "intake_p50_ms": round(percentile(values, 50), 1) if values else "",
                "intake_p95_ms": round(percentile(values, 95), 1) if values else "",
                "intake_max_ms": round(values[-1], 1) if values else "",
                "upload_failed": failed_steps[bucket],
            }
        )
    return rows


def write_csv(path: Path, fields: list[str], rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def series_command(args: argparse.Namespace) -> None:
    events = read_events(args.events)
    origin_ms = next(e["start_ms"] for e in events if e["event"] == "k6_start")

    def since_start(moment: int | None) -> float | str:
        return "" if moment is None else round((moment - origin_ms) / 1000, 2)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    write_csv(
        args.out_dir / f"{args.run}-events.csv",
        ["event", "planned_s", "start_s", "end_s", "ok"],
        [
            {
                "event": e["event"],
                "planned_s": e["planned_s"],
                "start_s": since_start(e["start_ms"]),
                "end_s": since_start(e["end_ms"]),
                "ok": e["ok"],
            }
            for e in events
        ],
    )
    rows = aggregate(args.series, origin_ms)
    write_csv(args.out_dir / f"{args.run}-series.csv", SERIES_FIELDS, rows)
    totals = {f: sum(r[f] for r in rows) for f in ("posts_sent", "intake_202", "intake_non_202")}
    print(f"series: {len(rows)} buckets of {BUCKET_S} s, {totals}")


# ---------------------------------------------------------------- evidence
def output_of(*command: str) -> str | None:
    """First line a tool prints, or ``None`` when it fails."""
    try:
        done = subprocess.run(  # noqa: S603 - fixed commands
            command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=30
        )
    except OSError, subprocess.TimeoutExpired:
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def run_header(args: argparse.Namespace) -> dict[str, Any]:
    stamp, mode = args.run.split("-")[1:3]
    started = datetime.strptime(stamp, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
    changed = output_of("git", "status", "--porcelain", "--", ".", ":!docs") or ""
    header = {
        "run": args.run,
        "started_at": started.isoformat().replace("+00:00", "Z"),
        "mode": mode,
        "commit": output_of("git", "rev-parse", "--short", "HEAD"),
        "uncommitted_code_changes": bool(changed),
        "k6": (output_of("k6", "version") or "").splitlines()[0:1],
        "docker": output_of(
            "docker", "info", "--format", "{{.ServerVersion}}, {{.NCPU}} CPU, {{.MemTotal}} bytes"
        ),
        "rate_per_min": args.rate,
        "duration": args.duration,
        "faults_planned_s": None,
    }
    header["k6"] = header["k6"][0] if header["k6"] else None
    if args.faults:
        names = ("kill", "start", "pause", "unpause")
        times = map(int, args.faults.split(","))
        header["faults_planned_s"] = dict(zip(names, times, strict=True))
    if laptop := os.environ.get("CP_LAPTOP"):
        header["laptop"] = laptop
    return header


def number(text: str) -> int | float | str:
    for kind in (int, float):
        try:
            return kind(text)
        except ValueError:
            continue
    return text


def verifier_numbers(text: str) -> dict[str, Any] | None:
    """The ``VERIFY`` line, the queued -> final quantiles and the named checks."""
    line = next((x for x in reversed(text.splitlines()) if x.startswith("VERIFY ")), None)
    if line is None:
        return None
    numbers: dict[str, Any] = {
        key: number(value) for key, value in (part.split("=", 1) for part in line.split()[1:])
    }
    if found := re.search(
        r"queued -> final: med ([\d.]+) s, p95 ([\d.]+) s, p99 ([\d.]+) s, max ([\d.]+) s "
        r"\((\d+) receipts > 5 s\)",
        text,
    ):
        med, p95, p99, longest, over = found.groups()
        numbers["queued_to_final_s"] = {
            "med": float(med),
            "p95": float(p95),
            "p99": float(p99),
            "max": float(longest),
            "receipts_over_5_s": int(over),
        }
    if found := re.search(r"receipts by status: (.+)", text):
        pairs = (part.split("=") for part in found[1].split(", "))
        numbers["receipts"] = {status: int(count) for status, count in pairs}
    if found := re.search(r"tickets created in window: (\d+)", text):
        numbers["tickets_created"] = int(found[1])
    checks = re.findall(r"^  (PASS|FAIL)  (\(.+)$", text, re.MULTILINE)
    numbers["checks"] = {name: result for result, name in checks}
    return numbers


RUNS_HEADER = """# QA 5.2 runs

One row per run, added by `tests/load/run-qa52.sh --evidence`; failed runs stay in the table.

| Run (UTC) | Mode | Commit | Sent | Lost | Failed | Queued left | Dup. tickets | Step failed \
| Availability | Intake p95 | Drain | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
"""


def append_row(out_dir: Path, body: dict[str, Any]) -> None:
    header, summary, verifier = body["run"], body["summary"] or {}, body["verifier"] or {}

    def cell(value: Any, unit: str = "") -> str:
        return "n/a" if value is None else f"{value}{unit}"

    answered = summary.get("intake_202", 0) + summary.get("intake_non_202", 0)
    if not answered:  # k6 reports 100 % and 0 ms when nothing was sent
        summary = {k: v for k, v in summary.items() if k == "step_failed"}
    p95 = (summary.get("intake_latency_ms") or {}).get("p95")
    mode = "no faults"
    if header["faults_planned_s"]:
        mode = "faults " + "/".join(str(t) for t in header["faults_planned_s"].values()) + " s"
    cells = [
        f"[{header['run'].split('-')[1]}]({header['run']}.json)",
        f"{header['rate_per_min']}/min, {header['duration']}, {mode}",
        cell(header["commit"]) + (" + changes" if header["uncommitted_code_changes"] else ""),
        cell(verifier.get("sent", summary.get("intake_202"))),
        *(cell(verifier.get(k)) for k in ("lost", "failed", "queued_left", "dup_tickets")),
        cell(summary.get("step_failed")),
        cell(summary.get("availability_pct"), " %"),
        cell(None if p95 is None else round(p95, 1), " ms"),
        cell(verifier.get("drain_s"), " s"),
        "PASS" if body["passed"] else "**FAIL**",
    ]
    path = out_dir / "runs.md"
    text = path.read_text(encoding="utf-8") if path.exists() else RUNS_HEADER
    path.write_text(text + "| " + " | ".join(cells) + " |\n", encoding="utf-8", newline="\n")


def evidence_command(args: argparse.Namespace) -> None:
    summary = None
    if args.summary.exists():
        summary = json.loads(args.summary.read_text(encoding="utf-8"))
    verify = args.verify.read_text(encoding="utf-8") if args.verify.exists() else ""
    body = {
        "run": run_header(args),
        "verdict": args.verdict,
        "passed": args.verdict.startswith("QA 5.2: PASS"),
        "summary": summary,
        "verifier": verifier_numbers(verify),
        "verifier_output": verify.splitlines(),
    }
    args.out_dir.mkdir(parents=True, exist_ok=True)
    text = redact(json.dumps(body, indent=2, ensure_ascii=False))
    path = args.out_dir / f"{args.run}.json"
    path.write_text(text + "\n", encoding="utf-8", newline="\n")
    append_row(args.out_dir, body)
    print(f"evidence: {path.name}, runs.md")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):  # a cp1252 Windows console
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="QA 5.2 evidence files")
    commands = parser.add_subparsers(dest="command", required=True)
    series = commands.add_parser("series")
    series.add_argument("--series", type=Path, required=True)
    series.add_argument("--events", type=Path, required=True)
    evidence = commands.add_parser("evidence")
    evidence.add_argument("--rate", type=int, required=True)
    evidence.add_argument("--duration", required=True)
    evidence.add_argument("--faults", help="K,S,P,U in seconds")
    evidence.add_argument("--summary", type=Path, required=True)
    evidence.add_argument("--verify", type=Path, required=True)
    evidence.add_argument("--verdict", required=True)
    for command in (series, evidence):
        command.add_argument("--run", required=True, help="qa52-<UTC stamp>-<faults|nofaults>")
        command.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "series":
        series_command(args)
    else:
        evidence_command(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
