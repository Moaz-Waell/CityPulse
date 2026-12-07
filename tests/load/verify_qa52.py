"""QA 5.2 verifier (P3-05 R5): did every accepted report of the run end in PostgreSQL?

Runs **inside the worker container** (it has the Redis client, SQLAlchemy and the civic DB
secret), fed on stdin:

    docker compose exec -T -e MODE=baseline worker python - < tests/load/verify_qa52.py
    docker compose exec -T -e RUN_START=… -e RUN_END=… -e K6_END=… -e EXPECTED_202=… \
        -e REPORTER_ID=… -e DLQ_START=… worker python - < tests/load/verify_qa52.py

RUN_START/RUN_END = the receipt window (padded); K6_END = when k6 stopped sending, the drain
time is the last receipt's ``updated_at`` minus K6_END (negative = drained before k6 ended).

Read-only: SCAN/HGETALL/XLEN/XPENDING on Redis, SELECT in a READ ONLY transaction on PostgreSQL
(login ``civic_svc``). Never prints a token, a URL, a phone number or a location.

Checks (exit 0 only if all pass):
  (a) receipts found ≥ EXPECTED_202 → else ``lost`` = EXPECTED_202 - found. ``extra`` = found -
      EXPECTED_202 is reported, not failed: a POST that timed out on the client after the API
      queued it leaves a receipt k6 never counted (unknown outcome, see README).
  (b) none left ``QUEUED`` after the drain wait;
  (c) none ``FAILED`` (``on_dead`` already turns committed work into ACCEPTED/MERGED, so every
      FAILED receipt is a real failure);
  (d) each ``ACCEPTED`` receipt's ticket exists with ``intake_receipt_id`` = that receipt; each
      ``MERGED`` receipt's ticket exists;
  (e) no two open tickets of the same category within 30 m, at least one created in the window
      (ASR-02 under load);
  (f) ``XPENDING civic.intake civic-workers`` = 0 and ``XLEN civic.intake.dlq`` = DLQ_START.

Last stdout line: ``VERIFY key=value …`` for run-qa52.sh.
"""

from __future__ import annotations

import asyncio
import os
import sys
import time
from collections import Counter
from datetime import UTC, datetime
from typing import Any

from redis.exceptions import ResponseError
from sqlalchemy import text

from citypulse_common.settings import BaseServiceSettings
from civic.adapters.receipt_store import KEY_PREFIX
from civic.domain.geo import DEDUP_RADIUS_M
from civic.domain.intake import GROUP, STREAM
from civic.domain.receipts import ReceiptStatus
from civic.domain.tickets import OPEN_STATUSES
from worker.runtime.pools import create_module_engine, create_redis

DLQ = f"{STREAM}.dlq"
POLL_S = 5.0
FINAL = {ReceiptStatus.ACCEPTED.value, ReceiptStatus.MERGED.value, ReceiptStatus.FAILED.value}


def _env_time(name: str) -> datetime:
    return datetime.fromisoformat(os.environ[name].replace("Z", "+00:00")).astimezone(UTC)


def _parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)
    except ValueError:
        return None


def _pct(ordered: list[float], pct: float) -> float:
    return ordered[min(len(ordered) - 1, int(len(ordered) * pct / 100))]


async def _scan_run_receipts(
    redis: Any, reporter_id: str, start: datetime, end: datetime
) -> dict[str, dict[str, str]]:
    """Receipts of ``reporter_id`` created inside [start, end], by receipt id."""
    found: dict[str, dict[str, str]] = {}
    async for batch in _scan_batches(redis):
        pipe = redis.pipeline(transaction=False)
        for key in batch:
            pipe.hgetall(key)
        for key, fields in zip(batch, await pipe.execute(), strict=True):
            if not fields or fields.get("reporter_id") != reporter_id:
                continue
            created = _parse_time(fields.get("created_at"))
            if created is not None and start <= created <= end:
                found[key[len(KEY_PREFIX) :]] = fields
    return found


async def _scan_batches(redis: Any) -> Any:
    cursor = 0
    while True:
        cursor, keys = await redis.scan(cursor=cursor, match=f"{KEY_PREFIX}*", count=1000)
        if keys:
            yield keys
        if cursor == 0:
            return


async def _reread(redis: Any, ids: list[str]) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for i in range(0, len(ids), 1000):
        chunk = ids[i : i + 1000]
        pipe = redis.pipeline(transaction=False)
        for rid in chunk:
            pipe.hgetall(f"{KEY_PREFIX}{rid}")
        for rid, fields in zip(chunk, await pipe.execute(), strict=True):
            out[rid] = fields or {"status": "EXPIRED"}
    return out


async def _pending(redis: Any) -> int:
    try:
        info: Any = await redis.xpending(STREAM, GROUP)
    except ResponseError:  # NOGROUP: no consumer group yet = nothing pending
        return 0
    return int(info["pending"] if isinstance(info, dict) else info[0])


async def baseline() -> int:
    redis = create_redis(BaseServiceSettings(service_name="worker"))
    try:
        print(f"DLQ_LEN={await redis.xlen(DLQ)}")
    finally:
        await redis.aclose()
    return 0


async def verify() -> int:
    start, end = _env_time("RUN_START"), _env_time("RUN_END")
    k6_end = _env_time("K6_END") if os.environ.get("K6_END") else end
    expected = int(os.environ["EXPECTED_202"])
    reporter_id = os.environ["REPORTER_ID"]
    dlq_start = int(os.environ["DLQ_START"])
    drain_timeout = float(os.environ.get("DRAIN_TIMEOUT_S", "600"))

    settings = BaseServiceSettings(service_name="worker")
    redis = create_redis(settings)
    engine = create_module_engine("civic", settings)
    try:
        receipts = await _scan_run_receipts(redis, reporter_id, start, end)
        ids = sorted(receipts)
        print(f"receipts in window: {len(ids)} (k6 counted {expected} x 202)")

        waited = time.monotonic()
        while True:
            queued = [r for r, f in receipts.items() if f.get("status") not in FINAL]
            if not queued or time.monotonic() - waited >= drain_timeout:
                break
            print(f"  waiting: {len(queued)} not final after {time.monotonic() - waited:.0f} s")
            await asyncio.sleep(POLL_S)
            receipts = await _reread(redis, ids)

        by_status = Counter(f.get("status", "?") for f in receipts.values())
        by_failure = Counter(
            f.get("failure_code") or "?"
            for f in receipts.values()
            if f.get("status") == ReceiptStatus.FAILED.value
        )
        finals = [_parse_time(f.get("updated_at")) for f in receipts.values()]
        last_final = max((t for t in finals if t is not None), default=None)
        queue_s = sorted(
            (u - c).total_seconds()
            for f in receipts.values()
            if f.get("status") in FINAL
            and (c := _parse_time(f.get("created_at"))) is not None
            and (u := _parse_time(f.get("updated_at"))) is not None
        )
        drain_s = (last_final - k6_end).total_seconds() if last_final else None

        accepted = {
            rid: f["ticket_id"]
            for rid, f in receipts.items()
            if f.get("status") == ReceiptStatus.ACCEPTED.value and f.get("ticket_id")
        }
        merged = {
            rid: f["ticket_id"]
            for rid, f in receipts.items()
            if f.get("status") == ReceiptStatus.MERGED.value and f.get("ticket_id")
        }
        no_ticket = sum(
            1
            for f in receipts.values()
            if f.get("status") in (ReceiptStatus.ACCEPTED.value, ReceiptStatus.MERGED.value)
            and not f.get("ticket_id")
        )

        async with engine.connect() as conn:
            await conn.execute(text("SET TRANSACTION READ ONLY"))
            rows = (
                await conn.execute(
                    text(
                        "SELECT id::text AS id, intake_receipt_id::text AS rid "
                        "FROM civic.tickets WHERE id = ANY(CAST(:ids AS uuid[]))"
                    ),
                    {"ids": sorted(set(accepted.values()) | set(merged.values()))},
                )
            ).all()
            tickets = {r.id: r.rid for r in rows}
            open_states = [s.value for s in OPEN_STATUSES]
            dup_pairs = (
                await conn.execute(
                    text(
                        "SELECT count(*) FROM civic.tickets a JOIN civic.tickets b "
                        "ON a.id < b.id AND a.category_id = b.category_id "
                        "AND ST_DWithin(a.location, b.location, :radius) "
                        "WHERE a.status::text = ANY(:open) AND b.status::text = ANY(:open) "
                        "AND (a.created_at BETWEEN :s AND :e OR b.created_at BETWEEN :s AND :e)"
                    ),
                    {"radius": DEDUP_RADIUS_M, "open": open_states, "s": start, "e": end},
                )
            ).scalar_one()
            window_tickets = (
                await conn.execute(
                    text("SELECT count(*) FROM civic.tickets WHERE created_at BETWEEN :s AND :e"),
                    {"s": start, "e": end},
                )
            ).scalar_one()
            await conn.rollback()

        bad_accepted = sum(1 for rid, tid in accepted.items() if tickets.get(tid) != rid)
        bad_merged = sum(1 for tid in merged.values() if tid not in tickets)
        pending = await _pending(redis)
        dlq_now = int(await redis.xlen(DLQ))
    finally:
        await redis.aclose()
        await engine.dispose()

    found = len(receipts)
    lost = max(0, expected - found)
    extra = max(0, found - expected)
    queued_left = sum(n for s, n in by_status.items() if s not in FINAL)
    failed = by_status.get(ReceiptStatus.FAILED.value, 0)

    checks = {
        "(a) lost == 0": lost == 0,
        "(b) queued_left == 0": queued_left == 0,
        "(c) failed == 0": failed == 0,
        "(d) receipts -> tickets": bad_accepted == 0 and bad_merged == 0 and no_ticket == 0,
        "(e) dup open tickets within 30 m == 0": dup_pairs == 0,
        "(f) xpending == 0 and dlq unchanged": pending == 0 and dlq_now == dlq_start,
    }

    print("receipts by status: " + ", ".join(f"{k}={v}" for k, v in sorted(by_status.items())))
    if by_failure:
        print("failures by code:   " + ", ".join(f"{k}={v}" for k, v in sorted(by_failure.items())))
    print(f"tickets created in window: {window_tickets}")
    print(
        f"accepted->ticket mismatches: {bad_accepted}, merged->missing ticket: {bad_merged}, "
        f"final without ticket_id: {no_ticket}"
    )
    print(f"xpending: {pending}, dlq: {dlq_start} -> {dlq_now}")
    if queue_s:
        print(
            f"queued -> final: med {_pct(queue_s, 50):.1f} s, p95 {_pct(queue_s, 95):.1f} s, "
            f"p99 {_pct(queue_s, 99):.1f} s, max {queue_s[-1]:.1f} s "
            f"({sum(1 for q in queue_s if q > 5)} receipts > 5 s)"
        )
    print(
        f"drain: last receipt final {'n/a' if drain_s is None else f'{drain_s:.1f} s'} after k6 end"
    )
    for name, ok in checks.items():
        print(f"  {'PASS' if ok else 'FAIL'}  {name}")
    verdict = all(checks.values())
    print(
        f"VERIFY result={'PASS' if verdict else 'FAIL'} sent={expected} found={found} "
        f"final={found - queued_left} lost={lost} extra={extra} failed={failed} "
        f"queued_left={queued_left} dup_tickets={dup_pairs} xpending={pending} "
        f"dlq_delta={dlq_now - dlq_start} "
        f"drain_s={'n/a' if drain_s is None else f'{drain_s:.1f}'}"
    )
    return 0 if verdict else 1


def main() -> int:
    if os.environ.get("MODE") == "baseline":
        return asyncio.run(baseline())
    return asyncio.run(verify())


if __name__ == "__main__":
    sys.exit(main())
