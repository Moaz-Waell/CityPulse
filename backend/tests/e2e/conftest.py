"""Marks every test in this folder ``e2e``, skips them without ``CP_BASE_URL``, and writes the
evidence: one line per flow in the terminal, ``docs/m3/qa/e2e/results.md`` and one raw JSON file per
run (so a failed run keeps its numbers)."""

from __future__ import annotations

import json
import os
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from .client import REPO, Record, StackClient

HERE = Path(__file__).resolve().parent
RESULTS = REPO / "docs" / "m3" / "qa" / "e2e"

_started = datetime.now(UTC)
_measured: dict[str, dict[str, Any]] = {}  # test node id -> {"flow": ..., measured values}
_outcomes: dict[str, str] = {}


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    skip = pytest.mark.skip(reason="CP_BASE_URL is not set: needs a running stack (make e2e)")
    for item in items:
        if HERE in item.path.parents:
            item.add_marker(pytest.mark.e2e)
            if not os.environ.get("CP_BASE_URL"):
                item.add_marker(skip)


@pytest.fixture(scope="session")
def stack() -> Iterator[StackClient]:
    client = StackClient()
    try:
        client.wait_ready()
        yield client
    finally:
        client.close()


@pytest.fixture
def record(request: pytest.FixtureRequest) -> Record:
    def add(flow: str, **measured: Any) -> None:
        _measured[request.node.nodeid] = {"flow": flow, **measured}

    return add


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    if "tests/e2e/" not in report.nodeid.replace("\\", "/"):
        return
    if report.when == "call" or (report.when == "setup" and report.outcome == "failed"):
        _outcomes[report.nodeid] = report.outcome
    elif report.when == "teardown" and report.outcome == "failed":
        _outcomes[report.nodeid] = "failed"


def _line(nodeid: str) -> tuple[str, str, str]:
    measured = dict(_measured.get(nodeid, {}))
    flow = measured.pop("flow", nodeid.split("::")[-1])
    values = ", ".join(f"{k}={v}" for k, v in measured.items()) or "no numbers (failed earlier)"
    return flow, _outcomes[nodeid].upper(), values


def pytest_terminal_summary(terminalreporter: pytest.TerminalReporter) -> None:
    if not _outcomes:
        return
    terminalreporter.section("e2e results")
    for nodeid in _outcomes:
        flow, outcome, values = _line(nodeid)
        terminalreporter.write_line(f"{outcome}  {flow}: {values}")
    if len({nodeid.split("::")[0] for nodeid in _outcomes}) == len(list(HERE.glob("test_e*.py"))):
        _write_results()  # a partial run (-k, one file) must not replace the full evidence


def _write_results() -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    stamp = _started.strftime("%Y%m%dT%H%M%SZ")
    raw = {
        "run": stamp,
        "base_url": os.environ.get("CP_BASE_URL"),
        "tests": [
            {"test": nodeid, "outcome": _outcomes[nodeid], **_measured.get(nodeid, {})}
            for nodeid in _outcomes
        ],
    }
    name = f"e2e-{stamp}.json"
    (RESULTS / name).write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8", newline="\n")
    rows = "\n".join("| {} | {} | {} |".format(*_line(nodeid)) for nodeid in _outcomes)
    (RESULTS / "results.md").write_text(
        "# End-to-end results (`make e2e`, P6-05)\n\n"
        "Written by `backend/tests/e2e/conftest.py` at the end of each run: the table is the last "
        "run, one raw JSON file per run is kept beside it.\n\n"
        f"Run `{stamp}` (UTC), raw data: [`{name}`]({name}).\n\n"
        f"| Flow | Result | Measured |\n|---|---|---|\n{rows}\n",
        encoding="utf-8",
        newline="\n",
    )
