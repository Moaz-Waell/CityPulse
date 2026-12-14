"""Load, measurements and verdicts of the resilience runs (P6-05 R3). ``run_resilience.sh`` injects
the faults and calls this with ``cd backend && uv run python ../tests/resilience/checks.py <cmd>``.

Everything goes through the gateway with the e2e client. Redis and PostgreSQL are reached with
``docker compose exec`` to **read** only (counts, pending deliveries, the status of the planted
receipt); the only writes are the two planted poison entries of F4. No token, phone number,
presigned URL or stream payload is printed or stored: the raw JSON holds ids, codes and timings.

A scenario passes only if every row of its ``checks`` list passes. The limits are those of the
task prompt; a missed limit stays a FAIL in ``results.md``.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import re
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from websockets.exceptions import ConnectionClosed, WebSocketException
from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from tests.e2e.client import (  # noqa: E402 - needs the path above
    ACCOUNTS,
    CIVIC,
    EMERGENCY,
    FINAL_RECEIPTS,
    ROADS_CATEGORY,
    FrameAt,
    Point,
    Socket,
    StackClient,
    StackError,
    iso_z,
    north_of,
    poll,
)

OUT = Path(os.environ.get("OUT_DIR") or ROOT / "docs" / "m3" / "qa" / "resilience")
STREAM = "civic.intake"
GROUP = "civic-workers"


# ---------------------------------------------------------------- shared helpers
def say(text: str) -> None:
    print(f"[{datetime.now(UTC):%H:%M:%S}] {text}", flush=True)


def percentile(values: list[float], pct: float) -> float:
    """Nearest rank: with 10 values the p95 is the largest one."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(len(ordered) * pct / 100) - 1)]


def compose(*args: str) -> str:
    done = subprocess.run(  # noqa: S603
        ["docker", "compose", *args],  # noqa: S607
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        stdin=subprocess.DEVNULL,
        timeout=30,
    )
    if done.returncode != 0:  # stderr may quote arguments: name the command only
        raise StackError(f"docker compose {args[0]} failed (exit {done.returncode})")
    return done.stdout.strip()


def redis(*args: str) -> str:
    """``redis-cli`` inside the container; the password never leaves it."""
    script = 'REDISCLI_AUTH="$(cat /run/secrets/redis_password)" exec redis-cli "$@"'
    return compose("exec", "-T", "redis", "sh", "-c", script, "redis-cli", *args)


def sql(query: str) -> str:
    """One read-only query as the admin login; returns the single value."""
    guarded_query = f"SET default_transaction_read_only = on; {query}"
    out = compose(
        "exec",
        "-T",
        "postgres",
        "psql",
        "-U",
        "postgres",
        "-d",
        "citypulse_db",
        "-qtAc",
        guarded_query,
    )
    return out.splitlines()[-1].strip() if out else ""


def uuid_list(ids: list[str]) -> str:
    """A SQL list of ids that really are UUIDs (an impossible id when there are none)."""
    return ", ".join(f"'{UUID(i)}'" for i in ids) or f"'{UUID(int=0)}'"


class Sync:
    """The signal files shared with ``run_resilience.sh``."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def signal(self, name: str, text: str = "") -> None:
        (self.folder / name).write_text(text, encoding="utf-8", newline="\n")

    def read(self, name: str) -> str:
        return (self.folder / name).read_text(encoding="utf-8")

    def has(self, name: str) -> bool:
        return (self.folder / name).exists()

    def since(self, name: str, origin: float) -> float:
        """Seconds from ``origin`` (``perf_counter``) to the moment ``name`` was signalled."""
        age_s = time.time() - (self.folder / name).stat().st_mtime
        return round(time.perf_counter() - age_s - origin, 2)

    def wait(self, name: str, timeout_s: float = 60) -> None:
        if not poll(lambda: self.has(name), timeout_s=timeout_s, every_s=0.05):
            raise StackError(f"run_resilience.sh did not signal {name}")


def commit() -> str:
    """The commit the run was made from; a dirty tree (docs aside) is named as such."""

    def git(*args: str) -> str:
        done = subprocess.run(  # noqa: S603 - fixed arguments
            ["git", *args],  # noqa: S607
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
        return done.stdout.strip()

    dirty = git("status", "--porcelain", "--", ".", ":!docs")
    return git("rev-parse", "--short", "HEAD") + (" + uncommitted changes" if dirty else "")


class Result:
    """Checks + numbers of one scenario, saved even when the scenario crashes."""

    def __init__(self, scenario: str, title: str, stimulus: str) -> None:
        self.scenario = scenario
        self.title = title
        self.stimulus = stimulus
        self.run = f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}"
        self.checks: list[dict[str, Any]] = []
        self.data: dict[str, Any] = {}

    def check(self, expected: str, measured: Any, passed: bool) -> None:
        self.checks.append({"expected": expected, "measured": str(measured), "passed": passed})
        say(f"{self.scenario} {'PASS' if passed else 'FAIL'}  {expected}  ->  {measured}")

    def note(self, what: str, measured: Any) -> None:
        """An observation without a limit."""
        self.checks.append({"expected": what, "measured": str(measured), "passed": None})
        say(f"{self.scenario} NOTE  {what}  ->  {measured}")

    @property
    def passed(self) -> bool:
        judged = [c["passed"] for c in self.checks if c["passed"] is not None]
        return bool(judged) and all(judged)

    def save(self) -> None:
        OUT.mkdir(parents=True, exist_ok=True)
        body = {
            "scenario": self.scenario,
            "run": self.run,
            "commit": commit(),
            "title": self.title,
            "stimulus": self.stimulus,
            "passed": self.passed,
            "checks": self.checks,
            "data": self.data,
        }
        path = OUT / f"{self.scenario.lower()}-{self.run}.json"
        path.write_text(json.dumps(body, indent=2) + "\n", encoding="utf-8", newline="\n")


def run_guarded(result: Result, body: Callable[[], None]) -> int:
    """Run ``body``; whatever goes wrong becomes a FAIL row, and the file is always written."""
    try:
        body()
    except StackError as exc:  # its text is safe to keep
        result.check("the scenario runs to its end", f"stopped: {exc}", False)
    except Exception as exc:
        result.check("the scenario runs to its end", f"crashed: {type(exc).__name__}", False)
        raise
    finally:
        result.save()
    return 0 if result.passed else 1


# ---------------------------------------------------------------- F1 worker crash
F1_POINTS = 45
#: After these originals Nour reports the same defect from 10 m away.
F1_DUPLICATES = (4, 14, 17, 25, 38)
F1_KILL_AFTER = 20
F1_INTERVAL_S = 0.2
F1_DRAIN_LIMIT_S = 120


def f1(stack: StackClient, sync: Sync) -> int:
    result = Result(
        "F1",
        "Worker crash (QA 5.2)",
        "50 reports at 5/s (45 points ≥ 60 m apart + 5 duplicates 10 m from their original, fixed "
        "Idempotency-Keys); after report 20 `docker compose kill -s SIGKILL worker`, 10 s later "
        "`up -d worker`",
    )

    def body() -> None:
        # 60 m, not 40: a duplicate sits 10 m from its original and must stay > 30 m from every
        # other point, whichever of the two is processed first.
        plan: list[tuple[str, Point]] = []
        for i in range(F1_POINTS):
            point = stack.free_point("sara", ROADS_CATEGORY, separation_m=60)
            plan.append(("sara", point))
            if i in F1_DUPLICATES:
                plan.append(("nour", north_of(point, 10)))
        photos = [stack.upload_photo(who, "INITIAL") for who, _ in plan]
        keys = [str(uuid4()) for _ in plan]
        say(f"F1 prepared {len(plan)} reports")

        statuses: list[int] = []
        intake_ms: list[float] = []
        receipts: list[tuple[str, str]] = []
        sent_s: list[float] = []  # of the reports answered 202, in the order of ``receipts``
        begin = time.perf_counter()
        for i, ((who, point), photo, key) in enumerate(zip(plan, photos, keys, strict=True)):
            time.sleep(max(0.0, begin + i * F1_INTERVAL_S - time.perf_counter()))
            sent = time.perf_counter()
            reply = stack.submit(who, ROADS_CATEGORY, point, photo, idempotency_key=key, ok=None)
            statuses.append(reply.status)
            if reply.status == 202:
                intake_ms.append(reply.ms)
                receipts.append((who, reply.body["receipt_id"]))
                sent_s.append(round(sent - begin, 2))
            if i + 1 == F1_KILL_AFTER:
                sync.signal("f1.kill")
        last_sent = time.perf_counter()
        # Still before the restart: what the killed worker had taken and not finished.
        held = (
            None if sync.has("f1.restarted") else int(redis("XPENDING", STREAM, GROUP).split()[0])
        )
        sync.wait("f1.restarted")
        restarted = time.perf_counter()

        final: dict[str, dict[str, Any]] = {}
        settled_at: dict[str, float] = {}

        def drained() -> bool:
            for who, rid in receipts:
                if rid in settled_at:
                    continue
                final[rid] = stack.call(who, "GET", f"{CIVIC}/receipts/{rid}").body
                if final[rid]["status"] in FINAL_RECEIPTS:
                    settled_at[rid] = time.perf_counter()
            return len(settled_at) == len(receipts)

        # Keep looking past the limit, so a late drain is reported with its real time.
        done = poll(drained, timeout_s=F1_DRAIN_LIMIT_S * 3, every_s=1.0)
        drained_at = max(settled_at.values(), default=restarted)
        drain_s = round(drained_at - restarted, 1)
        by_status: dict[str, int] = {}
        for receipt in final.values():
            by_status[receipt["status"]] = by_status.get(receipt["status"], 0) + 1
        tickets = uuid_list(sorted({r["ticket_id"] for r in final.values() if r["ticket_id"]}))
        # uuid_list() only lets UUIDs into the query text.
        in_db = int(sql(f"SELECT count(*) FROM civic.tickets WHERE id IN ({tickets})"))  # noqa: S608
        pairs = int(
            sql(
                "SELECT count(*) "  # noqa: S608 - UUIDs only
                "FROM civic.tickets a JOIN civic.tickets b ON a.id < b.id "
                "AND a.category_id = b.category_id AND ST_DWithin(a.location, b.location, 30) "
                f"WHERE a.id IN ({tickets}) AND b.id IN ({tickets})"
            )
        )
        accepted, merged = by_status.get("ACCEPTED", 0), by_status.get("MERGED", 0)
        lost = len(plan) - accepted - merged
        # For the drain graph: when each report was sent and became final, from its own receipt.
        took_s = [_receipt_took_s(rid) for _, rid in receipts]
        result.data = {
            "reports": len(plan),
            "send_s": round(last_sent - begin, 1),
            "statuses": statuses,
            "held_by_killed_worker": held,
            "intake_ms": intake_ms,
            "receipts": by_status,
            "settled_after_restart_s": sorted(round(t - restarted, 1) for t in settled_at.values()),
            "drain_after_last_report_s": round(drained_at - last_sent, 1) if done else None,
            "tickets": in_db,
            "kill_requested_at_s": sync.since("f1.kill", begin),
            "worker_started_at_s": sync.since("f1.restarted", begin),
            "timeline": [
                {"sent_s": at, "final_s": None if took is None else round(at + took, 2)}
                for at, took in zip(sent_s, took_s, strict=True)
            ],
        }
        result.check(
            "50 x 202, the worker being down or not",
            f"{statuses.count(202)} x 202",
            statuses == [202] * 50,
        )
        result.check("lost = 0 (every receipt ACCEPTED or MERGED)", lost, lost == 0)
        result.check("QUEUED = 0", by_status.get("QUEUED", 0), not by_status.get("QUEUED"))
        result.check("FAILED = 0", by_status.get("FAILED", 0), not by_status.get("FAILED"))
        result.check(
            "45 tickets + 5 MERGED",
            f"{in_db} tickets, {accepted} ACCEPTED, {merged} MERGED",
            (in_db, accepted, merged) == (45, 45, 5),
        )
        result.check("no two of these tickets within 30 m", f"{pairs} pairs", pairs == 0)
        result.check(
            f"drained ≤ {F1_DRAIN_LIMIT_S} s after the worker restart",
            f"{drain_s} s" if done else f"not drained after {F1_DRAIN_LIMIT_S * 3} s",
            done and drain_s <= F1_DRAIN_LIMIT_S,
        )
        result.note("entries the killed worker held (redelivered after 60-90 s)", held)
        result.note(
            "intake 202 p95 / max",
            f"{percentile(intake_ms, 95)} ms / {max(intake_ms)} ms" if intake_ms else "none",
        )

    return run_guarded(result, body)


def _receipt_took_s(receipt_id: str) -> float | None:
    """Queued -> final of one receipt. Both stamps come from the Docker VM clock."""
    lines = redis("HMGET", f"civic:receipt:{receipt_id}", "status", "created_at", "updated_at")
    status, created, updated = lines.splitlines()
    if status not in FINAL_RECEIPTS:
        return None
    return (datetime.fromisoformat(updated) - datetime.fromisoformat(created)).total_seconds()


# ---------------------------------------------------------------- F2 PostgreSQL pause during SOS
F2_ALERTS = 10
F2_CITIZENS = ("sara", "nour", "ali")
F2_EVERY_S = 1.5


def f2(stack: StackClient, sync: Sync) -> int:
    result = Result(
        "F2",
        "PostgreSQL paused during SOS (QA 5.1)",
        "`docker compose pause postgres` for 20 s; 10 panic SOS in that window (Sara, Nour, Ali in "
        "turn, each cancelled after its alert.new: one active alert per citizen)",
    )

    def body() -> None:
        for who in F2_CITIZENS:
            stack.clear_active_alert(who)
        for who in (*F2_CITIZENS, "dina"):
            stack.renew(who)  # nobody can log in or refresh while PostgreSQL is paused
        statuses: list[int] = []
        receipt_ms: list[float] = []
        console_ms: list[float] = []
        cancel_ms: list[float] = []
        ids: list[str] = []
        alerts: list[dict[str, Any]] = []  # one row per SOS, for the graph
        with stack.console("dina") as console:
            sync.signal("f2.ready")
            sync.wait("f2.paused")
            begin = time.perf_counter()
            for i in range(F2_ALERTS):
                time.sleep(max(0.0, begin + i * F2_EVERY_S - time.perf_counter()))
                who = F2_CITIZENS[i % len(F2_CITIZENS)]
                sos = stack.sos(who, ok=None)
                statuses.append(sos.reply.status)
                receipt_ms.append(sos.reply.ms)
                row = {"sent_s": round(sos.sent_at - begin, 2), "sos_status": sos.reply.status}
                alerts.append(row | {"sos_ms": sos.reply.ms, "alert_new_ms": None})
                if sos.reply.status != 201:
                    continue
                alert_id = sos.reply.body["emergency_id"]
                ids.append(alert_id)
                frame = _alert_new(console, alert_id, timeout_s=2)
                if frame is not None:
                    console_ms.append(round((frame.at - sos.sent_at) * 1000, 1))
                    alerts[-1]["alert_new_ms"] = console_ms[-1]
                cancel_ms.append(stack.cancel_sos(who, alert_id).ms)
            sending_s = round(time.perf_counter() - begin, 1)
            inside = not sync.has("f2.unpausing")
            sync.wait("f2.unpaused")
            unpaused = time.perf_counter()

        def archived() -> bool:
            count = sql(
                "SELECT count(*) FROM emergency.emergencies "  # noqa: S608 - UUIDs only
                f"WHERE status = 'CANCELLED' AND id IN ({uuid_list(ids)})"
            )
            return int(count) == len(ids)

        caught_up = poll(archived, timeout_s=180, every_s=0.5)
        archive_s = round(time.perf_counter() - unpaused, 1)
        p95 = percentile(receipt_ms, 95)
        result.data = {
            "sos_status": statuses,
            "sos_ms": receipt_ms,
            "alert_new_ms": console_ms,
            "cancel_ms": cancel_ms,
            "sending_s": sending_s,
            "archive_s": archive_s if caught_up else None,
            "alerts": alerts,
            "paused_at_s": sync.since("f2.paused", begin),
            "unpaused_at_s": sync.since("f2.unpaused", begin),
        }
        result.check("all 10 sent inside the 20 s pause", f"{sending_s} s", inside)
        result.check("10 x 201", f"{statuses.count(201)} x 201", statuses == [201] * F2_ALERTS)
        result.check("SOS 201 p95 < 500 ms", f"{p95} ms", p95 < 500)
        slowest = max(console_ms, default=0)
        result.check(
            "alert.new on the console for each, < 1 s",
            f"{len(console_ms)}/10, slowest {slowest} ms",
            len(console_ms) == F2_ALERTS and slowest < 1000,
        )
        result.check(
            "10 archive rows ≤ 60 s after unpause",
            f"{len(ids)} rows after {archive_s} s" if caught_up else "incomplete after 180 s",
            caught_up and len(ids) == F2_ALERTS and archive_s <= 60,
        )
        result.note("cancel during the pause, slowest", f"{max(cancel_ms, default=0)} ms")

    return run_guarded(result, body)


def _alert_new(console: Socket, alert_id: str, *, timeout_s: float) -> FrameAt | None:
    return console.wait_for(lambda frame: frame.is_new_alert(alert_id), timeout_s=timeout_s)


# ---------------------------------------------------------------- the console as it is built
class LiveConsole(Socket):
    """The web console's live client (``consoleSocket.ts`` + ``useEmergencyLive.ts``, P6-07).

    After every close it reconnects with back-off (0.5 s doubling to 30 s, jitter; it starts over
    only after a socket stayed open 5 s). After every open it reads ``GET /active``, again and
    again while that fails and the socket is open. ``seen`` holds each alert id once, with the
    time and the source (``feed`` | ``active``) that showed it first: an alert that is not in it
    is not on the dispatcher's screen."""

    BACKOFF_S, BACKOFF_MAX_S, STABLE_OPEN_S, READ_WAIT_MAX_S = 0.5, 30.0, 5.0, 30.0

    def __init__(self, stack: StackClient, who: str) -> None:
        url = stack.base_url.replace("http", "ws", 1) + "/ws/emergency/console"
        super().__init__(url, lambda: stack.token(who), reconnect=True)
        self._stack = stack
        self._who = who
        self.seen: dict[str, tuple[float, str]] = {}
        self.active_reads: list[int] = []  # status of every GET /active, 0 = no answer

    def __enter__(self) -> LiveConsole:
        self.start()
        if self.wait_for_read(timeout_s=10) is False:
            self.stop()
            raise StackError(f"the console did not load ({self.closes}, {self.active_reads})")
        return self

    def __exit__(self, *_: object) -> None:
        self.stop()

    def wait_for_read(self, *, timeout_s: float) -> bool:
        with self._changed:
            return self._changed.wait_for(lambda: 200 in self.active_reads, timeout=timeout_s)

    def wait_seen(self, alert_id: str, *, timeout_s: float) -> tuple[float, str] | None:
        with self._changed:
            self._changed.wait_for(lambda: alert_id in self.seen, timeout=timeout_s)
            return self.seen.get(alert_id)

    def _run(self) -> None:
        attempt = 0
        while not self._stopping.is_set():
            code: int | None = None
            opened_at: float | None = None
            try:
                with connect(self._url, open_timeout=5, close_timeout=2) as ws:
                    self._ws = ws
                    ws.send(json.dumps({"type": "auth", "token": self._token()}))
                    opened_at = time.perf_counter()
                    self._mark(opened=True)
                    threading.Thread(
                        target=self._read_active, args=(len(self.opens),), daemon=True
                    ).start()
                    self._read(ws)
                    code = ws.close_code
            except OSError, TimeoutError, WebSocketException, StackError:
                pass  # not connected, or the handshake was refused: code stays None
            self._mark(opened=False, code=code)
            if opened_at and time.perf_counter() - opened_at >= self.STABLE_OPEN_S:
                attempt = 0
            step = min(self.BACKOFF_MAX_S, self.BACKOFF_S * 2**attempt)
            attempt += 1
            if self._stopping.wait(step / 2 + random.random() * step / 2):  # noqa: S311 - jitter
                return

    def _read(self, ws: Any) -> None:
        while True:
            try:
                text = ws.recv()
                frame = FrameAt(time.perf_counter(), json.loads(text))
                if frame.type == "ping":
                    ws.send(json.dumps({"type": "pong"}))
                    continue
            except ConnectionClosed:
                return
            with self._changed:
                self.frames.append(frame)
                if frame.type == "alert.new":
                    self.seen.setdefault(frame.data["alert"]["id"], (frame.at, "feed"))
                self._changed.notify_all()

    def _read_active(self, opening: int) -> None:
        """``GET /active`` for the ``opening``-th socket, retried while that socket is open."""
        attempt = 0
        while self.connected and len(self.opens) == opening and not self._stopping.is_set():
            try:
                reply = self._stack.call(self._who, "GET", f"{EMERGENCY}/active", ok=None)
                status, retry_after = reply.status, float(reply.retry_after or 0)
            except StackError:
                status, retry_after = 0, 0.0
            with self._changed:
                self.active_reads.append(status)
                if status == 200:
                    now = time.perf_counter()
                    for item in reply.body:
                        self.seen.setdefault(item["alert"]["id"], (now, "active"))
                self._changed.notify_all()
            if status == 200:
                return
            self._stopping.wait(min(self.READ_WAIT_MAX_S, max(2.0**attempt, retry_after)))
            attempt += 1


# ---------------------------------------------------------------- F3 Redis outage
F3_PROBE_EVERY_S = 0.2
F3_LIMIT_S = 30
F3_CODES = {"INTAKE_UNAVAILABLE", "SERVICE_UNAVAILABLE"}
#: architecture.md §18 (D-M3-34): the bound changes when the first 503 has been answered.
F3_BEFORE_LIMIT_MS = 4000
F3_AFTER_LIMIT_MS = 1000
F3_NOT_OBSERVED = "stimulus not observed: no 503 during the Redis outage"


def f3_bounds(probes: list[dict[str, Any]]) -> dict[str, Any]:
    """Split the probes at the moment the first ``503`` arrived.

    A request sent before it (the one that got it included) may take 4 s, whenever it is answered;
    a request sent after it has 1 s. Every answer counts, whatever its status."""
    answers = [p["at_s"] + p["ms"] / 1000 for p in probes if p["status"] == 503]
    first = min(answers, default=math.inf)
    before = [p["ms"] for p in probes if p["at_s"] < first]
    after = [p for p in probes if p["at_s"] >= first]

    def count(status: int) -> dict[str, Any]:
        times = [p["ms"] for p in after if p["status"] == status]
        in_time = sum(ms <= F3_AFTER_LIMIT_MS for ms in times)
        return {"sent": len(times), "within_limit": in_time, "slowest_ms": max(times, default=0)}

    return {
        "first_503_at_s": round(first, 2) if answers else None,
        "before": {
            "sent": len(before),
            "over_1_s": sum(ms > F3_AFTER_LIMIT_MS for ms in before),
            "slowest_ms": max(before, default=0),
        },
        "after": {
            "sent": len(after),
            "within_limit": sum(p["ms"] <= F3_AFTER_LIMIT_MS for p in after),
            "slowest_ms": max((p["ms"] for p in after), default=0),
            "202": count(202),
            "503": count(503),
        },
    }


def f3(stack: StackClient, sync: Sync) -> int:
    result = Result(
        "F3",
        "Redis outage",
        "`docker compose stop redis`, 5 s later `docker compose start redis`, while "
        "`POST /tickets` is sent every 0.2 s and a dispatcher console is connected",
    )

    def body() -> None:
        photo = stack.upload_photo("sara", "INITIAL")
        probe_at = stack.free_point("sara", ROADS_CATEGORY)
        new_photo = stack.upload_photo("nour", "INITIAL")
        new_at = stack.free_point("nour", ROADS_CATEGORY)
        stack.clear_active_alert("ali")
        for who in ("sara", "nour", "ali", "dina"):
            stack.renew(who)

        stop = threading.Event()
        origin = time.perf_counter()
        probes: list[dict[str, Any]] = []

        def probe() -> None:
            """One report; all probes share a point, so they merge into one ticket."""
            sent = time.perf_counter()
            row: dict[str, Any] = {"at_s": round(sent - origin, 3)}
            try:
                reply = stack.submit("sara", ROADS_CATEGORY, probe_at, photo, ok=None)
                row |= {"status": reply.status, "code": reply.code, "ms": reply.ms}
                if reply.status == 202:
                    row["receipt_id"] = reply.body["receipt_id"]
            except StackError as exc:  # no answer at all
                row |= {"status": 0, "code": str(exc).rsplit(" ", 1)[-1]}
                row["ms"] = round((time.perf_counter() - sent) * 1000, 1)
            probes.append(row)

        def keep_probing() -> list[Future[None]]:
            sent: list[Future[None]] = []
            while not stop.wait(F3_PROBE_EVERY_S):
                sent.append(pool.submit(probe))
            return sent

        def new_report(back: float) -> tuple[float | None, str]:
            """Seconds from "Redis is back" to the final receipt of one new report."""
            receipt_id, state = None, "no 202"
            while time.perf_counter() - back < F3_LIMIT_S * 3:
                if receipt_id is None:
                    reply = stack.submit("nour", ROADS_CATEGORY, new_at, new_photo, ok=None)
                    if reply.status == 202:
                        receipt_id = reply.body["receipt_id"]
                else:
                    reply = stack.call("nour", "GET", f"{CIVIC}/receipts/{receipt_id}", ok=None)
                    if reply.status == 200:
                        state = reply.body["status"]
                        if state in FINAL_RECEIPTS:
                            return round(time.perf_counter() - back, 1), state
                time.sleep(0.25)
            return None, state

        def cancel_until_done(alert_id: str) -> None:
            path = f"{EMERGENCY}/{alert_id}/cancel"
            poll(
                lambda: stack.call("ali", "POST", path, json={}, ok=None).status == 200,
                timeout_s=15,
                every_s=0.5,
            )

        def new_alerts(back: float) -> dict[str, Any]:
            """SOS after SOS (each cancelled) until the feed delivers one. An SOS the console got
            only from ``GET /active`` is on the screen too; one in neither place is unseen."""
            refused = unseen = from_active = 0
            shows: list[dict[str, Any]] = []

            def report(heard: float | None) -> dict[str, Any]:
                return {
                    "heard_s": heard,
                    "refused": refused,
                    "unseen": unseen,
                    "from_active": from_active,
                    "shows": shows,
                }

            while time.perf_counter() - back < F3_LIMIT_S * 3:
                sos = stack.sos("ali", ok=None)
                if sos.reply.status != 201:
                    refused += 1
                    time.sleep(0.5)
                    continue
                alert_id = sos.reply.body["emergency_id"]
                shown = console.wait_seen(alert_id, timeout_s=F3_LIMIT_S)
                cancel_until_done(alert_id)
                shows.append(
                    {
                        "sent_after_back_s": round(sos.sent_at - back, 2),
                        "shown_after_ms": shown and round((shown[0] - sos.sent_at) * 1000, 1),
                        "source": shown and shown[1],
                    }
                )
                if shown is None:
                    unseen += 1
                elif shown[1] == "active":
                    from_active += 1
                else:
                    return report(round(shown[0] - back, 1))
            return report(None)

        with (
            LiveConsole(stack, "dina") as console,
            ThreadPoolExecutor(max_workers=64) as pool,
        ):
            try:
                prober = pool.submit(keep_probing)
                sync.signal("f3.ready")
                sync.wait("f3.stopping")
                down = time.perf_counter()
                sync.wait("f3.started")
                back = time.perf_counter()
                alerting = pool.submit(new_alerts, back)
                recovered_s, state = new_report(back)
                alert = alerting.result()
            finally:
                stop.set()
            for sent in prober.result():
                sent.result()
            closes = [
                {"after_back_s": round(at - back, 2), "code": code} for at, code in console.closes
            ]
            opens = len(console.opens)
            active_reads = list(console.active_reads)

        probes.sort(key=lambda row: row["at_s"])
        queued = [p.pop("receipt_id") for p in probes if "receipt_id" in p]
        refused = [p for p in probes if p["status"] == 503]
        other = [p for p in probes if p["status"] not in (202, 503)]
        # An entry whose handler lost Redis is redelivered after 60 s idle + the next 30 s pass.
        kept = [
            stack.wait_receipt("sara", rid, timeout_s=120)["status"] in ("ACCEPTED", "MERGED")
            for rid in queued
        ]
        kept_s = round(time.perf_counter() - back, 1)
        bounds = f3_bounds(probes)
        before, after = bounds["before"], bounds["after"]
        result.data = {
            "redis_stop_requested_at_s": sync.since("f3.stopping", origin),
            "redis_stopped_at_s": sync.since("f3.stopped", origin),
            "redis_start_requested_at_s": sync.since("f3.starting", origin),
            "redis_started_at_s": sync.since("f3.started", origin),
            "bounds": bounds,
            "probes": probes,
            "console_closes": closes,
            "console_opens": opens,
            "console_active_reads": active_reads,
            "alert_after_restart": alert,
        }
        codes = sorted({str(p["code"]) for p in refused})
        result.check(
            "POST /tickets during the outage answers 503, nothing else fails",
            ("" if refused else f"{F3_NOT_OBSERVED}; ")
            + f"{len(refused)} x 503 {codes}, {len(queued)} x 202, "
            f"{len(other)} other {sorted({str(p['code']) for p in other})}",
            bool(refused) and not other and set(codes) <= F3_CODES,
        )
        result.check(
            "first 503 / requests sent before it (that one included): slowest ≤ 4 s",
            f"first 503 {bounds['first_503_at_s'] - round(down - origin, 2):.2f} s after the "
            f"stop was requested; slowest {before['slowest_ms']} ms, {before['over_1_s']} of "
            f"{before['sent']} over 1 s"
            if refused
            else f"{F3_NOT_OBSERVED}; slowest {before['slowest_ms']} ms",
            bool(refused) and before["slowest_ms"] <= F3_BEFORE_LIMIT_MS,
        )
        by_status = "; ".join(
            f"{status}: {after[status]['within_limit']} of {after[status]['sent']} in time, "
            f"slowest {after[status]['slowest_ms']} ms"
            if after[status]["sent"]
            else f"{status}: none sent"
            for status in ("503", "202")
        )
        result.check(
            "after the first 503: every request answers ≤ 1 s, 202 or 503",
            f"slowest {after['slowest_ms']} ms, {after['within_limit']} of {after['sent']} in time "
            f"({by_status})"
            if refused
            else F3_NOT_OBSERVED,
            bool(after["sent"]) and after["within_limit"] == after["sent"],
        )
        result.check(
            "every probe answered 202 ends ACCEPTED/MERGED (redelivery included)",
            f"{sum(kept)}/{len(kept)}, the last one at most {kept_s} s after Redis is back",
            all(kept),
        )
        result.check(
            f"a new report is ACCEPTED ≤ {F3_LIMIT_S} s after Redis is back",
            f"{state}, {recovered_s} s",
            state == "ACCEPTED" and recovered_s is not None and recovered_s <= F3_LIMIT_S,
        )
        result.check(
            f"the console gets alert.new ≤ {F3_LIMIT_S} s after Redis is back",
            f"{alert['heard_s']} s; before it {alert['refused']} SOS answered 503",
            alert["heard_s"] is not None and alert["heard_s"] <= F3_LIMIT_S,
        )
        result.note(
            "SOS accepted but not shown live: answered 201 after the start, in neither the feed "
            f"nor GET /active of the console within {F3_LIMIT_S} s (P6-07)",
            str(alert["unseen"]),
        )
        result.note(
            "SOS the console got from GET /active after a reconnect instead of the feed",
            str(alert["from_active"]),
        )
        result.note(
            "console socket",
            f"closed {[c['code'] for c in closes]}, connected {opens} time(s)"
            if closes
            else "never closed",
        )
        times = result.data
        result.note(
            "Redis: stop requested / stopped / start requested / started",
            f"0 / {times['redis_stopped_at_s'] - times['redis_stop_requested_at_s']:.1f} / "
            f"{times['redis_start_requested_at_s'] - times['redis_stop_requested_at_s']:.1f} / "
            f"{times['redis_started_at_s'] - times['redis_stop_requested_at_s']:.1f} s",
        )

    return run_guarded(result, body)


# ---------------------------------------------------------------- F4 poison message
#: 4 redeliveries, each after 60 s idle + up to 30 s until the next reclaim pass = 360 s at most.
F4_CYCLE_LIMIT_S = 480


def _plant(category_id: object, photo: str, point: Point) -> tuple[str, str]:
    """``XADD`` one entry with a valid envelope; returns (entry id, receipt id)."""
    receipt_id = str(uuid4())
    now = iso_z(datetime.now(UTC))
    data = {
        "receipt_id": receipt_id,
        "reporter_id": ACCOUNTS["sara"],
        "category_id": category_id,
        "location": point.json(),
        "landmark_text": None,
        "media_keys": [photo],
        "upvote_ticket_id": None,
        "submitted_at": now,
    }
    fields = {
        "type": "civic.report.submitted",
        "v": "1",
        "producer": "civic",
        "trace_id": uuid4().hex,
        "occurred_at": now,
        "data": json.dumps(data),
    }
    flat = [text for pair in fields.items() for text in pair]
    return redis("XADD", STREAM, "*", *flat), receipt_id


def _deliveries(entry_id: str) -> int | None:
    """Delivery count while the entry is pending, ``None`` once it is settled."""
    lines = redis("XPENDING", STREAM, GROUP, entry_id, entry_id, "1").split()
    return int(lines[-1]) if len(lines) >= 4 else None


def _dead(source_id: str) -> dict[str, str] | None:
    """Metadata of the dead letter made from ``source_id`` (the CLI prints no payload)."""
    out = compose("exec", "-T", "worker", "python", "-m", "worker.dlq_cli", "list", STREAM)
    for line in out.splitlines():
        if line.endswith(f"source_id={source_id}"):
            fields = dict(part.split("=", 1) for part in line.split() if "=" in part)
            return {"id": line.split()[0], **fields}
    return None


def _follow(entry_id: str) -> tuple[list[dict[str, Any]], dict[str, str] | None, float]:
    """Watch one entry until it is a dead letter. Times count from its ``XADD`` (the entry id)."""
    planted_ms = int(entry_id.split("-")[0])
    started, late_s = time.perf_counter(), _redis_now_s() - planted_ms / 1000

    def age() -> float:
        return round(time.perf_counter() - started + late_s, 1)

    seen: list[dict[str, Any]] = []
    while age() < F4_CYCLE_LIMIT_S:
        count = _deliveries(entry_id)
        if count is not None and (not seen or seen[-1]["delivery"] != count):
            seen.append({"delivery": count, "at_s": age()})
            say(f"F4 {entry_id} delivery {count} at +{seen[-1]['at_s']} s")
        if count is None and (dead := _dead(entry_id)) is not None:
            return seen, dead, age()
        time.sleep(1)
    return seen, None, age()


def _redis_now_s() -> float:
    """Redis's own clock: entry ids use it, and the Docker VM clock can differ from the host's."""
    seconds, micros = redis("TIME").split()
    return int(seconds) + int(micros) / 1e6


def _f4_result() -> Result:
    return Result(
        "F4",
        "Poison message → DLQ → replay",
        "`XADD civic.intake` one valid envelope whose `category_id` is 2^70: it parses, then the "
        "category lookup raises on every delivery",
    )


def f4_plant(stack: StackClient, sync: Sync) -> int:
    state: dict[str, Any] = {}

    def body() -> None:
        photo = stack.upload_photo("sara", "INITIAL")
        point = stack.free_point("sara", ROADS_CATEGORY)
        # 2^70 is a positive integer, so the message parses, but no PostgreSQL integer holds it:
        # the category lookup raises, which the worker treats as transient and retries.
        entry, receipt_id = _plant(2**70, photo, point)
        say(f"F4 planted {entry}")
        time.sleep(3)
        receipt = redis("HGET", f"civic:receipt:{receipt_id}", "status") or "none"
        state["receipt_after_delivery_1"] = receipt
        # For comparison: a field of the wrong type is a PermanentError, never retried.
        malformed, _ = _plant("not-a-number", photo, point)
        _, bad, _ = _follow(malformed)
        state["malformed"] = bad
        deliveries, dead, took = _follow(entry)
        state.update(entry=entry, deliveries=deliveries, dead=dead, dead_after_s=took)
        if dead is None:
            raise StackError(f"entry {entry} is not in {STREAM}.dlq after {took} s")
        sync.signal("f4.state", json.dumps(state))
        sync.signal("f4.dlq_id", dead["id"])

    try:
        body()
        return 0
    except StackError as exc:
        result = _f4_result()
        result.data = state
        result.check("in civic.intake.dlq after 5 deliveries", f"stopped: {exc}", False)
        result.save()
        return 1


def f4_replayed(sync: Sync) -> int:
    result = _f4_result()

    def body() -> None:
        state = json.loads(sync.read("f4.state"))
        dead, malformed = state["dead"], state["malformed"]
        listing, replay = sync.read("f4.list"), sync.read("f4.replay")
        result.data = {**state, "dlq_list": listing.splitlines(), "dlq_replay": replay.splitlines()}
        early = state["receipt_after_delivery_1"]
        result.check(
            "the first failure is retried, not a FAILED receipt",
            f"receipt after delivery 1: {early}",
            early == "none",
        )
        result.check(
            "in civic.intake.dlq after 5 deliveries",
            f"deliveries={dead['deliveries']}, error={dead['error']}, "
            f"{state['dead_after_s']} s after planting",
            dead["deliveries"] == "5",
        )
        leaks = [w for w in ("receipt_id", "reporter_id", "media_keys", "uploads/") if w in listing]
        result.check(
            "`make dlq-list` shows its id and no payload",
            f"id listed: {'yes' if dead['id'] in listing else 'no'}, payload: {leaks or 'none'}",
            dead["id"] in listing and not leaks,
        )
        moved = re.search(rf"{re.escape(dead['id'])} -> (\d+-\d+)", replay)
        result.check(
            "`make dlq-replay id=<id>` puts it back",
            f"new entry {moved[1]}" if moved else "no new entry",
            moved is not None,
        )
        if moved is None:
            return
        deliveries, again, took = _follow(moved[1])
        result.data |= {"replay_deliveries": deliveries, "replay_dead": again, "replay_s": took}
        result.check(
            "the replayed entry fails again and is back in the DLQ",
            f"deliveries={again['deliveries']}, {took} s after the replay" if again else "no",
            again is not None and again["deliveries"] == "5",
        )
        result.note(
            "a malformed field (text as `category_id`) instead",
            f"dead-lettered on delivery {malformed['deliveries']} ({malformed['error']})"
            if malformed
            else "not dead-lettered",
        )

    return run_guarded(result, body)


# ---------------------------------------------------------------- report
def write_report() -> int:
    latest: dict[str, dict[str, Any]] = {}
    runs: dict[str, list[str]] = {}
    for path in sorted(OUT.glob("f[1-4]-*.json")):
        body = json.loads(path.read_text(encoding="utf-8"))
        latest[body["scenario"]] = body
        verdict = "PASS" if body["passed"] else "FAIL"
        runs.setdefault(body["scenario"], []).append(f"[{body['run']}]({path.name}) {verdict}")
    lines = [
        "# Resilience results (`make resilience`, P6-05)",
        "",
        "Written by `tests/resilience/checks.py report`. Each table is the latest run of that "
        "scenario; every run keeps its raw JSON file here.",
        "",
        "| Scenario | Result | Commit of the latest run | All runs (UTC) |",
        "|---|---|---|---|",
    ]
    for name in sorted(latest):
        verdict = "PASS" if latest[name]["passed"] else "**FAIL**"
        source = latest[name].get("commit", "not recorded")
        lines.append(
            f"| {name} {latest[name]['title']} | {verdict} | {source} | {', '.join(runs[name])} |"
        )
    marks = {True: "PASS", False: "**FAIL**", None: "note"}
    for name in sorted(latest):
        body = latest[name]
        lines += [
            "",
            f"## {name} — {body['title']}",
            "",
            f"**Stimulus:** {body['stimulus']}.",
            "",
            "| Expected | Measured | Result |",
            "|---|---|---|",
        ]
        for check in body["checks"]:
            measured = check["measured"].replace("|", "\\|")
            lines.append(f"| {check['expected']} | {measured} | {marks[check['passed']]} |")
    (OUT / "results.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    say(f"wrote {OUT.name}/results.md")
    return 0


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):  # a cp1252 Windows console cannot print "≤"
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Checks of the resilience runs")
    names = ("ready", "f1", "f2", "f3", "f4-plant", "f4-replayed", "report")
    parser.add_argument("command", choices=names)
    parser.add_argument("--sync", type=Path, help="folder for the signal files")
    args = parser.parse_args()
    if args.command == "report":
        return write_report()
    stack = StackClient()
    try:
        if args.command == "ready":
            stack.wait_ready()
            return 0
        if args.sync is None:
            parser.error("--sync is required")
        sync = Sync(args.sync)
        if args.command == "f4-replayed":
            return f4_replayed(sync)
        run = {"f1": f1, "f2": f2, "f3": f3, "f4-plant": f4_plant}[args.command]
        return run(stack, sync)
    finally:
        stack.close()


if __name__ == "__main__":
    sys.exit(main())
