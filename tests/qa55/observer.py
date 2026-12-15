"""QA 5.5 observer (P7-03 R1): times a manager's live config change while QA 5.2 load runs.

    uv run --project backend python tests/qa55/observer.py --stamp <UTC stamp> --load-done <file>
        [--api-mode | --auto-go] [--out-dir docs/m3/qa/qa55]

Started by ``run_qa55.sh``; not meant to be run alone. Steps:

1. log in as Mona (manager) and Nour (citizen) **before** k6 logs in (gateway: 10 logins/min/IP),
   refuse if ``PARK_MAINT`` already exists (the run needs ``make reset``), write ``<stamp>-ready``;
2. snapshot every compose container (name, ``RestartCount``, ``StartedAt``, health) now, every 30 s
   and at the end;
3. wait for k6 to start (its runner's ``*-events.csv``), count down 60 s, wait for GO (Enter);
4. poll every 1 s, only what is not seen yet: department, category (manager view), crew, member as
   Mona; the category in the citizen view as Nour;
5. once Nour sees the category: one report in it as Nour → receipt ``ACCEPTED`` → wait (15 min) for
   the operator to assign it to the new crew;
6. after the load ends: final snapshot, intake p95 before / during / after GO, verdict line, JSON.

``--api-mode`` performs the manager steps through the API (rehearsal of the observer only; the
JSON and the verdict say ``rehearsal`` and are never quoted as evidence). ``--auto-go`` fires GO at
the end of the countdown instead of on Enter, for an automated console run (a browser driven by
Playwright does the manager steps); its JSON, verdict and graphs say "automated console run
(Playwright)" and never stand for a human operator's time.

Every time is epoch milliseconds (13 digits) or seconds relative to GO. Nothing written or printed
holds a token, a phone number, a presigned URL or a container id. A ``429`` from the gateway (this
script shares one IP with k6 and the console) is recorded with its back-off gap.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import math
import re
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend")]

from tests.e2e.client import (  # noqa: E402
    CIVIC,
    MANIFEST,
    Reply,
    StackClient,
    StackError,
)

LOAD_OUT = ROOT / "tests" / "load" / "out"
DEPT_CODE, DEPT_NAME = "PARK_MAINT", "Park Maintenance"
CAT_CODE, CAT_NAME, CAT_SLA_H = "PLAYGROUND_DAMAGE", "Damaged playground equipment", 72
CREW_NAME = "Park Maintenance Crew 1"
MEMBER_NAME = "Tarek Parks Worker"

COUNTDOWN_S = 60
POLL_S = 1.0
SNAPSHOT_S = 30.0
RECEIPT_TIMEOUT_S = 120.0
ASSIGN_TIMEOUT_S = 15 * 60.0
K6_WAIT_S = 180.0
HUMAN_LIMIT_S = 2 * 3600
AUTO_LABEL = "QA 5.5 (automated console run (Playwright))"
CACHE_TTL_S = 60
VISIBLE_LIMIT_S = CACHE_TTL_S + 2  # D5-2 cache TTL + the 1 s poll on both sides
AVAILABILITY_MIN = 99.9

SECRETS = (
    (re.compile(r"eyJ[A-Za-z0-9_.-]{10,}"), "<redacted>"),
    (re.compile(r"https?://[^\" ]*\?[^\" ]*"), "<url-redacted>"),
    (re.compile(r"X-Amz-[A-Za-z-]+(=[^&\" ]*)?"), "<redacted>"),
    (re.compile(r"\+?20[0-9]{9,}"), "<phone>"),
)


def redact(text: str) -> str:
    for pattern, mask in SECRETS:
        text = pattern.sub(mask, text)
    return text


def now_ms() -> int:
    return int(time.time() * 1000)


def say(text: str) -> None:
    print(f"[{datetime.now(UTC):%H:%M:%S}] {redact(text)}", flush=True)


def fmt_s(seconds: float | None) -> str:
    if seconds is None:
        return "n/a"
    whole = round(seconds)
    return f"{whole // 60}m{whole % 60:02d}s" if whole >= 60 else f"{seconds:.0f}s"


# ---------------------------------------------------------------- containers
def iso_to_ms(text: str) -> int | None:
    """Docker ``StartedAt`` (nanoseconds, ``Z``) -> epoch ms; ``None`` for the zero time."""
    match = re.match(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(\.\d+)?Z", text)
    if not match or text.startswith("0001-"):
        return None
    whole = datetime.strptime(match[1], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=UTC)
    fraction = float(match[2] or 0)
    return int(whole.timestamp() * 1000 + fraction * 1000)


def snapshot() -> dict[str, Any]:
    """Every compose container of this project, running or not, by name (never its id)."""
    taken = now_ms()
    ids = subprocess.run(
        ["docker", "compose", "ps", "-a", "-q"],  # noqa: S607
        cwd=ROOT,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        check=False,
    ).stdout.split()
    containers: dict[str, Any] = {}
    if ids:
        done = subprocess.run(  # noqa: S603 - fixed command, ids from docker itself
            ["docker", "inspect", *ids],  # noqa: S607
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            check=False,
        )
        for item in json.loads(done.stdout or "[]"):
            state = item.get("State", {})
            name = item.get("Name", "").lstrip("/")
            containers[name] = {
                "status": state.get("Status"),
                "restart_count": item.get("RestartCount"),
                "started_at_ms": iso_to_ms(state.get("StartedAt", "")),
                "health": (state.get("Health") or {}).get("Status"),
            }
    return {"at_ms": taken, "containers": containers}


def restart_table(first: dict[str, Any], last: dict[str, Any]) -> list[dict[str, Any]]:
    """Per container: before/after ``RestartCount`` and whether ``StartedAt`` stayed the same.
    One-shot jobs (exited before the run) count too: a re-run would change their ``StartedAt``."""
    rows = []
    for name in sorted(set(first["containers"]) | set(last["containers"])):
        a, b = first["containers"].get(name), last["containers"].get(name)
        rows.append(
            {
                "container": name,
                "status_before": a and a["status"],
                "status_after": b and b["status"],
                "restart_count_before": a and a["restart_count"],
                "restart_count_after": b and b["restart_count"],
                "started_at_unchanged": bool(a and b and a["started_at_ms"] == b["started_at_ms"]),
                "restarts": 0
                if a and b and a["restart_count"] == b["restart_count"]
                else (b["restart_count"] - a["restart_count"] if a and b else None),
            }
        )
    return rows


# ---------------------------------------------------------------- the API, with 429 records
class Api:
    def __init__(self, stack: StackClient) -> None:
        self.stack = stack
        self.throttled: list[dict[str, Any]] = []
        self.errors: list[str] = []
        self._lock = threading.Lock()

    def get(self, who: str, path: str, label: str, **params: Any) -> Any | None:
        """The body of a ``200``, else ``None``. A ``429`` sleeps ``Retry-After`` (≥ 2 s) and is
        recorded with the gap; other answers are recorded as errors (path template only)."""
        try:
            reply: Reply = self.stack.call(who, "GET", path, params=params or None, ok=None)
        except StackError as exc:
            self._error(f"{label}: {exc}")
            return None
        if reply.status == 200:
            return reply.body
        if reply.status == 429:
            wait = max(2.0, float(reply.retry_after or 2))
            started = now_ms()
            time.sleep(wait)
            with self._lock:
                self.throttled.append(
                    {
                        "at_ms": started,
                        "request": label,
                        "as": who,
                        "backoff_ms": now_ms() - started,
                    }
                )
            return None
        self._error(f"{label} as {who} -> {reply.status} {reply.code}")
        return None

    def _error(self, text: str) -> None:
        with self._lock:
            if len(self.errors) < 50:
                self.errors.append(redact(text))


# ---------------------------------------------------------------- manager steps (--api-mode)
def worker_id(name: str) -> str:
    users = json.loads(MANIFEST.read_text(encoding="utf-8"))["users"]
    return str(next(u["id"] for u in users if u["full_name"] == name))


def api_manager(
    stack: StackClient, marks: dict[str, int], ticket: dict[str, Any], stop: threading.Event
) -> None:
    """What the operator does in the console, through the API, a few seconds apart."""
    try:
        time.sleep(5)
        dept = stack.call(
            "mona",
            "POST",
            f"{CIVIC}/departments",
            json={"code": DEPT_CODE, "name": DEPT_NAME},
            ok=(201,),
        ).body
        marks["api_department_created_ms"] = now_ms()
        time.sleep(5)
        stack.call(
            "mona",
            "POST",
            f"{CIVIC}/categories",
            json={
                "code": CAT_CODE,
                "name": CAT_NAME,
                "department_id": dept["id"],
                "sla_hours": CAT_SLA_H,
            },
            ok=(201,),
        )
        marks["api_category_created_ms"] = now_ms()
        zones = stack.call("mona", "GET", f"{CIVIC}/zones").body
        zone = next(z["id"] for z in zones if z["name"] == "Downtown")
        time.sleep(5)
        crew = stack.call(
            "mona",
            "POST",
            f"{CIVIC}/crews",
            json={"name": CREW_NAME, "zone_id": zone, "department_id": dept["id"]},
            ok=(201,),
        ).body
        marks["api_crew_created_ms"] = now_ms()
        time.sleep(5)
        stack.call(
            "mona",
            "POST",
            f"{CIVIC}/crews/{crew['id']}/members",
            json={"user_id": worker_id(MEMBER_NAME), "display_name": MEMBER_NAME},
            ok=(201,),
        )
        marks["api_member_added_ms"] = now_ms()
        while not stop.is_set() and "id" not in ticket:
            stop.wait(1)
        if "id" in ticket:
            time.sleep(5)
            stack.assign(ticket["id"], crew["id"], triage=True)
            marks["api_assigned_ms"] = now_ms()
    except StackError as exc:
        say(f"api-mode step failed: {exc}")


# ---------------------------------------------------------------- load run (k6) files
def wait_for_k6(since_ms: int, timeout_s: float) -> tuple[str, int]:
    """``(run id, k6 start epoch ms)`` from the newest ``qa52-*-events.csv`` written after
    ``since_ms`` by ``run-qa52.sh``."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        for path in sorted(LOAD_OUT.glob("qa52-*-events.csv"), reverse=True):
            if path.stat().st_mtime * 1000 < since_ms:
                continue
            for line in path.read_text(encoding="utf-8").splitlines():
                parts = line.split(",")
                if parts[0] == "k6_start":
                    return path.name.removesuffix("-events.csv"), int(parts[2])
        time.sleep(0.5)
    raise StackError(f"k6 did not start within {timeout_s:g} s (see the load log)")


def percentile(ordered: list[float], pct: float) -> float | None:
    """Nearest rank, the same rule as ``qa52_series.py``."""
    if not ordered:
        return None
    return round(ordered[max(0, math.ceil(len(ordered) * pct / 100) - 1)], 1)


def intake_windows(run: str, origin_ms: int, windows: dict[str, tuple[int, int | None]]) -> dict:
    """Exact intake p95 per window from k6's per-request file (send time = stamp - duration, as in
    ``qa52_series.py``). ``None`` end = up to the end of the load."""
    raw = LOAD_OUT / f"{run}-series.csv.gz"
    result: dict[str, Any] = {}
    if not raw.exists():
        return {"error": "k6 per-request file missing (run with --timeseries)"}
    values: dict[str, list[float]] = {name: [] for name in windows}
    refused: dict[str, int] = dict.fromkeys(windows, 0)
    with gzip.open(raw, "rt", encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            if row["metric_name"] != "http_req_duration" or row["name"] != "post_tickets":
                continue
            duration = float(row["metric_value"])
            sent = int(row["timestamp"]) - duration
            for name, (start, end) in windows.items():
                if sent >= start and (end is None or sent < end):
                    values[name].append(duration)
                    refused[name] += row["status"] != "202"
    for name, (start, end) in windows.items():
        ordered = sorted(values[name])
        result[name] = {
            "from_s": round((start - origin_ms) / 1000, 1),
            "to_s": None if end is None else round((end - origin_ms) / 1000, 1),
            "posts": len(ordered),
            "non_202": refused[name],
            "p50_ms": percentile(ordered, 50),
            "p95_ms": percentile(ordered, 95),
            "max_ms": None if not ordered else round(ordered[-1], 1),
        }
    return result


# ---------------------------------------------------------------- the run
class Observer:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.stack = StackClient()
        self.api = Api(self.stack)
        self.marks: dict[str, int] = {}
        self.ids: dict[str, Any] = {}
        self.snapshots: list[dict[str, Any]] = []
        self.report: dict[str, Any] = {"status": "not sent"}
        self.stop = threading.Event()
        self.ticket: dict[str, Any] = {}
        self.started_ms = now_ms()
        self.kind = "rehearsal" if args.api_mode else "automated" if args.auto_go else "evidence"

    def mark(self, name: str, text: str) -> None:
        if name not in self.marks:
            self.marks[name] = now_ms()
            go = self.marks.get("go_ms")
            rel = "" if go is None else f" (GO +{(self.marks[name] - go) / 1000:.1f} s)"
            say(f"{text}{rel}")

    def snapshots_loop(self) -> None:
        while not self.stop.wait(SNAPSHOT_S):
            self.snapshots.append(snapshot())

    def prepare(self) -> None:
        self.stack.wait_ready(60)
        self.stack.token("mona")
        self.stack.token("nour")
        departments = self.stack.call("mona", "GET", f"{CIVIC}/departments").body
        if any(d["code"] == DEPT_CODE for d in departments):
            raise StackError(f"{DEPT_CODE} exists already: run 'printf reset | make reset' first")
        self.snapshots.append(snapshot())
        Path(self.args.ready).write_text("ready\n", encoding="utf-8")
        say("observer: Mona and Nour signed in, first container snapshot taken")

    def wait_go(self) -> None:
        run, k6_ms = wait_for_k6(self.started_ms, K6_WAIT_S)
        self.ids["k6_run"] = run
        self.marks["k6_start_ms"] = k6_ms
        say(f"k6 started ({run}); GO in {COUNTDOWN_S} s")
        print(PROTOCOL, flush=True)
        end = k6_ms / 1000 + COUNTDOWN_S
        while (left := end - time.time()) > 0:
            print(f"\r  GO in {math.ceil(left):3d} s ", end="", flush=True)
            time.sleep(min(1.0, left))
        print(flush=True)
        if self.args.api_mode:
            self.mark("go_ms", "GO — api-mode rehearsal, the script plays the manager")
            return
        if self.args.auto_go:
            self.mark(
                "go_ms", "GO — automated console run (Playwright): start the console steps now"
            )
            return
        say("GO — operator starts now. Press Enter at the moment the stopwatch starts.")
        sys.stdin.readline()
        self.mark("go_ms", "GO recorded")

    def poll_config(self) -> None:
        """Until the member is added and Nour sees the category, or the load is over."""
        deadline = self.marks["go_ms"] / 1000 + HUMAN_LIMIT_S
        while time.time() < deadline:
            started = time.monotonic()
            self._poll_once()
            if {"member_seen_ms", "citizen_category_seen_ms"} <= set(self.marks):
                return
            time.sleep(max(0.0, POLL_S - (time.monotonic() - started)))

    def _poll_once(self) -> None:
        ids = self.ids
        if "department_id" not in ids:
            rows = self.api.get("mona", f"{CIVIC}/departments", "departments") or []
            if dept := next((d for d in rows if d["code"] == DEPT_CODE), None):
                ids["department_id"] = dept["id"]
                self.mark("department_seen_ms", "manager sees the department")
        if "department_id" in ids and "category_id" not in ids:
            rows = (
                self.api.get(
                    "mona", f"{CIVIC}/categories", "categories(manager)", include_inactive="true"
                )
                or []
            )
            if cat := next((c for c in rows if c["code"] == CAT_CODE), None):
                ids["category_id"] = cat["id"]
                ids["category_sla_hours"] = cat["sla_hours"]
                ids["category_department_ok"] = cat["department_id"] == ids["department_id"]
                self.mark("category_seen_ms", "manager sees the category")
        if "citizen_category_seen_ms" not in self.marks:
            # From GO on, like an app in use: the cached list stays live, so the delay measured
            # is the rest of the current cache entry's 60 s (D5-2), not an empty cache.
            rows = self.api.get("nour", f"{CIVIC}/categories", "categories(citizen)") or []
            if "category_id" in ids and any(c["id"] == ids["category_id"] for c in rows):
                self.mark("citizen_category_seen_ms", "citizen (Nour) sees the category")
                threading.Thread(target=self.send_report, daemon=True).start()
        if "department_id" in ids and "crew_id" not in ids:
            rows = self.api.get("mona", f"{CIVIC}/crews", "crews") or []
            if crew := next((c for c in rows if c["department_id"] == ids["department_id"]), None):
                ids["crew_id"] = crew["id"]
                ids["crew_name_as_protocol"] = crew["name"] == CREW_NAME
                self.mark("crew_seen_ms", "manager sees the crew")
        if "crew_id" in ids and "member_seen_ms" not in self.marks:
            rows = (
                self.api.get("mona", f"{CIVIC}/crews/{ids['crew_id']}/members", "crew members")
                or []
            )
            if rows:
                ids["member_is_tarek"] = rows[0]["user_id"] == worker_id(MEMBER_NAME)
                self.mark("member_seen_ms", "manager sees the crew member")

    def send_report(self) -> None:
        """Photo → POST /tickets → final receipt, as Nour, in the new category (Downtown)."""
        try:
            started = now_ms()
            done = self.stack.report("nour", self.ids["category_id"], timeout_s=RECEIPT_TIMEOUT_S)
            status = done.receipt["status"]
            self.report = {
                "status": status,
                "ticket_id": done.ticket_id,
                "sent_ms": started,
                "intake_ms": done.intake_ms,
                "receipt_final_after_s": done.settle_s,
                "failure_code": done.receipt.get("failure_code"),
            }
            if status == "ACCEPTED":
                self.mark("report_accepted_ms", "the report in the new category is ACCEPTED")
                self.ticket["id"] = done.ticket_id
            else:
                say(f"report receipt ended {status}")
        except StackError as exc:
            self.report = {"status": "error", "error": redact(str(exc))}
            say(f"report failed: {exc}")

    def wait_assigned(self) -> str:
        """``done`` / ``not done`` (timeout) / ``no report``."""
        deadline = time.monotonic() + RECEIPT_TIMEOUT_S + 30
        while "id" not in self.ticket and self.report["status"] in ("not sent", "QUEUED"):
            if time.monotonic() > deadline:
                break
            time.sleep(1)
        if "id" not in self.ticket:
            return "no report"
        say("waiting for the operator to triage the report and assign it to the new crew")
        deadline = time.monotonic() + ASSIGN_TIMEOUT_S
        while time.monotonic() < deadline:
            view = self.api.get("mona", f"{CIVIC}/tickets/{self.ticket['id']}", "ticket")
            order = (view or {}).get("work_order")
            if order and order["crew_id"] == self.ids.get("crew_id"):
                self.ids["ticket_status_after_assign"] = view["status"]
                self.mark("assigned_seen_ms", "the report is assigned to the new crew")
                return "done"
            time.sleep(2)
        return "not done"

    def run(self) -> int:
        self.started_ms = now_ms()
        self.prepare()
        snapper = threading.Thread(target=self.snapshots_loop, daemon=True)
        snapper.start()
        self.wait_go()
        if self.args.api_mode:
            threading.Thread(
                target=api_manager,
                args=(self.stack, self.marks, self.ticket, self.stop),
                daemon=True,
            ).start()
        self.poll_config()
        assign = self.wait_assigned()
        say("observer steps done; waiting for the load to finish")
        while not Path(self.args.load_done).exists():
            time.sleep(1)
        self.stop.set()
        snapper.join(timeout=5)
        self.snapshots.append(snapshot())
        return self.finish(assign)

    # ------------------------------------------------------------ results
    def finish(self, assign: str) -> int:
        m, go = self.marks, self.marks["go_ms"]

        def rel(name: str) -> float | None:
            return None if name not in m else round((m[name] - go) / 1000, 1)

        def between(a: str, b: str) -> float | None:
            return None if a not in m or b not in m else round((m[b] - m[a]) / 1000, 1)

        load = self.load_result()
        k6_ms = m["k6_start_ms"]
        end_ms = k6_ms + int(load.get("duration_s", 600) * 1000)
        during_end = min(m.get("member_seen_ms", end_ms), end_ms)
        windows = {"before": (k6_ms, go), "during": (go, during_end)}
        if during_end < end_ms:
            windows["after"] = (during_end, None)
        intake = intake_windows(self.ids["k6_run"], k6_ms, windows)
        if "after" not in intake:
            intake["after"] = None  # the exercise lasted the whole load

        table = restart_table(self.snapshots[0], self.snapshots[-1])
        changed = [r for r in table if r["restarts"] != 0 or not r["started_at_unchanged"]]
        human = rel("member_seen_ms")
        cat_visible = between("category_seen_ms", "citizen_category_seen_ms")
        measures = {
            # GO -> member added. Only a person's run is a human operator time.
            "human_total_s": human if self.kind == "evidence" else None,
            "steps_total_s": human,
            "steps_total_by": {
                "evidence": "human operator",
                "automated": "Playwright console",
                "rehearsal": "observer through the API",
            }[self.kind],
            "department_to_citizen_visible_s": between(
                "department_seen_ms", "citizen_category_seen_ms"
            ),
            "category_to_citizen_visible_s": cat_visible,
            "report": self.report["status"],
            "assign": assign,
            "restarts": sum((r["restarts"] or 0) for r in table),
            "containers_changed": [r["container"] for r in changed],
            "availability_pct": load.get("availability_pct"),
            "lost": load.get("lost"),
            "intake_p95_ms": {
                k: (v or {}).get("p95_ms")
                for k, v in intake.items()
                if k in ("before", "during", "after")
            },
        }
        checks = {
            "member_added_under_2h": human is not None and human < HUMAN_LIMIT_S,
            "category_visible_in_62s": cat_visible is not None and cat_visible <= VISIBLE_LIMIT_S,
            "report_accepted": self.report["status"] == "ACCEPTED",
            "no_restart": not changed,
            "availability_ok": (load.get("availability_pct") or 0) >= AVAILABILITY_MIN
            and load.get("lost") == 0,
        }
        passed = all(checks.values())
        label = {"rehearsal": "QA 5.5 (rehearsal, --api-mode)", "automated": AUTO_LABEL}.get(
            self.kind, "QA 5.5"
        )
        p95 = measures["intake_p95_ms"]
        verdict = (
            f"{label}: {'PASS' if passed else 'FAIL'} — "
            f"{'human_total' if self.kind == 'evidence' else 'steps_total'}={fmt_s(human)} "
            f"dept→citizen_visible={fmt_s(measures['department_to_citizen_visible_s'])} "
            f"category→citizen_visible={fmt_s(cat_visible)} report={self.report['status']} "
            f"assign={assign} restarts={len(changed)} "
            f"availability={load.get('availability_pct')}% lost={load.get('lost')} "
            "intake_p95_before/during/after="
            + "/".join(
                "n/a" if p95.get(k) is None else f"{p95[k]}ms"
                for k in ("before", "during", "after")
            )
        )
        steps = {name.removesuffix("_ms") + "_s": rel(name) for name in m if name != "go_ms"}
        result = {
            "run": {
                "run": f"qa55-{self.args.stamp}",
                "kind": self.kind,
                "operator": {
                    "rehearsal": "the observer script, through the API",
                    "automated": "automated console run (Playwright): browser steps, no person",
                }.get(self.kind, "a person in the manager role, web console"),
                "date_utc": datetime.fromtimestamp(go / 1000, UTC).strftime("%Y-%m-%d %H:%M UTC"),
                "commit": git("rev-parse", "--short", "HEAD"),
                "uncommitted_code_changes": bool(git("status", "--porcelain", "--", ".", ":!docs")),
                "laptop": self.args.laptop or None,
                "docker": docker_info(),
                "command": "make qa55"
                + {"rehearsal": ' ARGS="--api-mode"', "automated": ' ARGS="--auto-go"'}.get(
                    self.kind, ""
                ),
                "load_command": "bash tests/load/run-qa52.sh --rate 300 --duration 10m "
                "--no-faults --timeseries --evidence",
                "k6_run": self.ids["k6_run"],
                "protocol": {
                    "department": DEPT_CODE,
                    "category": CAT_CODE,
                    "crew": CREW_NAME,
                    "member": MEMBER_NAME,
                },
            },
            "verdict": verdict,
            "passed": passed,
            "checks": checks,
            "measures": measures,
            "times_epoch_ms": dict(m),
            "steps_from_go_s": steps,
            "objects": self.ids,
            "report": {k: v for k, v in self.report.items() if k != "sent_ms"},
            "intake_windows": intake,
            "load": load,
            "restarts": table,
            "snapshots": self.snapshots,
            "throttled_429": self.api.throttled,
            "observer_errors": self.api.errors,
        }
        out = Path(self.args.out_dir)
        out.mkdir(parents=True, exist_ok=True)
        path = out / f"qa55-{self.args.stamp}.json"
        path.write_text(
            redact(json.dumps(result, indent=2, ensure_ascii=False)) + "\n", encoding="utf-8"
        )
        say(f"written {path.relative_to(ROOT).as_posix()}")
        print(verdict, flush=True)
        return 0 if passed else 1

    def load_result(self) -> dict[str, Any]:
        """Availability and lost from the QA 5.2 evidence JSON of this k6 run."""
        path = Path(self.args.load_dir) / f"{self.ids['k6_run']}.json"
        if not path.exists():
            return {"error": f"{path.name} missing"}
        body = json.loads(path.read_text(encoding="utf-8"))
        summary, verifier = body.get("summary") or {}, body.get("verifier") or {}
        duration = str((body.get("run") or {}).get("duration") or "10m")
        seconds = sum(
            int(n) * {"h": 3600, "m": 60, "s": 1}[u]
            for n, u in re.findall(r"(\d+)([hms])", duration)
        )
        return {
            "verdict": body.get("verdict"),
            "passed": body.get("passed"),
            "availability_pct": summary.get("availability_pct"),
            "intake_202": summary.get("intake_202"),
            "intake_non_202": summary.get("intake_non_202"),
            "lost": verifier.get("lost"),
            "failed": verifier.get("failed"),
            "duration_s": seconds,
        }


def git(*args: str) -> str:
    done = subprocess.run(  # noqa: S603 - fixed command
        ["git", *args],  # noqa: S607
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    return done.stdout.strip()


def docker_info() -> str:
    done = subprocess.run(
        ["docker", "info", "--format", "{{.ServerVersion}}, {{.NCPU}} CPU, {{.MemTotal}} bytes"],  # noqa: S607
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        check=False,
    )
    return done.stdout.strip()


PROTOCOL = f"""
  ---------------------------------------------------------------- QA 5.5 protocol
  Operator (manager role, web console only, stopwatch visible). Start at GO:
    1. Department  "{DEPT_NAME}"  code {DEPT_CODE}
    2. Category    "{CAT_NAME}"  code {CAT_CODE}, department {DEPT_NAME}, SLA {CAT_SLA_H} h
    3. Crew        "{CREW_NAME}"  department {DEPT_NAME}, any seeded zone
    4. Member      "{MEMBER_NAME}" in that crew (if refused: any active worker; say which)
    5. When a new report in "{CAT_NAME}" appears: triage it, assign it to the new crew
  Nobody runs a docker compose command until the verdict line is printed.
  ---------------------------------------------------------------------------------
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--stamp", required=True, help="UTC stamp of the run, e.g. 20261215T101500Z"
    )
    parser.add_argument("--ready", required=True, help="file written once both logins are done")
    parser.add_argument("--load-done", required=True, help="file the runner writes when k6 is done")
    parser.add_argument("--load-dir", default=str(ROOT / "docs/m3/qa/qa55/load"))
    parser.add_argument("--out-dir", default=str(ROOT / "docs/m3/qa/qa55"))
    parser.add_argument("--laptop", default="")
    parser.add_argument(
        "--api-mode", action="store_true", help="rehearsal: the script is the manager"
    )
    parser.add_argument(
        "--auto-go",
        action="store_true",
        help="GO at the end of the countdown (automated console run, Playwright)",
    )
    args = parser.parse_args(argv)
    if args.api_mode and args.auto_go:
        parser.error("--api-mode and --auto-go exclude each other")
    if not re.fullmatch(r"\d{8}T\d{6}Z", args.stamp):
        parser.error("--stamp must look like 20261215T101500Z")
    observer = Observer(args)
    try:
        return observer.run()
    except StackError as exc:
        say(f"observer stopped: {exc}")
        return 2
    finally:
        observer.stop.set()
        observer.stack.close()


if __name__ == "__main__":
    sys.exit(main())
