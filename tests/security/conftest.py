"""Marks every check in this folder ``live``, skips them without ``CP_BASE_URL``, and writes the
evidence to ``docs/m3/qa/qa53/``: ``results.md`` (the last full run) and one raw JSON per run.

A row holds a check name, a verdict, counts, status codes and S3/problem codes. Never put matched
text, a token, a phone number, a presigned URL or a National ID in a :class:`Record` value: these
files are committed to a public repository.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RESULTS = Path(os.environ.get("OUT_DIR") or ROOT / "docs" / "m3" / "qa" / "qa53")
sys.path.insert(0, str(ROOT / "backend"))  # tests.e2e.client (P6-05)

_started = datetime.now(UTC)
_measured: dict[str, dict[str, Any]] = {}
_outcomes: dict[str, str] = {}
_collected = 0


class Record(Protocol):
    """Fixture ``record(group, check, **measured)``: one evidence row per test."""

    def __call__(self, group: str, check: str, **measured: Any) -> None: ...


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "live: needs the running stack (make security)")


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    global _collected
    skip = pytest.mark.skip(reason="CP_BASE_URL is not set: needs a running stack (make security)")
    for item in items:
        if HERE in item.path.parents:
            _collected += 1
            item.add_marker(pytest.mark.live)
            if not os.environ.get("CP_BASE_URL"):
                item.add_marker(skip)


@pytest.fixture
def record(request: pytest.FixtureRequest) -> Record:
    def add(group: str, check: str, **measured: Any) -> None:
        _measured[request.node.nodeid] = {"group": group, "check": check, **measured}

    return add


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    if report.when == "call":
        if hasattr(report, "wasxfail"):
            outcome = "KNOWN GAP (xfail)" if report.skipped else "FAILED (xpass)"
        else:
            outcome = "NOT EXERCISED" if report.skipped else report.outcome.upper()
        _outcomes[report.nodeid] = outcome
    elif report.failed:
        _outcomes[report.nodeid] = "FAILED"
    elif report.when == "setup" and report.skipped:
        _outcomes[report.nodeid] = "NOT EXERCISED"


def _row(nodeid: str) -> tuple[str, str, str, str]:
    measured = dict(_measured.get(nodeid, {}))
    group = measured.pop("group", "-")
    check = measured.pop("check", nodeid.split("::")[-1])
    values = ", ".join(f"{k}={v}" for k, v in measured.items()) or "-"
    return group, check, _outcomes[nodeid], values


def pytest_terminal_summary(terminalreporter: pytest.TerminalReporter) -> None:
    if not _outcomes or not os.environ.get("CP_BASE_URL"):
        return
    terminalreporter.section("QA 5.3 live results")
    for nodeid in _outcomes:
        group, check, outcome, values = _row(nodeid)
        terminalreporter.write_line(f"{outcome}  [{group}] {check}: {values}")
    if len(_outcomes) == _collected:
        _write()  # a partial run (-k) must not replace the full evidence


def _write() -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    stamp = _started.strftime("%Y%m%dT%H%M%SZ")
    name = f"qa53-{stamp}.json"
    raw = {
        "run": stamp,
        "base_url": os.environ.get("CP_BASE_URL"),
        "checks": [
            {"outcome": _outcomes[nodeid], **_measured.get(nodeid, {"check": nodeid})}
            for nodeid in _outcomes
        ],
    }
    text = json.dumps(raw, indent=2, ensure_ascii=False) + "\n"
    (RESULTS / name).write_text(text, encoding="utf-8", newline="\n")
    rows = "\n".join("| {} | {} | {} | {} |".format(*_row(nodeid)) for nodeid in _outcomes)
    (RESULTS / "results.md").write_text(
        "# QA 5.3 live security results (`make security`, P6-04)\n\n"
        "Written by `tests/security/conftest.py` at the end of each full run. Counts, status codes "
        "and verdicts only: no matched text, token, phone number, URL or National ID.\n\n"
        f"Run `{stamp}` (UTC), raw data: [`{name}`]({name}).\n\n"
        f"| Group | Check | Result | Measured |\n|---|---|---|---|\n{rows}\n",
        encoding="utf-8",
        newline="\n",
    )
