"""QA 5.1 graphs (P7-01 R6), from the committed JSON only:

    uv run --with matplotlib python tests/load/plot_qa51.py

Reads ``docs/m3/qa/qa51/qa51-*-R[12].json`` and writes four PNGs (1600 x 900) to ``graphs/`` and
``runs.csv`` (one line per run). Colour = mode (blue R1, orange R2; checked for colour-blind
readers); line style or lightness = run or percentile, so nothing depends on colour alone.
"""

from __future__ import annotations

import csv
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

ROOT = Path(__file__).resolve().parents[2]
FOLDER = Path(os.environ.get("QA51_EVIDENCE_DIR") or ROOT / "docs" / "m3" / "qa" / "qa51")
GRAPHS = FOLDER / "graphs"

INK, MUTED, GRID, SURFACE = "#191919", "#666666", "#e4e4e4", "#ffffff"
COLOR = {"R1": "#2a78d6", "R2": "#eb6834"}
NAME = {"R1": "R1 normal", "R2": "R2 busy (300 civic reports/min)"}
RECEIPT_LIMIT, ALERT_LIMIT = 500, 1000
LOG_TICKS = [2, 5, 10, 20, 50, 100, 200, 500, 1000]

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

Run = dict[str, Any]


def load() -> list[Run]:
    runs = []
    counter = {"R1": 0, "R2": 0}
    for file in sorted(FOLDER.glob("qa51-*-R[12].json")):
        data = json.loads(file.read_text(encoding="utf-8"))
        label = data["run"]["label"]
        counter[label] += 1
        data["name"] = f"{label} #{counter[label]}"
        runs.append(data)
    if min(counter.values()) == 0:
        raise SystemExit(f"need at least one R1 and one R2 run in {FOLDER}")
    return runs


def receipts(run: Run) -> list[float]:
    return sorted(row["receipt_ms"] for row in run["rows"])


def alerts(run: Run, who: str) -> list[float]:
    return sorted(row[f"{who}_ms"] for row in run["rows"] if row[f"{who}_ms"] is not None)


def best_and_worst(runs: list[Run], label: str, p99: Any) -> list[tuple[Run, str, str]]:
    """``(run, word, line style)`` by p99, so a run with a few slow requests counts as the worst
    even when its p95 is good. One entry when the mode has a single run."""
    ordered = sorted((r for r in runs if r["run"]["label"] == label), key=p99)
    picked = [(ordered[0], "best", "-"), (ordered[-1], "worst", "--")]
    return picked if len(ordered) > 1 else [(ordered[0], "only run", "-")]


def cdf(ax: Any, values: list[float], color: str, style: str, label: str) -> None:
    share = [100 * (i + 1) / len(values) for i in range(len(values))]
    ax.step(values, share, where="post", color=color, linestyle=style, linewidth=2.2, label=label)


def log_ms_axis(ax: Any, *, vertical: bool = False) -> None:
    axis = ax.yaxis if vertical else ax.xaxis
    (ax.set_yscale if vertical else ax.set_xscale)("log")
    (ax.set_ylim if vertical else ax.set_xlim)(2, 1500)
    axis.set_major_locator(matplotlib.ticker.FixedLocator(LOG_TICKS))
    axis.set_minor_locator(matplotlib.ticker.NullLocator())
    axis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))


def target_x(ax: Any, limit: int, text: str) -> None:
    ax.axvline(limit, color=INK, linewidth=1.6, linestyle=":")
    ax.text(limit * 0.96, 3, text, rotation=90, ha="right", va="bottom", color=INK, fontsize=13)


def save(fig: Any, name: str) -> None:
    GRAPHS.mkdir(parents=True, exist_ok=True)
    fig.savefig(GRAPHS / name, dpi=100, metadata={"Software": None})
    plt.close(fig)
    print(f"wrote graphs/{name}")


def receipt_cdf(runs: list[Run]) -> None:
    fig, ax = plt.subplots(figsize=(16, 9), layout="constrained")
    for label in ("R1", "R2"):
        key = lambda r: r["summary"]["receipt_ms"]["p99"]  # noqa: E731
        for run, word, style in best_and_worst(runs, label, key):
            text = f"{NAME[label]}, {word}: {run['name']} "
            s = run["summary"]["receipt_ms"]
            text += f" (p95 {s['p95']:.1f}, p99 {s['p99']:.1f} ms)"
            cdf(ax, receipts(run), COLOR[label], style, text)
    log_ms_axis(ax)
    target_x(ax, RECEIPT_LIMIT, "target: p95 < 500 ms")
    ax.axhline(95, color=MUTED, linewidth=1)
    ax.text(2.05, 95.6, "95 % of requests", color=MUTED, fontsize=13, va="bottom")
    ax.set_ylim(0, 102)
    ax.set_xlabel("SOS receipt time, POST /api/emergency/sos through the gateway (ms, log scale)")
    ax.set_ylabel("Share of SOS answered (%)")
    ax.set_title("QA 5.1: SOS receipt time, normal and busy", loc="left", fontsize=20, pad=14)
    ax.legend(loc="center right", bbox_to_anchor=(0.83, 0.4))
    save(fig, "qa51-receipt-cdf.png")


def alert_cdf(runs: list[Run]) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(16, 9), sharey=True)
    fig.subplots_adjust(left=0.06, right=0.985, top=0.86, bottom=0.21, wspace=0.06)
    for ax, who in zip(axes, ("dina", "karim"), strict=True):
        for label in ("R1", "R2"):
            key = lambda r: r["summary"]["alert_ms"]["both"]["p99"]  # noqa: E731
            for run, word, style in best_and_worst(runs, label, key):
                text = f"{NAME[label]}, {word}: {run['name']}"
                cdf(ax, alerts(run, who), COLOR[label], style, text)
        log_ms_axis(ax)
        target_x(ax, ALERT_LIMIT, "target: p95 < 1 s")
        ax.axhline(95, color=MUTED, linewidth=1)
        ax.set_ylim(0, 102)
        ax.set_title(f"Console {'1' if who == 'dina' else '2'} ({who.title()})", fontsize=16)
        ax.set_xlabel("SOS sent → alert.new on the console (ms, log scale)")
    axes[0].set_ylabel("Share of alerts received (%)")
    axes[0].text(2.05, 95.6, "95 % of alerts", color=MUTED, fontsize=13, va="bottom")
    fig.suptitle("QA 5.1: time until a dispatcher sees the alert", x=0.06, ha="left", fontsize=20)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncols=2)
    save(fig, "qa51-alert-cdf.png")


def busy_timeline(runs: list[Run]) -> None:
    run = max(
        (r for r in runs if r["run"]["label"] == "R2"),
        key=lambda r: r["summary"]["receipt_ms"]["p99"],
    )
    spike = run["run"]["civic_spike"]
    start, end = (datetime.fromisoformat(spike[k]).timestamp() for k in ("start", "end"))
    rows = [r for r in run["rows"] if r["dina_ms"] is not None and r["karim_ms"] is not None]
    at = [r["sent_ms"] / 1000 - start for r in rows]

    fig, ax = plt.subplots(figsize=(16, 9), layout="constrained")
    ax.axvspan(0, end - start, color="#f0f0f0", zorder=0)
    ax.text(3, 2.2, "civic spike: 300 reports/min", color=MUTED, fontsize=14)
    ax.scatter(
        at,
        [max(r["dina_ms"], r["karim_ms"]) for r in rows],
        s=46,
        marker="^",
        color="#00b894",
        edgecolor=SURFACE,
        linewidth=0.6,
        label="alert.new on the slower console",
    )
    ax.scatter(
        at,
        [r["receipt_ms"] for r in rows],
        s=40,
        color="#6a4ce2",  # not the R1 or R2 colour: here colour names the measure
        edgecolor=SURFACE,
        linewidth=0.6,
        label="SOS receipt",
    )
    log_ms_axis(ax, vertical=True)
    for limit, text in (
        (RECEIPT_LIMIT, "receipt target 500 ms"),
        (ALERT_LIMIT, "alert target 1 s"),
    ):
        ax.axhline(limit, color=INK, linewidth=1.6, linestyle=":")
        ax.text(end - start, limit * 0.97, text, ha="right", va="top", fontsize=13)
    ax.set_xlim(-10, end - start + 10)
    ax.set_xlabel("Time since the civic spike started (s)")
    ax.set_ylabel("Latency per SOS (ms, log scale)")
    ax.set_title(
        f"QA 5.1: every SOS of {run['name']}, the busy run with the highest receipt p99",
        loc="left",
        fontsize=20,
        pad=14,
    )
    ax.legend(loc="upper left", bbox_to_anchor=(0.06, 0.8))
    save(fig, "qa51-busy-timeline.png")


def runs_bars(runs: list[Run]) -> None:
    """Upper row: against the target. Lower row: the same bars, zoomed to the data."""
    ordered = sorted(runs, key=lambda r: r["name"])
    panels = (
        ("SOS receipt", RECEIPT_LIMIT, "target p95 < 500 ms", lambda s: s["receipt_ms"]),
        (
            "alert.new, both consoles",
            ALERT_LIMIT,
            "target p95 < 1 s",
            lambda s: s["alert_ms"]["both"],
        ),
    )
    shades = (("p50", 0.4), ("p95", 0.7), ("p99", 1.0))
    fig, axes = plt.subplots(
        2, 2, figsize=(16, 9), sharex="col", gridspec_kw={"height_ratios": [1, 1.7]}
    )
    fig.subplots_adjust(left=0.065, right=0.985, top=0.87, bottom=0.14, wspace=0.14, hspace=0.12)
    for column, (title, limit, text, pick) in enumerate(panels):
        full, zoom = axes[0][column], axes[1][column]
        for ax in (full, zoom):
            for offset, (name, alpha) in enumerate(shades):
                values = [pick(r["summary"])[name] for r in ordered]
                places = [i + (offset - 1) * 0.28 for i in range(len(ordered))]
                colors = [COLOR[r["run"]["label"]] for r in ordered]
                ax.bar(places, values, width=0.25, color=colors, alpha=alpha)
                if ax is zoom:
                    for x, value in zip(places, values, strict=True):
                        ax.annotate(
                            f"{value:.0f}",
                            (x, value),
                            textcoords="offset points",
                            xytext=(0, 4),
                            ha="center",
                            fontsize=12,
                        )
            ax.grid(axis="x", visible=False)
        full.axhline(limit, color=INK, linewidth=1.6, linestyle=":")
        full.text(len(ordered) - 0.5, limit * 0.96, text, ha="right", va="top", fontsize=13)
        full.set_ylim(0, limit * 1.08)
        zoom.margins(y=0.12)
        full.set_title(title, loc="left", fontsize=16)
        zoom.set_xticks(range(len(ordered)), [r["name"] for r in ordered], color=INK)
    axes[0][0].set_ylabel("ms, to the target")
    axes[1][0].set_ylabel("ms, zoomed")
    fig.suptitle("QA 5.1: all runs", x=0.065, ha="left", fontsize=20)
    fig.text(
        0.5,
        0.035,
        "Bars per run, left to right (light to dark): p50, p95, p99.   "
        "Blue: R1 normal.   Orange: R2 busy, 300 civic reports/min.",
        ha="center",
    )
    save(fig, "qa51-runs.png")


def write_csv(runs: list[Run]) -> None:
    with (FOLDER / "runs.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        series = ("receipt", "alert_dina", "alert_karim")
        points = ("p50", "p95", "p99", "max")
        writer.writerow(
            ["run", "stamp", "verdict", "sos", "created", "reattach_200", "non_201", "missing"]
            + [f"{name}_{p}_ms" for name in series for p in points]
        )
        for run in sorted(runs, key=lambda r: r["name"]):
            s = run["summary"]
            stats = (s["receipt_ms"], s["alert_ms"]["dina"], s["alert_ms"]["karim"])
            writer.writerow(
                [run["name"], run["run"]["stamp"], s["verdict"], s["sos"], s["created"]]
                + [s["reattach_200"], s["non_201"], sum(s["missing"].values())]
                + [values[p] for values in stats for p in points]
            )


def main() -> None:
    runs = load()
    write_csv(runs)
    receipt_cdf(runs)
    alert_cdf(runs)
    busy_timeline(runs)
    runs_bars(runs)


if __name__ == "__main__":
    main()
