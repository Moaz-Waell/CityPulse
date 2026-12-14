"""QA 5.2 graphs (P7-02 R3), drawn from the committed evidence files only:

    uv run --with matplotlib python tests/load/plot_qa52.py [--dir docs/m3/qa/qa52]

Reads ``qa52-*.json`` and their ``-series.csv`` / ``-events.csv``; writes 1600 x 900 PNG files to
``graphs/``. The runs with faults are "Run 1", "Run 2", … in time order, the others "Baseline".
``tests/resilience/plot_resilience.py`` reuses the drawing helpers.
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
from matplotlib.axes import Axes
from matplotlib.figure import Figure

EVIDENCE = Path(__file__).resolve().parents[2] / "docs" / "m3" / "qa" / "qa52"
BUCKET_S = 5

# Blue / orange / aqua stay apart for every common colour blindness; markers and line styles differ
# too, so no series is told by colour alone.
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, MUTED, GRID, FAIL = "#191919", "#666666", "#e4e4e4", "#b3261e"
NEUTRAL = "#8f8f8f"
BLUES = (
    "#a9cdf5",
    "#6aa8ec",
    "#257de0",
    "#0f4c94",
)  # one hue, light to dark: med < p95 < p99 < max
WORKER_BAND, DATABASE_BAND = ("#f47230", "//"), ("#6a4ce2", "\\\\")

plt.rcParams.update(
    {
        "font.size": 15,
        "text.color": INK,
        "axes.labelcolor": INK,
        "axes.edgecolor": NEUTRAL,
        "axes.axisbelow": True,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "xtick.color": MUTED,
        "ytick.color": MUTED,
        "hatch.linewidth": 0.6,
    }
)


# ---------------------------------------------------------------- drawing helpers
def new_figure(title: str, subtitle: str, columns: int = 1) -> tuple[Figure, Any]:
    fig, axes = plt.subplots(1, columns, figsize=(16, 9), dpi=100)
    fig.subplots_adjust(left=0.07, right=0.97, top=0.80, bottom=0.10)
    fig.text(0.07, 0.945, title, fontsize=22, fontweight="bold")
    fig.text(0.07, 0.905, subtitle, fontsize=14, color=MUTED)
    for ax in [axes] if columns == 1 else axes:
        ax.grid(axis="y", color=GRID, linewidth=1)
    return fig, axes


def band(ax: Axes, start: float, end: float, text: str, style: tuple[str, str]) -> None:
    """A shaded fault window with its name above the plot."""
    colour, hatch = style
    ax.axvspan(start, end, facecolor=colour, alpha=0.10, linewidth=0)
    ax.axvspan(start, end, facecolor="none", edgecolor=colour, alpha=0.25, hatch=hatch, linewidth=0)
    ax.annotate(
        text,
        ((start + end) / 2, 1.0),
        xycoords=("data", "axes fraction"),
        xytext=(0, 5),
        textcoords="offset points",
        ha="center",
        va="bottom",
        fontsize=13,
    )


def limit(ax: Axes, value: float, text: str) -> None:
    """A labelled target line."""
    ax.axhline(value, color=MUTED, linewidth=1.5, linestyle=(0, (6, 4)))
    ax.annotate(
        text,
        (1.0, value),
        xycoords=("axes fraction", "data"),
        xytext=(-4, 5),
        textcoords="offset points",
        ha="right",
        va="bottom",
        fontsize=13,
        color=MUTED,
    )


def legend(ax: Axes, columns: int = 4) -> None:
    ax.legend(
        loc="lower left",
        bbox_to_anchor=(-0.005, 1.04),
        ncols=columns,
        frameon=False,
        fontsize=13,
        borderaxespad=0,
    )


def save(fig: Figure, folder: Path, name: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    fig.savefig(folder / name, facecolor="white", metadata={"Software": None})
    plt.close(fig)
    print(f"wrote graphs/{name}")


# ---------------------------------------------------------------- data
def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def load_runs(folder: Path) -> list[dict[str, Any]]:
    """Every run with a JSON file, oldest first, each with a ``label`` and a file ``slug``."""
    runs = []
    for path in sorted(folder.glob("qa52-*.json")):
        runs.append(json.loads(path.read_text(encoding="utf-8")))
    baselines = [r for r in runs if not r["run"]["faults_planned_s"]]
    faulted = [r for r in runs if r["run"]["faults_planned_s"]]
    for i, run in enumerate(faulted, start=1):
        run["label"], run["slug"] = f"Run {i}", f"run{i}"
    for i, run in enumerate(baselines, start=1):
        more = len(baselines) > 1
        run["label"] = f"Baseline {i}" if more else "Baseline"
        run["slug"] = f"baseline{i}" if more else "baseline"
    for run in runs:
        name = run["run"]["run"]
        series, faults = folder / f"{name}-series.csv", folder / f"{name}-events.csv"
        run["series"] = read_csv(series) if series.exists() else []
        run["events"] = {row["event"]: row for row in read_csv(faults)} if faults.exists() else {}
    return [*faulted, *baselines]


def subtitle(run: dict[str, Any]) -> str:
    header = run["run"]
    return (
        f"{run['label']} ({header['started_at']}, commit {header['commit']}): "
        f"{header['rate_per_min']} reports/min for {header['duration']}, "
        f"{'PASS' if run['passed'] else 'FAIL'}"
    )


def commits(runs: list[dict[str, Any]]) -> str:
    return ", ".join(sorted({str(r["run"]["commit"]) for r in runs}))


def fault_bands(ax: Axes, events: dict[str, dict[str, str]]) -> None:
    if "kill" in events:
        down = float(events["kill"]["start_s"]), float(events["start"]["end_s"])
        band(ax, *down, "worker down", WORKER_BAND)
        paused = float(events["pause"]["end_s"]), float(events["unpause"]["end_s"])
        band(ax, *paused, "PostgreSQL paused", DATABASE_BAND)


def middles(rows: list[dict[str, str]]) -> list[float]:
    return [float(r["t_s"]) + BUCKET_S / 2 for r in rows]


def time_axis(ax: Axes, rows: list[dict[str, str]]) -> None:
    ax.set_xlim(0, float(rows[-1]["t_s"]) + BUCKET_S)
    ax.set_xlabel("Seconds since k6 started")


# ---------------------------------------------------------------- graphs
def throughput(run: dict[str, Any], out: Path) -> None:
    rows = run["series"]
    fig, ax = new_figure("QA 5.2: reports sent and accepted per 5 s", subtitle(run))
    fault_bands(ax, run["events"])
    x = middles(rows)
    sent, accepted = ([int(r[k]) for r in rows] for k in ("posts_sent", "intake_202"))
    ax.bar(x, sent, width=BUCKET_S * 0.86, color="#a9cdf5", label="reports sent")
    ax.plot(
        x, accepted, color="#0f4c94", linewidth=2, marker="o", markersize=5, label="202 answers"
    )
    refused = [(t, int(r["intake_non_202"])) for t, r in zip(x, rows, strict=True)]
    refused = [point for point in refused if point[1]]
    if refused:
        times, counts = zip(*refused, strict=True)
        ax.scatter(times, counts, color=FAIL, marker="X", s=110, zorder=5, label="non-202 answers")
    else:
        ax.plot([], [], color=FAIL, marker="X", linestyle="", label="non-202 answers: none")
    per_bucket = run["run"]["rate_per_min"] * BUCKET_S / 60
    limit(ax, per_bucket, f"target {run['run']['rate_per_min']}/min = {per_bucket:g} per 5 s")
    ax.set_ylim(0, max([*sent, per_bucket]) * 1.2)
    ax.set_ylabel("Reports per 5 s")
    time_axis(ax, rows)
    legend(ax)
    save(fig, out, f"qa52-throughput-{run['slug']}.png")


def latency(run: dict[str, Any], out: Path) -> None:
    rows = [r for r in run["series"] if r["intake_p50_ms"]]
    fig, ax = new_figure("QA 5.2: POST /tickets answer time per 5 s", subtitle(run))
    fault_bands(ax, run["events"])
    x = middles(rows)
    p50, p95 = ([float(r[k]) for r in rows] for k in ("intake_p50_ms", "intake_p95_ms"))
    ax.plot(x, p95, color=ORANGE, linewidth=2, marker="s", markersize=6, label="p95")
    ax.plot(x, p50, color=BLUE, linewidth=2, marker="o", markersize=6, label="p50")
    limit(ax, 500, "target: p95 of the run < 500 ms")
    ax.set_ylim(0, max(600, *(v * 1.1 for v in p95)))
    ax.set_ylabel("Answer time (ms)")
    time_axis(ax, rows)
    legend(ax)
    save(fig, out, f"qa52-latency-{run['slug']}.png")


def queue_to_final(runs: list[dict[str, Any]], out: Path) -> None:
    runs = [r for r in runs if (r["verifier"] or {}).get("queued_to_final_s")]
    fig, ax = new_figure(
        "QA 5.2: time from 202 (QUEUED) to the final receipt",
        f"Quantiles over all receipts of a run, from the verifier. Commit {commits(runs)}",
    )
    names = {"med": "median", "p95": "p95", "p99": "p99", "max": "slowest"}
    for i, (key, name) in enumerate(names.items()):
        x = [n + (i - 1.5) * 0.2 for n in range(len(runs))]
        values = [r["verifier"]["queued_to_final_s"][key] for r in runs]
        bars = ax.bar(x, values, width=0.18, color=BLUES[i], label=name)
        ax.bar_label(bars, fmt="%.1f", padding=3, fontsize=13)
    ax.set_xticks(range(len(runs)), [r["label"] for r in runs], color=INK)
    ax.set_ylabel("Seconds")
    ax.margins(y=0.12)
    legend(ax)
    save(fig, out, "qa52-queue-to-final.png")


def side_by_side(runs: list[dict[str, Any]], out: Path) -> None:
    runs = [r for r in runs if r["summary"] and r["verifier"]]
    fig, axes = new_figure(
        "QA 5.2: the runs side by side",
        f"{runs[0]['run']['rate_per_min']} reports/min for {runs[0]['run']['duration']}. "
        "Blue: worker killed, then PostgreSQL paused. Grey: no faults. "
        f"Commit {commits(runs)}",
        columns=5,
    )
    fig.subplots_adjust(wspace=0.38, left=0.05, right=0.985, top=0.78)
    colours = [NEUTRAL if r["label"].startswith("Baseline") else BLUE for r in runs]
    labels = [r["label"] for r in runs]
    panels: list[tuple[str, list[float], str]] = [
        ("Reports accepted (202)", [r["verifier"]["sent"] for r in runs], "%d"),
        ("Lost reports", [r["verifier"]["lost"] for r in runs], "%d"),
        ("Intake availability (%)", [r["summary"]["availability_pct"] for r in runs], "%g"),
        ("Intake p95 (ms)", [r["summary"]["intake_latency_ms"]["p95"] for r in runs], "%.0f"),
        ("Drain after k6 (s)", [r["verifier"]["drain_s"] for r in runs], "%.1f"),
    ]
    for ax, (name, values, form) in zip(axes, panels, strict=True):
        ax.set_title(name, fontsize=15, pad=14, loc="left")
        if name.startswith("Intake availability"):  # a zoomed scale, so points and not bars
            ax.scatter(range(len(runs)), values, color=colours, s=110, zorder=3)
            for i, value in enumerate(values):
                ax.annotate(
                    form % value,
                    (i, value),
                    (0, 10),
                    textcoords="offset points",
                    ha="center",
                    fontsize=13,
                )
            ax.set_ylim(min([99.8, *values]) - 0.02, 100.03)
            limit(ax, 99.9, "target ≥ 99.9 %")
            ax.ticklabel_format(useOffset=False)
        else:
            bars = ax.bar(range(len(runs)), values, width=0.55, color=colours)
            ax.bar_label(bars, fmt=form, padding=3, fontsize=13)
            ax.axhline(0, color=NEUTRAL, linewidth=1)
        if name.startswith("Intake p95"):
            limit(ax, 500, "target < 500")
            ax.set_ylim(0, max(580, *(v * 1.15 for v in values)))
        elif name.startswith("Lost"):
            ax.set_ylim(0, max(5, *(v * 1.2 for v in values)))
            ax.text(
                0.98,
                0.97,
                "target 0",
                transform=ax.transAxes,
                ha="right",
                va="top",
                fontsize=13,
                color=MUTED,
            )
        elif name.startswith("Drain"):
            ax.set_ylim(min([-2, *(v * 1.2 for v in values)]), max([5, *(v * 1.2 for v in values)]))
        ax.set_xlim(-0.6, len(runs) - 0.4)
        ax.set_xticks(range(len(runs)), labels, rotation=35, ha="right", color=INK, fontsize=13)
    save(fig, out, "qa52-runs.png")


def main() -> int:
    parser = argparse.ArgumentParser(description="QA 5.2 graphs")
    parser.add_argument("--dir", type=Path, default=EVIDENCE, help="folder with the evidence files")
    folder = parser.parse_args().dir
    runs = load_runs(folder)
    if not runs:
        print(f"no qa52-*.json in {folder.name}/", file=sys.stderr)
        return 1
    out = folder / "graphs"
    for run in runs:
        if run["series"]:
            throughput(run, out)
            latency(run, out)
    queue_to_final(runs, out)
    side_by_side(runs, out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
