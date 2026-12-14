"""F1-F4 graphs (P7-02 R6), drawn from the committed raw files only:

    uv run --with matplotlib python tests/resilience/plot_resilience.py [--dir FOLDER]

Each graph shows the latest run of its scenario and goes to ``graphs/`` (PNG, 1600 x 900). Runs
before P7-02 have no send times for F1 and F2: such a graph is skipped, nothing is made up.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "load"))

from plot_qa52 import (  # noqa: E402 - needs the path above
    AQUA,
    BLUE,
    DATABASE_BAND,
    FAIL,
    INK,
    MUTED,
    ORANGE,
    WORKER_BAND,
    band,
    legend,
    limit,
    new_figure,
    save,
)

EVIDENCE = ROOT / "docs" / "m3" / "qa" / "resilience"


def subtitle(body: dict[str, Any], text: str) -> str:
    source = f"commit {body['commit']}, " if "commit" in body else ""
    return f"{text} (run {body['run']}, {source}{'PASS' if body['passed'] else 'FAIL'})"


def running_count(times: list[float], until: float) -> tuple[list[float], list[int]]:
    """Step points of "how many so far", from 0 s to ``until``."""
    ordered = sorted(times)
    return [0.0, *ordered, until], [0, *range(1, len(ordered) + 1), len(ordered)]


def f1(body: dict[str, Any], out: Path) -> None:
    data = body["data"]
    rows = data["timeline"]
    sent = [r["sent_s"] for r in rows]
    final = [r["final_s"] for r in rows if r["final_s"] is not None]
    end = max([*sent, *final, data["worker_started_at_s"]]) + 1.5
    fig, ax = new_figure(
        "F1: reports accepted and finished around a worker kill",
        subtitle(body, f"{data['reports']} reports at 5/s, worker killed after report 20"),
    )
    band(ax, data["kill_requested_at_s"], data["worker_started_at_s"], "worker down", WORKER_BAND)
    for times, colour, style, name in (
        (sent, BLUE, "-", "answered 202 (by send time)"),
        (final, ORANGE, "--", "receipt ACCEPTED or MERGED"),
    ):
        ax.step(
            *running_count(times, end),
            where="post",
            color=colour,
            linewidth=2.5,
            linestyle=style,
            label=name,
        )
    ax.set_xlim(0, end)
    ax.set_ylim(0, data["reports"] * 1.1)
    ax.set_xlabel("Seconds since the first report")
    ax.set_ylabel("Reports so far")
    legend(ax)
    save(fig, out, "f1-drain.png")


def f2(body: dict[str, Any], out: Path) -> None:
    data = body["data"]
    rows = data["alerts"]
    fig, ax = new_figure(
        "F2: SOS receipt and console alert while PostgreSQL is paused",
        subtitle(body, f"{len(rows)} SOS while PostgreSQL is paused for 20 s"),
    )
    start, end = data["paused_at_s"], data["unpaused_at_s"]
    band(ax, start, end, "PostgreSQL paused", DATABASE_BAND)
    created = [r for r in rows if r["sos_status"] == 201]
    shown = [r for r in rows if r["alert_new_ms"] is not None]
    ax.plot(
        [r["sent_s"] for r in created],
        [r["sos_ms"] for r in created],
        color=BLUE,
        marker="o",
        markersize=10,
        linewidth=2,
        label="SOS answered 201",
    )
    ax.plot(
        [r["sent_s"] for r in shown],
        [r["alert_new_ms"] for r in shown],
        color=ORANGE,
        marker="s",
        markersize=9,
        linewidth=2,
        linestyle="--",
        label="alert.new on the console (from the SOS send)",
    )
    limit(ax, 500, "limit: SOS 201 p95 < 500 ms")
    limit(ax, 1000, "limit: alert.new < 1 s")
    ax.set_xlim(start - 1.5, end + 1.5)
    ax.set_ylim(0, 1150)
    ax.set_xlabel("Seconds since the first SOS")
    ax.set_ylabel("Time (ms)")
    legend(ax)
    save(fig, out, "f2-sos-during-pause.png")


def f3(body: dict[str, Any], out: Path) -> None:
    data = body["data"]
    probes = data["probes"]
    down, back = data["redis_stop_requested_at_s"], data["redis_started_at_s"]
    fig, ax = new_figure(
        "F3: what POST /tickets answers during a Redis outage",
        subtitle(body, "one report every 0.2 s, shown at its send time"),
    )
    band(ax, down, back, "Redis stopped", WORKER_BAND)
    groups = (("202", AQUA, "o"), ("503", ORANGE, "s"), ("other", FAIL, "X"))
    for name, colour, marker in groups:
        points = [
            p
            for p in probes
            if (str(p["status"]) if p["status"] in (202, 503) else "other") == name
        ]
        if points:
            label = "503 INTAKE_UNAVAILABLE" if name == "503" else f"{name} answer"
            ax.scatter(
                [p["at_s"] for p in points],
                [p["ms"] for p in points],
                color=colour,
                marker=marker,
                s=80,
                edgecolor="white",
                linewidth=1,
                zorder=3,
                label=f"{label} ({len(points)})",
            )
    limit(ax, 1000, "limit after the first 503: 1 s")
    limit(ax, 4000, "limit before the first 503: 4 s")
    first = (data.get("bounds") or {}).get("first_503_at_s")
    if first is not None:
        ax.axvline(first, color=INK, linewidth=1.2, linestyle=":")
        ax.annotate(
            "first 503 arrives",
            (first, 3),
            (6, 0),
            textcoords="offset points",
            fontsize=13,
            va="bottom",
        )
    ax.set_yscale("log")
    ax.set_ylim(2, 9000)
    ax.set_yticks([10, 100, 1000, 4000], ["10", "100", "1,000", "4,000"])
    ax.minorticks_off()
    ax.set_xlim(0, max(p["at_s"] for p in probes) + 0.4)
    ax.set_xlabel("Seconds since the first probe thread started")
    ax.set_ylabel("Answer time (ms, log scale)")
    legend(ax)
    save(fig, out, "f3-redis-restart.png")


def entry_ms(entry_id: str) -> int:
    return int(entry_id.split("-")[0])


def f4(body: dict[str, Any], out: Path) -> None:
    data = body["data"]
    replayed = re.search(r"-> (\d+-\d+)", "\n".join(data["dlq_replay"]))
    if replayed is None:
        print("F4: no replay in the raw file, graph skipped")
        return
    replay_at = (entry_ms(replayed[1]) - entry_ms(data["entry"])) / 1000
    fig, ax = new_figure(
        "F4: deliveries of a poison message until the dead-letter stream",
        subtitle(body, "delivery count as observed once a second; a replay starts a new count"),
    )
    cycles = (
        (0.0, data["deliveries"], data["dead_after_s"], BLUE, "o", "planted entry"),
        (replay_at, data["replay_deliveries"], data["replay_s"], ORANGE, "s", "replayed entry"),
    )
    for origin, seen, dead_after, colour, marker, name in cycles:
        x = [origin + s["at_s"] for s in seen]
        y = [s["delivery"] for s in seen]
        ax.step([*x, origin + dead_after], [*y, y[-1]], where="post", color=colour, linewidth=2)
        ax.scatter(x, y, color=colour, marker=marker, s=90, zorder=3, label=f"{name}: delivery")
        ax.scatter(
            [origin + dead_after],
            [5],
            color=colour,
            marker="X",
            s=190,
            zorder=4,
            label=f"{name}: 5th delivery fails, in civic.intake.dlq",
        )
        ax.annotate(
            f"in the DLQ after {dead_after:.0f} s",
            (origin + dead_after, 5),
            (-12, 12),
            textcoords="offset points",
            ha="right",
            fontsize=13,
        )
    ax.axvline(replay_at, color=MUTED, linewidth=1.5, linestyle=":")
    ax.annotate(
        "make dlq-replay", (replay_at, 0.45), (8, 0), textcoords="offset points", fontsize=13
    )
    ax.set_ylim(0, 5.8)
    ax.set_yticks(range(6))
    ax.set_xlim(left=-5)
    ax.set_xlabel("Seconds since the entry was planted")
    ax.set_ylabel("Deliveries of the entry")
    legend(ax, columns=2)
    save(fig, out, "f4-dlq.png")


def main() -> int:
    parser = argparse.ArgumentParser(description="Resilience graphs")
    parser.add_argument("--dir", type=Path, default=EVIDENCE, help="folder with the raw files")
    folder = parser.parse_args().dir
    needs = {
        "f1": "timeline",
        "f2": "alerts",
        "f3": "redis_started_at_s",
        "f4": "replay_deliveries",
    }
    for draw in (f1, f2, f3, f4):
        name = draw.__name__
        files = sorted(folder.glob(f"{name}-*.json"))
        if not files:
            print(f"{name.upper()}: no raw file, graph skipped")
            continue
        body = json.loads(files[-1].read_text(encoding="utf-8"))
        if needs[name] not in body["data"]:
            print(f"{name.upper()}: {files[-1].name} has no '{needs[name]}', graph skipped")
            continue
        draw(body, folder / "graphs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
