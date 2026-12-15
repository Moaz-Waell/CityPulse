"""QA 5.4 sign-up statistics from ``identity_db`` (P7-03 R5). Standard library only:

    make qa54-stats ARGS="--since 2026-12-16T09:00:00Z [--until …] [--sheet <sessions.csv>]"
    uv run --no-project python tests/qa54/kyc_stats.py --since … [--dry-run]

Read-only ``SELECT`` through ``docker compose exec -T postgres psql`` (the QA 5.3 access path,
with ``default_transaction_read_only=on``). Testers are the phones of the session list
(``+2010950000NN``, filtered **inside SQL**) with a ``SIGNUP`` OTP in the window, numbered P1..Pn
by their first ``SIGNUP`` OTP, so a tester who quit early keeps their place in the session order.

Per tester: sign-up duration = first ``SIGNUP`` OTP → first ``kyc_records.submitted_at``; decision
time = submission → ``verified_at`` (VERIFIED) or the ``KYC_REJECTED`` ``audit_log`` row of that
record (REJECTED), else ``n/a``; first try = first record ``VERIFIED``; record count; rejection
reasons; face match of the first record as a bucket only: "match (distance <= 0.6 / stored score
>= 0.4)" — ``face_match_score`` stores 1 - distance (identity/domain/kyc.py). A tester with no
submission counts in ``n`` and as not first-try and not under 3 min.

Phone numbers, names, user ids and National ID values never leave the database: the joins happen
in SQL and the query returns only the fields above. Writes ``docs/m3/qa/qa54/qa54-<stamp>.json``
and prints one line, e.g.
``QA 5.4: n=8 first_try=7/8 (87.5%) signup_median=2m31s signup_p90=3m05s under_3min=6/8 …``.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import statistics
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "docs" / "m3" / "qa" / "qa54"
PHONE_PREFIX = "+2010950000"  # the session list; never a tester's own number
SIGNUP_LIMIT_S = 180
FIRST_TRY_TARGET = 85.0
MIN_SESSIONS = 5
FACE_SCORE_MATCH = 0.4  # = distance 0.6, FACE_DISTANCE_THRESHOLD in identity/domain/kyc.py
AUTO_KIND = "automated API walkthrough, n={n} (not a usability study)"
FACE_MATCH_LABEL = "match (distance <= 0.6 / stored score >= 0.4)"
SHEET_FIELDS = [
    "pseudonym",
    "date_utc",
    "device",
    "sms_mode",
    "stopwatch_s",
    "retakes_front",
    "retakes_back",
    "retakes_selfie",
    "help_given",
    "ease_1_7",
    "cards_deleted",
    "notes",
]
SECRETS = (
    (re.compile(r"eyJ[A-Za-z0-9_.-]{10,}"), "<redacted>"),
    (re.compile(r"https?://\S+"), "<url-redacted>"),
    (re.compile(r"\+?[0-9][0-9 -]{8,}[0-9]"), "<number-redacted>"),  # phones, ID numbers
)

QUERY = """
WITH otp AS (
  SELECT phone_number, min(created_at) AS first_otp
  FROM otp_attempts
  WHERE purpose = 'SIGNUP' AND phone_number LIKE '{prefix}%'
    AND created_at >= '{since}' AND created_at < '{until}'
  GROUP BY phone_number
), testers AS (
  SELECT row_number() OVER (ORDER BY o.first_otp, o.phone_number) AS n, o.first_otp, u.id AS user_id
  FROM otp o
  LEFT JOIN users u ON u.phone_number = o.phone_number AND u.role = 'CITIZEN'
    AND u.id::text NOT LIKE '7c1a0000-%'
), recs AS (
  SELECT k.*,
         row_number() OVER (PARTITION BY k.user_id ORDER BY k.submitted_at, k.id) AS rn,
         count(*) OVER (PARTITION BY k.user_id) AS total
  FROM kyc_records k JOIN testers t ON t.user_id = k.user_id
)
SELECT coalesce(json_agg(json_build_object(
  'n', t.n,
  'account_created', t.user_id IS NOT NULL,
  'signup_s', round(extract(epoch FROM r.submitted_at - t.first_otp)::numeric, 1),
  'first_status', r.status,
  'decision_s', round(extract(epoch FROM coalesce(r.verified_at, a.created_at) - r.submitted_at)
                      ::numeric, 1),
  'decision_source', CASE WHEN r.verified_at IS NOT NULL THEN 'verified_at'
                          WHEN a.created_at IS NOT NULL THEN 'audit_log' END,
  'kyc_records', coalesce(r.total, 0),
  'statuses', (SELECT coalesce(json_agg(x.status ORDER BY x.submitted_at, x.id), '[]'::json)
               FROM kyc_records x WHERE x.user_id = t.user_id),
  'rejection_reasons', (SELECT coalesce(json_agg(x.rejection_reason ORDER BY x.submitted_at, x.id),
                                        '[]'::json)
                        FROM kyc_records x
                        WHERE x.user_id = t.user_id AND x.rejection_reason IS NOT NULL),
  'face_first_record', CASE WHEN r.face_match_score IS NULL THEN NULL
                            WHEN r.face_match_score >= {face} THEN 'match'
                            ELSE 'no match' END
) ORDER BY t.n), '[]'::json)
FROM testers t
LEFT JOIN recs r ON r.user_id = t.user_id AND r.rn = 1
LEFT JOIN LATERAL (
  SELECT min(created_at) AS created_at FROM audit_log
  WHERE action = 'KYC_REJECTED' AND target_type = 'kyc_record' AND target_id = r.id::text
) a ON true;
"""


def redact(text: str) -> str:
    for pattern, mask in SECRETS:
        text = pattern.sub(mask, text)
    return text


def utc(text: str) -> datetime:
    """ISO 8601 with ``Z`` or an offset; the value goes into SQL only in our own format."""
    moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        raise argparse.ArgumentTypeError(f"{text!r} has no time zone (end it with Z)")
    return moment.astimezone(UTC)


def sql_time(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%d %H:%M:%S+00")


def query(since: datetime, until: datetime, letter: str) -> list[dict[str, Any]]:
    sql = QUERY.format(
        prefix=PHONE_PREFIX, since=sql_time(since), until=sql_time(until), face=FACE_SCORE_MATCH
    )
    done = subprocess.run(  # noqa: S603 - fixed command
        [  # noqa: S607
            "docker",
            "compose",
            "exec",
            "-T",
            "-e",
            "PGOPTIONS=-c default_transaction_read_only=on",
            "postgres",
            "psql",
            "-U",
            "postgres",
            "-d",
            "identity_db",
            "-XAt",
            "-v",
            "ON_ERROR_STOP=1",
            "-c",
            sql,
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        stdin=subprocess.DEVNULL,  # never eat an answer piped to make (P7-08)
        check=False,
    )
    if done.returncode != 0:
        first = (done.stderr.strip().splitlines() or ["no output"])[0]
        raise SystemExit(f"kyc_stats: psql failed: {redact(first)}")
    rows: list[dict[str, Any]] = json.loads(done.stdout.strip() or "[]")
    for row in rows:
        row["pseudonym"] = f"{letter}{row.pop('n')}"
    return rows


def read_sheet(path: Path) -> dict[str, dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        missing = set(SHEET_FIELDS) - set(reader.fieldnames or [])
        if missing:
            raise SystemExit(f"kyc_stats: {path.name} lacks columns {sorted(missing)}")
        sheet = {}
        for row in reader:
            name = (row["pseudonym"] or "").strip()
            if not re.fullmatch(r"P\d{1,2}", name):
                raise SystemExit(f"kyc_stats: pseudonym {name!r} is not P1..Pn")
            sheet[name] = {k: (row[k] or "").strip() for k in SHEET_FIELDS}
            for free_text in ("help_given", "notes", "device"):  # typed by a person
                sheet[name][free_text] = redact(sheet[name][free_text])
    return sheet


def number(text: str | None) -> float | None:
    try:
        return float(text) if text not in (None, "") else None
    except ValueError:
        return None


def nearest_rank(values: list[float], pct: float) -> float | None:
    ordered = sorted(values)
    return ordered[max(0, math.ceil(len(ordered) * pct / 100) - 1)] if ordered else None


def fmt_s(seconds: float | None) -> str:
    if seconds is None:
        return "n/a"
    whole = round(seconds)
    return f"{whole // 60}m{whole % 60:02d}s" if seconds >= 60 else f"{seconds:.1f}s"


def summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows)
    signup = [float(r["signup_s"]) for r in rows if r["signup_s"] is not None]
    decision = [float(r["decision_s"]) for r in rows if r["decision_s"] is not None]
    first_try = sum(r["first_status"] == "VERIFIED" for r in rows)
    under = sum(r["signup_s"] is not None and float(r["signup_s"]) < SIGNUP_LIMIT_S for r in rows)
    both = sum(
        r["first_status"] == "VERIFIED" and float(r["signup_s"]) < SIGNUP_LIMIT_S for r in rows
    )
    ease = [e for r in rows if (e := number((r.get("sheet") or {}).get("ease_1_7"))) is not None]
    stopwatch = [
        s for r in rows if (s := number((r.get("sheet") or {}).get("stopwatch_s"))) is not None
    ]
    reasons: dict[str, int] = {}
    for r in rows:
        for reason in r["rejection_reasons"]:
            reasons[reason] = reasons.get(reason, 0) + 1
    return {
        "n": n,
        "submitted": len(signup),
        "first_try": first_try,
        "first_try_pct": round(100 * first_try / n, 1) if n else None,
        "first_try_and_under_3min": both,
        "signup_median_s": round(statistics.median(signup), 1) if signup else None,
        "signup_p90_s": nearest_rank(signup, 90),
        "under_3min": under,
        "decision_median_s": round(statistics.median(decision), 1) if decision else None,
        "decision_max_s": max(decision) if decision else None,
        "ease_median": statistics.median(ease) if ease else None,
        # first record rejected by the liveness step (an automated, non-live selfie: by design)
        "liveness_rejected_first": sum(
            r["first_status"] == "REJECTED" and r["rejection_reasons"][:1] == ["LIVENESS_FAILED"]
            for r in rows
        ),
        "stopwatch_median_s": statistics.median(stopwatch) if stopwatch else None,
        "rejection_reasons": reasons,
        "face_first_record": {
            FACE_MATCH_LABEL: sum(r["face_first_record"] == "match" for r in rows),
            "no match": sum(r["face_first_record"] == "no match" for r in rows),
            "not scored": sum(r["face_first_record"] is None for r in rows),
        },
    }


def verdict(m: dict[str, Any], label: str, *, automated: bool = False) -> str:
    n = m["n"]
    if automated:  # no first-try rate and no pass/fail against the ASR-03 targets for users
        return (
            f"{label}: n={n} signup_median={fmt_s(m['signup_median_s'])} "
            f"signup_p90={fmt_s(m['signup_p90_s'])} "
            f"decision_median={fmt_s(m['decision_median_s'])} "
            f"liveness_rejected_non_live_face={m['liveness_rejected_first']}/{n} (as designed); "
            "ASR-03 targets NOT MEASURED WITH USERS"
        )
    line = (
        f"{label}: n={n} first_try={m['first_try']}/{n} ({m['first_try_pct']}%) "
        f"signup_median={fmt_s(m['signup_median_s'])} signup_p90={fmt_s(m['signup_p90_s'])} "
        f"under_3min={m['under_3min']}/{n} decision_median={fmt_s(m['decision_median_s'])}"
    )
    if m["ease_median"] is not None:
        line += f" ease_median={m['ease_median']}/7"
    return line


def git(*args: str) -> str:
    done = subprocess.run(  # noqa: S603 - fixed command
        ["git", *args],  # noqa: S607
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    return done.stdout.strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--since", type=utc, required=True, help="UTC ISO, e.g. 2026-12-16T09:00Z")
    parser.add_argument("--until", type=utc, default=None, help="UTC ISO (default: now)")
    parser.add_argument(
        "--sheet", type=Path, help="facilitator CSV (sessions.csv), merged by P1..Pn"
    )
    parser.add_argument("--out-dir", type=Path, default=EVIDENCE)
    parser.add_argument("--dry-run", action="store_true", help="print only, write no file")
    parser.add_argument(
        "--automated",
        action="store_true",
        help="the window holds auto_signup.py walkthroughs (A1..An), not testers",
    )
    args = parser.parse_args(argv)
    until = args.until or datetime.now(UTC)
    if args.since >= until:
        parser.error("--since must be before --until")

    rows = query(args.since, until, "A" if args.automated else "P")
    if not rows:
        print("QA 5.4: no sign-up from the session list in this window (nothing written)")
        return 1
    sheet = read_sheet(args.sheet) if args.sheet else {}
    for row in rows:
        row["sheet"] = sheet.get(row["pseudonym"])
    unmatched = sorted(set(sheet) - {r["pseudonym"] for r in rows})
    measures = summarise(rows)
    kind = AUTO_KIND.format(n=measures["n"]) if args.automated else "facilitated sessions"
    label = f"QA 5.4 ({kind})" if args.automated else "QA 5.4"
    line = verdict(measures, label, automated=args.automated)
    if measures["n"] < MIN_SESSIONS and not args.automated:
        line += f"  [only {measures['n']} sessions: fewer than {MIN_SESSIONS}, report and stop]"

    body = {
        "run": {
            "run": f"qa54-{datetime.now(UTC):%Y%m%dT%H%M%SZ}",
            "kind": "automated" if args.automated else "sessions",
            "label": kind,
            "window_utc": [sql_time(args.since), sql_time(until)],
            "commit": git("rev-parse", "--short", "HEAD"),
            "command": "make qa54-stats ARGS=" + json.dumps(" ".join(argv or sys.argv[1:])),
            "source": "identity_db, read-only SELECT (docker compose exec postgres psql)",
            "testers": f"phones of the session list ({PHONE_PREFIX}NN), by first SIGNUP OTP",
            "face_bucket": FACE_MATCH_LABEL,
            "sheet": None if not args.sheet else args.sheet.name,
            "sheet_rows_without_signup": unmatched,
        },
        "verdict": line,
        "targets": {"first_try_pct": FIRST_TRY_TARGET, "signup_s": SIGNUP_LIMIT_S},
        "passed": None
        if args.automated  # a pipeline walkthrough cannot pass or fail ASR-03
        else bool(
            measures["n"] >= MIN_SESSIONS
            and (measures["first_try_pct"] or 0) >= FIRST_TRY_TARGET
            and (measures["signup_median_s"] or 1e9) < SIGNUP_LIMIT_S
        ),
        "measures": measures,
        "testers": rows,
    }
    print(line)
    if unmatched:
        print(f"kyc_stats: sheet rows with no sign-up in the window: {', '.join(unmatched)}")
    if args.dry_run:
        return 0
    args.out_dir.mkdir(parents=True, exist_ok=True)
    path = args.out_dir / f"{body['run']['run']}.json"
    path.write_text(redact_json(body) + "\n", encoding="utf-8")
    print(f"written {path.relative_to(ROOT).as_posix()}")
    return 0


def redact_json(body: dict[str, Any]) -> str:
    """Last guard: no phone- or ID-shaped number survives (timestamps here have separators)."""
    text = json.dumps(body, indent=2, ensure_ascii=False)
    return re.sub(r"\+20[0-9]{9,}|[0-9]{14}", "<redacted>", text)


if __name__ == "__main__":
    sys.exit(main())
