"""Web E2E graph and table (P7-04), from the committed run files only:

    uv run --with matplotlib python docs/m3/qa/web-e2e/plot_web_e2e.py

Reads ``web-e2e-*.json`` next to this script and writes ``runs.csv`` (one line per full run) and
``graphs/web-e2e-sos-to-row.png`` (1600 x 900): per run, the time from the SOS ``201`` and from
sending the SOS until the alert row is visible on the dispatcher console, with the 1 s target.
The two measures differ in colour (blue, orange; colour-blind safe) and in marker shape.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

HERE = Path(__file__).resolve().parent
GRAPHS = HERE / "graphs"
OFFICIAL = 3  # the last three runs are the official set
TARGET_MS = 1000
INK, MUTED, GRID, SURFACE, BAND = "#191919", "#666666", "#e4e4e4", "#ffffff", "#f0f0f0"
BLUE, ORANGE = "#2a78d6", "#eb6834"

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 15,
        "text.color": INK,
        "axes.labelcolor": INK,
        "axes.edgecolor": MUTED,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "axes.axisbelow": True,
        "grid.color": GRID,
        "xtick.color": MUTED,
        "ytick.color": MUTED,
        "figure.facecolor": SURFACE,
        "axes.facecolor": SURFACE,
        "legend.frameon": False,
    }
)


def load() -> list[dict[str, Any]]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(HERE.glob("web-e2e-*.json"))]


def write_csv(runs: list[dict[str, Any]]) -> None:
    with (HERE / "runs.csv").open("w", encoding="utf-8", newline="\n") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(
            ["run", "stamp", "commit", "status", "passed", "tests", "duration_s", "sos_201_ms",
             "sos_201_to_row_ms", "sos_sent_to_row_ms", "logins", "logins_peak_10s",
             "logins_peak_60s", "openfreemap_errors", "official"]
        )
        for i, run in enumerate(runs, start=1):
            sos = run["measured"][0]
            writer.writerow(
                [i, run["run"], run["commit"], run["status"],
                 sum(t["outcome"] == "passed" for t in run["tests"]), len(run["tests"]),
                 run["duration_s"], sos["sos_201_ms"], sos["ms"], sos["sent_to_row_ms"],
                 run["logins"]["total"], run["logins"]["peak_10s"], run["logins"]["peak_60s"],
                 len(run["openfreemap_errors"]), "yes" if i > len(runs) - OFFICIAL else ""]
            )


def plot(runs: list[dict[str, Any]]) -> None:
    n = len(runs)
    xs = list(range(1, n + 1))
    fig, ax = plt.subplots(figsize=(16, 9), layout="constrained")
    ax.axvspan(n - OFFICIAL + 0.5, n + 0.5, color=BAND, zorder=0)
    ax.text(n - OFFICIAL + 0.6, 600, "official runs", color=MUTED, fontsize=14)
    ax.plot(xs, [r["measured"][0]["sent_to_row_ms"] for r in runs], color=ORANGE, marker="s",
            markersize=9, linewidth=1.6, label="SOS sent → row visible")
    ax.plot(xs, [r["measured"][0]["ms"] for r in runs], color=BLUE, marker="o", markersize=9,
            linewidth=1.6, label="SOS 201 → row visible")
    for x, run in zip(xs, runs):
        if run["status"] != "passed":
            ax.annotate("failed", (x, 7), ha="center", color=MUTED, fontsize=12)
    ax.axhline(TARGET_MS, color=INK, linewidth=1.6, linestyle=":")
    ax.text(n + 0.4, TARGET_MS * 1.06, "target: alert visible < 1 s", ha="right", color=INK, fontsize=13)
    ax.set_yscale("log")
    ax.set_ylim(5, 2000)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
    ax.set_xticks(xs)
    ax.set_xlim(0.5, n + 0.5)
    ax.set_xlabel("Full run of the suite (in order, 14–15 Dec 2026)")
    ax.set_ylabel("Time until the alert row is visible (ms, log scale)")
    ax.set_title("Web E2E: one panic SOS per run, seen on the open dispatcher console", loc="left")
    ax.legend(loc="upper left", bbox_to_anchor=(0, 0.86))
    GRAPHS.mkdir(exist_ok=True)
    fig.savefig(GRAPHS / "web-e2e-sos-to-row.png", dpi=100, metadata={"Software": None})
    plt.close(fig)


if __name__ == "__main__":
    all_runs = load()
    write_csv(all_runs)
    plot(all_runs)
    print(f"{len(all_runs)} runs -> runs.csv, graphs/web-e2e-sos-to-row.png")
