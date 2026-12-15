"""Mobile E2E table and graph (P7-05), from the committed run files only:

    uv run --with matplotlib python docs/m3/qa/mobile-e2e/plot_mobile_e2e.py

Reads ``mobile-e2e-*.json`` next to this script and writes ``runs.csv`` (one line
per run, every run, failed ones included) and ``graphs/mobile-e2e-timings.png``
(1600 x 900). Two panels, one unit each (no dual axis): the civic report time
submit -> ACCEPTED (s, 30 s limit), and the SOS times (ms): hold complete ->
RECEIVED on screen, and the app's own POST /sos -> 201 (QA 5.1: 500 ms).
Colour-blind safe blue/orange, also told apart by marker shape and direct labels.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
GRAPHS = HERE / "graphs"
INK, MUTED, GRID = "#191919", "#666666", "#e4e4e4"
BLUE, ORANGE = "#2a78d6", "#eb6834"


def load() -> list[dict]:
    runs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(HERE.glob("mobile-e2e-*.json"))]
    return sorted(runs, key=lambda r: (r["flow"], r["run"]))


def value(run: dict, name: str) -> float | None:
    t = run["timings"].get(name)
    return None if t is None else float(t["value"])


def write_csv(runs: list[dict]) -> None:
    with (HERE / "runs.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["flow", "run", "commit", "status", "duration_s", "submit_to_accepted_s", "panic_to_received_ms", "app_post_sos_ms"])
        for r in runs:
            w.writerow([
                r["flow"], r["run"], r["commit"], r["status"], r["duration_s"],
                value(r, "submit_to_accepted_s") or "", value(r, "panic_to_received_ms") or "", value(r, "app_post_sos_ms") or "",
            ])


def style(ax: plt.Axes, title: str, ylabel: str) -> None:
    ax.set_title(title, loc="left", color=INK, fontsize=15, pad=12)
    ax.set_ylabel(ylabel, color=MUTED, fontsize=12)
    ax.set_xlabel("Counted run", color=MUTED, fontsize=12)
    ax.grid(axis="y", color=GRID, linewidth=1)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=11)


def plot(runs: list[dict]) -> None:
    civic = [r for r in runs if r["flow"] == "civic_report" and r["status"] == "passed"]
    sos = [r for r in runs if r["flow"] == "sos" and r["status"] == "passed"]
    GRAPHS.mkdir(exist_ok=True)
    fig, (a, b) = plt.subplots(1, 2, figsize=(16, 9), dpi=100)
    fig.suptitle("Mobile integration tests on the emulator (P7-05): timings per counted run", x=0.06, ha="left", fontsize=18, color=INK)

    xs = list(range(1, len(civic) + 1))
    ys = [value(r, "submit_to_accepted_s") for r in civic]
    a.plot(xs, ys, color=BLUE, linewidth=2, marker="o", markersize=9)
    for x, y in zip(xs, ys):
        a.annotate(f"{y:.2f} s", (x, y), textcoords="offset points", xytext=(0, 10), ha="center", color=INK, fontsize=11)
    a.axhline(30, color=MUTED, linestyle="--", linewidth=1.5)
    a.text(len(xs) + 0.4, 30, "limit 30 s", va="bottom", ha="right", color=MUTED, fontsize=11)
    a.set_ylim(0, 33)
    a.set_xticks(xs)
    a.set_xlim(0.6, len(xs) + 0.4)
    style(a, "Civic report: submit → ACCEPTED on the receipt", "Seconds")

    xs = list(range(1, len(sos) + 1))
    screen = [value(r, "panic_to_received_ms") for r in sos]
    post = [value(r, "app_post_sos_ms") for r in sos]
    b.plot(xs, screen, color=BLUE, linewidth=2, marker="o", markersize=9)
    b.plot(xs, post, color=ORANGE, linewidth=2, marker="s", markersize=9)
    b.text(len(xs) + 0.08, screen[-1], "hold complete →\nRECEIVED on screen", va="center", color=INK, fontsize=11)
    b.text(len(xs) + 0.08, post[-1], "app POST /sos\n→ 201", va="center", color=INK, fontsize=11)
    b.axhline(500, color=MUTED, linestyle="--", linewidth=1.5)
    b.text(0.65, 500, "QA 5.1: 201 < 500 ms (p95)", va="bottom", color=MUTED, fontsize=11)
    b.set_ylim(0, 1200)
    b.set_xticks(xs)
    b.set_xlim(0.6, len(xs) + 1.0)
    style(b, "SOS: panic hold → RECEIVED", "Milliseconds")

    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(GRAPHS / "mobile-e2e-timings.png")
    print("graphs/mobile-e2e-timings.png, runs.csv")


if __name__ == "__main__":
    data = load()
    write_csv(data)
    plot(data)
