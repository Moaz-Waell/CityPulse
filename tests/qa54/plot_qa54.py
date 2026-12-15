"""QA 5.4 graphs (P7-03 R6), drawn from the committed evidence file only:

    uv run --with matplotlib python tests/qa54/plot_qa54.py [--run <qa54-stamp>.json]

Default: the newest ``qa54-*.json`` in ``docs/m3/qa/qa54``. Writes 1600 x 900 PNG files to
``graphs/``: ``qa54-signup-times.png`` (server-side sign-up duration per tester, 3 min line,
first-try outcome as colour + label), ``qa54-first-try.png`` (sessions only: first-try rate
with the 85 % line and the count) or ``qa54-pipeline-outcome.png`` (automated API walkthrough:
what the pipeline did, never a first-try rate), and ``qa54-ease.png`` (ease score 1-7 per tester,
from the facilitator's sheet).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt

EVIDENCE = Path(__file__).resolve().parents[2] / "docs" / "m3" / "qa" / "qa54"
SIGNUP_LIMIT_S = 180
FIRST_TRY_TARGET = 85.0

# The P7-02 palette (colour-blind safe); outcome is also written on each bar, never colour alone.
BLUE, ORANGE, NEUTRAL = "#257de0", "#f47230", "#8f8f8f"
INK, MUTED, GRID, FAIL = "#191919", "#666666", "#e4e4e4", "#b3261e"

plt.rcParams.update(
    {
        "font.size": 13,
        "axes.edgecolor": MUTED,
        "axes.labelcolor": INK,
        "axes.titleweight": "bold",
        "xtick.color": INK,
        "ytick.color": INK,
        "axes.grid": True,
        "axes.axisbelow": True,
        "grid.color": GRID,
    }
)


def outcome(row: dict[str, Any]) -> tuple[str, str, str]:
    """(label, colour, hatch) of the first KYC try."""
    status = row["first_status"]
    if status == "VERIFIED":
        return "verified 1st try", BLUE, ""
    if status == "REJECTED":
        reason = (row["rejection_reasons"] or ["?"])[0]
        return f"rejected: {reason}", ORANGE, "//"
    if status is None:
        return "no submission", NEUTRAL, "xx"
    return str(status).lower(), NEUTRAL, ".."


def header(body: dict[str, Any]) -> str:
    since, until = body["run"]["window_utc"]
    if body["run"].get("kind") == "automated":
        return f"{body['run']['label']}, {since[:16]} to {until[:16]} UTC"
    return f"n = {body['measures']['n']}, sessions {since[:16]} to {until[:16]} UTC"


def noun(body: dict[str, Any]) -> str:
    return "walkthrough" if body["run"].get("kind") == "automated" else "tester"


def who(body: dict[str, Any]) -> str:
    if body["run"].get("kind") == "automated":
        return "automated API walkthrough A1..An (API calls, synthetic cards; no person)"
    return "tester (session order)"


def first_label(body: dict[str, Any]) -> str:
    if body["run"].get("kind") == "automated":
        return "Pipeline: first KYC try VERIFIED"
    return "First KYC try VERIFIED"


def signup_times(body: dict[str, Any], out: Path) -> Path:
    """Seconds on a log axis: a person's minutes and a script's seconds both stay readable."""
    rows = body["testers"]
    fig, ax = plt.subplots(figsize=(16, 9), dpi=100)
    names = [r["pseudonym"] for r in rows]
    for i, row in enumerate(rows):
        label, colour, hatch = outcome(row)
        if row["signup_s"] is None:
            ax.text(i, 1, "no KYC\nsubmission", ha="center", color=FAIL)
            continue
        seconds = max(float(row["signup_s"]), 0.1)
        ax.bar(i, seconds, color=colour, hatch=hatch, edgecolor=INK, width=0.6)
        ax.text(
            i,
            seconds * 1.15,
            f"{seconds:.1f} s\n{label.replace(': ', ':\n')}",
            ha="center",
            va="bottom",
            fontsize=10,
        )
    if body["run"].get("kind") == "automated":
        ax.text(
            len(rows) - 0.5,
            300,
            "no person: not comparable to the < 3 min human target",
            color=MUTED,
            ha="right",
        )
    else:
        ax.axhline(SIGNUP_LIMIT_S, color=FAIL, ls="--", lw=1.5)
        ax.text(
            len(rows) - 0.5, SIGNUP_LIMIT_S * 1.1, "3 min target (QA 5.4)", color=FAIL, ha="right"
        )
    ax.set_yscale("log")
    ax.set_ylim(0.1, 1000)
    ax.set_xticks(range(len(rows)), names)
    ax.set_xlabel(who(body))
    ax.set_ylabel("sign-up time, s, log scale (first OTP request → KYC submitted, server clock)")
    ax.set_title(f"QA 5.4: sign-up time per {noun(body)}\n{header(body)}")
    path = out / "qa54-signup-times.png"
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return path


def pipeline_outcome(body: dict[str, Any], out: Path) -> Path:
    """Automated runs: what the KYC pipeline did; never a first-try rate (no person)."""
    m, n = body["measures"], body["measures"]["n"]
    fig, ax = plt.subplots(figsize=(16, 9), dpi=100)
    bars = [
        ("Reached a KYC verdict", m["submitted"], BLUE, ""),
        (
            "Liveness rejected the non-live\n(card-cropped) face, as designed",
            m["liveness_rejected_first"],
            ORANGE,
            "//",
        ),
    ]
    for i, (_label, count, colour, hatch) in enumerate(bars):
        ax.barh(i, count, color=colour, hatch=hatch, edgecolor=INK, height=0.5)
        ax.text(count + 0.1, i, f"{count} of {n}", va="center")
    ax.set_yticks(range(len(bars)), [b[0] for b in bars])
    ax.invert_yaxis()
    ax.set_xlim(0, n + 1.5)
    ax.set_xlabel("automated API walkthroughs (count)")
    ax.set_title(f"QA 5.4: KYC pipeline outcome (not a first-try rate)\n{header(body)}")
    path = out / "qa54-pipeline-outcome.png"
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return path


def first_try(body: dict[str, Any], out: Path) -> Path:
    m = body["measures"]
    fig, ax = plt.subplots(figsize=(16, 9), dpi=100)
    bars = [
        (first_label(body), m["first_try"], BLUE, ""),
        ("First try VERIFIED and < 3 min", m["first_try_and_under_3min"], BLUE, "//"),
        ("Sign-up < 3 min", m["under_3min"], ORANGE, ""),
    ]
    for i, (_label, count, colour, hatch) in enumerate(bars):
        pct = 100 * count / m["n"] if m["n"] else 0
        ax.barh(i, pct, color=colour, hatch=hatch, edgecolor=INK, height=0.55)
        ax.text(pct + 1, i, f"{pct:.1f} %  ({count} of {m['n']})", va="center")
    ax.axvline(FIRST_TRY_TARGET, color=FAIL, ls="--", lw=1.5)
    ax.text(
        FIRST_TRY_TARGET + 0.5,
        len(bars) - 0.45,
        "85 % target (ASR-03, a measure for users)",
        color=FAIL,
    )
    ax.set_yticks(range(len(bars)), [b[0] for b in bars])
    ax.invert_yaxis()
    ax.set_xlim(0, 110)
    ax.set_xlabel(f"share of {noun(body)}s, %")
    ax.set_title(f"QA 5.4: first-try rate\n{header(body)}")
    path = out / "qa54-first-try.png"
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return path


def ease(body: dict[str, Any], out: Path) -> Path:
    rows = body["testers"]
    fig, ax = plt.subplots(figsize=(16, 9), dpi=100)
    if body["run"].get("kind") == "automated":
        ax.text(
            0.5,
            0.55,
            "Ease score NOT MEASURED",
            ha="center",
            fontsize=28,
            color=FAIL,
            transform=ax.transAxes,
        )
        ax.text(
            0.5,
            0.42,
            "automated API walkthrough: no person answered the 1-7 question; "
            "PROTOCOL.md is ready for a study with users",
            ha="center",
            transform=ax.transAxes,
        )
    for i, row in enumerate(rows):
        score = (row.get("sheet") or {}).get("ease_1_7") or ""
        if not score.strip():
            ax.text(i, 0.2, "no score", ha="center", color=MUTED)
            continue
        value = float(score)
        ax.bar(i, value, color=BLUE, edgecolor=INK, width=0.6)
        ax.text(i, value + 0.08, f"{value:g}", ha="center", va="bottom")
    median = body["measures"]["ease_median"]
    if median is not None:
        ax.axhline(median, color=ORANGE, ls=":", lw=2)
        ax.text(len(rows) - 0.5, median + 0.08, f"median {median:g}", color=ORANGE, ha="right")
    ax.set_xticks(range(len(rows)), [r["pseudonym"] for r in rows])
    ax.set_yticks(range(1, 8))
    ax.set_ylim(0, 7.6)
    ax.set_xlabel(who(body))
    ax.set_ylabel("“Overall, this task was …” 1 = very difficult, 7 = very easy")
    ax.set_title(f"QA 5.4: ease score per {noun(body)}\n{header(body)}")
    path = out / "qa54-ease.png"
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, help="qa54-<stamp>.json (default: the newest)")
    args = parser.parse_args()
    path = args.run or max(EVIDENCE.glob("qa54-*.json"), default=None)
    if path is None:
        print(f"plot_qa54: no qa54-*.json in {EVIDENCE}", file=sys.stderr)
        return 1
    body = json.loads(path.read_text(encoding="utf-8"))
    out = path.parent / "graphs"
    out.mkdir(exist_ok=True)
    automated = body["run"].get("kind") == "automated"
    for draw in (signup_times, pipeline_outcome if automated else first_try, ease):
        print(draw(body, out).name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
