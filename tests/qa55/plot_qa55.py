"""QA 5.5 graphs (P7-03 R3), drawn from the committed evidence files only:

    uv run --with matplotlib python tests/qa55/plot_qa55.py [--dir docs/m3/qa/qa55]

Reads ``qa55-*.json`` and, for each, the QA 5.2 series of the same k6 run in ``load/``. Writes
1600 x 900 PNG files to ``graphs/``:

* ``qa55-timeline-<run>.png``: the steps from GO (department, category, crew, member, citizen sees
  the category, report ACCEPTED, assigned) with the 60 s cache window from the category's creation,
  over the intake throughput and p95 of the same 10-minute load;
* ``qa55-restarts.png``: every container, ``RestartCount`` before/after and ``StartedAt``
  unchanged, per run.

Runs labelled ``rehearsal`` (``--api-mode``) are named "Rehearsal"; ``automated`` runs
(``--auto-go``, a Playwright-driven console) "Automated run n"; only human runs are "Run n".
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt

EVIDENCE = Path(__file__).resolve().parents[2] / "docs" / "m3" / "qa" / "qa55"
BUCKET_S = 5
CACHE_TTL_S = 60
P95_TARGET_MS = 500

# The P7-02 palette: blue / orange / aqua stay apart for every common colour blindness.
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, MUTED, GRID, FAIL = "#191919", "#666666", "#e4e4e4", "#b3261e"
PASS_BG, FAIL_BG = "#d9f2ea", "#f9dedc"

STEPS = (  # (mark in times_epoch_ms, label, marker)
    ("department_seen_ms", "Department visible (manager)", "o"),
    ("category_seen_ms", "Category visible (manager)", "s"),
    ("crew_seen_ms", "Crew visible (manager)", "D"),
    ("member_seen_ms", "Member added", "^"),
    ("citizen_category_seen_ms", "Category visible to citizen", "P"),
    ("report_accepted_ms", "Report ACCEPTED", "X"),
    ("assigned_seen_ms", "Report assigned to new crew", "v"),
)

plt.rcParams.update(
    {
        "font.size": 13,
        "axes.edgecolor": MUTED,
        "axes.labelcolor": INK,
        "axes.titleweight": "bold",
        "xtick.color": INK,
        "ytick.color": INK,
        "axes.grid": True,
        "grid.color": GRID,
    }
)


def labels(runs: list[dict[str, Any]]) -> dict[str, str]:
    names: dict[str, str] = {}
    counts = {"automated": 0, "evidence": 0}
    for body in runs:
        run = body["run"]
        if run["kind"] == "rehearsal":
            names[run["run"]] = "Rehearsal"
        else:
            counts[run["kind"]] += 1
            prefix = "Automated run" if run["kind"] == "automated" else "Run"
            names[run["run"]] = f"{prefix} {counts[run['kind']]}"
    return names


def read_series(path: Path) -> list[dict[str, float]]:
    with path.open(encoding="utf-8", newline="") as file:
        return [
            {k: float(v) if v else float("nan") for k, v in row.items()}
            for row in csv.DictReader(file)
        ]


def timeline(body: dict[str, Any], name: str, folder: Path, out: Path) -> Path:
    marks = body["times_epoch_ms"]
    go, k6 = marks["go_ms"], marks["k6_start_ms"]
    offset = (go - k6) / 1000  # series t_s is from the k6 start
    series = read_series(folder / "load" / f"{body['run']['k6_run']}-series.csv")

    fig, (top, mid, low) = plt.subplots(
        3, 1, figsize=(16, 9), dpi=100, sharex=True, height_ratios=(1.4, 1, 1)
    )
    kind = {
        "rehearsal": " (--api-mode, not evidence)",
        "automated": " — automated console run (Playwright), no human operator",
    }.get(body["run"]["kind"], "")
    fig.suptitle(
        f"QA 5.5 {name}{kind}: new department, category, crew under 300 reports/min "
        f"— {body['run']['date_utc']}",
        fontweight="bold",
    )

    # steps
    if "category_seen_ms" in marks:
        start = (marks["category_seen_ms"] - go) / 1000
        for ax in (top, mid, low):
            ax.axvspan(start, start + CACHE_TTL_S, color=ORANGE, alpha=0.12, lw=0)
        top.text(start + 1, -0.55, "60 s category cache from creation (D5-2)", color=ORANGE)
    for i, (key, _label, marker) in enumerate(STEPS):
        y = len(STEPS) - 1 - i
        if key in marks:
            x = (marks[key] - go) / 1000
            top.plot([0, x], [y, y], color=BLUE, lw=2)
            top.plot(x, y, marker=marker, color=BLUE, ms=11, ls="")
            top.annotate(f"{x:.0f} s", (x, y), xytext=(8, -4), textcoords="offset points")
        else:
            top.text(1, y, "not reached", color=FAIL, va="center")
    top.set_yticks(range(len(STEPS)), [s[1] for s in reversed(STEPS)])
    top.set_ylim(-0.7, len(STEPS) - 0.1)
    top.axvline(0, color=INK, lw=1.5)
    top.text(0, len(STEPS) - 0.3, " GO", fontweight="bold")
    top.set_title("Steps, seconds from GO", loc="left", fontsize=13)

    t = [r["t_s"] - offset for r in series]
    mid.step(
        t,
        [r["posts_sent"] * 60 / BUCKET_S for r in series],
        where="post",
        color=BLUE,
        label="POST /tickets sent (per min)",
    )
    mid.step(
        t,
        [r["intake_non_202"] * 60 / BUCKET_S for r in series],
        where="post",
        color=FAIL,
        ls="--",
        label="non-202 answers (per min)",
    )
    mid.set_ylabel("requests / min")
    mid.legend(loc="lower right", frameon=False)
    mid.set_title("Intake throughput (5 s buckets)", loc="left", fontsize=13)

    low.plot(t, [r["intake_p95_ms"] for r in series], color=AQUA, marker=".", label="intake p95")
    low.plot(t, [r["intake_p50_ms"] for r in series], color=BLUE, ls=":", label="intake p50")
    low.axhline(P95_TARGET_MS, color=FAIL, ls="--", lw=1)
    low.text(t[0], P95_TARGET_MS * 1.05, "500 ms intake target (QA 5.2)", color=FAIL)
    low.set_yscale("log")
    low.set_ylabel("latency, ms (log)")
    low.set_xlabel("seconds from GO (negative = load before the operator started)")
    low.legend(loc="upper right", frameon=False)
    low.set_title("Intake latency per 5 s", loc="left", fontsize=13)
    for ax in (mid, low):
        ax.axvline(0, color=INK, lw=1.5)

    fig.tight_layout()
    path = out / f"qa55-timeline-{name.lower().replace(' ', '')}.png"
    fig.savefig(path)
    plt.close(fig)
    return path


def restarts(runs: list[dict[str, Any]], names: dict[str, str], out: Path) -> Path:
    containers = sorted({r["container"] for body in runs for r in body["restarts"]})
    columns = [names[body["run"]["run"]] for body in runs]
    fig, ax = plt.subplots(figsize=(16, 9), dpi=100)
    ax.axis("off")
    fig.suptitle(
        "QA 5.5: container restarts during the exercise (docker inspect, before vs after)",
        fontweight="bold",
    )
    cells, colours = [], []
    for container in containers:
        row, tint = [container.removeprefix("citypulse-")], ["white"]
        for body in runs:
            item = next((r for r in body["restarts"] if r["container"] == container), None)
            if item is None:
                row.append("—")
                tint.append("white")
                continue
            ok = item["restarts"] == 0 and item["started_at_unchanged"]
            mark = "✓" if item["started_at_unchanged"] else "✗ changed"
            row.append(
                f"{item['restart_count_before']} → {item['restart_count_after']}   StartedAt {mark}"
            )
            tint.append(PASS_BG if ok else FAIL_BG)
        cells.append(row)
        colours.append(tint)
    table = ax.table(
        cellText=cells,
        colLabels=["container", *(f"{c}\nRestartCount before → after" for c in columns)],
        cellColours=colours,
        bbox=(0.02, 0.1, 0.96, 0.8),
        cellLoc="center",
    )
    table.auto_set_font_size(False)
    table.set_fontsize(10)
    for (row, _col), cell in table.get_celld().items():
        if row == 0:  # two-line column titles
            cell.set_height(cell.get_height() * 2)
    totals = ", ".join(
        f"{names[b['run']['run']]}: {len(b['measures']['containers_changed'])} changed"
        for b in runs
    )
    ax.text(
        0.5,
        0.02,
        f"Containers restarted or re-created — {totals}",
        ha="center",
        transform=ax.transAxes,
        color=INK,
    )
    path = out / "qa55-restarts.png"
    fig.savefig(path)
    plt.close(fig)
    return path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dir", type=Path, default=EVIDENCE)
    folder = parser.parse_args().dir
    runs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("qa55-*.json"))]
    if not runs:
        print(f"plot_qa55: no qa55-*.json in {folder}", file=sys.stderr)
        return 1
    out = folder / "graphs"
    out.mkdir(exist_ok=True)
    names = labels(runs)
    for body in runs:
        print(timeline(body, names[body["run"]["run"]], folder, out).name)
    print(restarts(runs, names, out).name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
