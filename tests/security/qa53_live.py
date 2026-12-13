"""QA 5.3 on the running stack (P6-04 R3): storage, database, logs, gateway errors.

``make security``; skipped unless ``CP_BASE_URL`` is set. The checks run in file order: the flows
first, then the log scan and the database dump (which look at what the flows left behind), storage,
the gateway errors, and the ``docker compose stop civic`` check last.

Logs, dumps and presigned URLs stay in memory. Verdicts are computed as **counts** before any
``assert``, because pytest prints the values of a failed one.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx
import pytest
from tests.e2e.client import (
    CIVIC,
    EMERGENCY,
    IDENTITY,
    MANIFEST,
    ROADS_CATEGORY,
    StackClient,
    iso_z,
    poll,
)

ROOT = Path(__file__).resolve().parents[2]
LOCAL = ROOT / "local" / "kyc-demo"  # gitignored
CARD = {"id_front": "demo_front.png", "id_back": "demo_back.png", "selfie": "selfie.jpeg"}
#: 14 digits of the demo card. Read at run time, from this untracked file or the variable; they are
#: never printed, recorded or committed.
NATIONAL_ID_FILE = LOCAL / "national_id.txt"
NATIONAL_ID_ENV = "CP_DEMO_NATIONAL_ID"

#: No seeded account has this number, so its OTP row is the only trace it leaves.
PLACEHOLDER_PHONE = "+201000000098"
PROBLEM_JSON = "application/problem+json"
#: The services whose logs must not be empty (every other service is scanned too).
TALKING = ("gateway", "identity", "civic", "emergency", "worker")

#: Columns of ``identity_db`` that hold phone numbers **by design**. ``otp_attempts`` keeps the
#: number because a code is sent before the user row exists (architecture.md §4.1, §15).
PHONE_COLUMNS = {("public.users", "phone_number"), ("public.otp_attempts", "phone_number")}


# ---------------------------------------------------------------- docker compose, in memory
def compose(*args: str, stdin: str | None = None) -> str:
    done = subprocess.run(
        ["docker", "compose", *args],
        cwd=ROOT,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        input=stdin,
        timeout=180,
    )
    if done.returncode != 0:  # the output may hold data: name the command only
        pytest.fail(f"docker compose {' '.join(args[:4])} … exited with {done.returncode}")
    return done.stdout


def psql(database: str, sql: str) -> str:
    return compose(
        "exec", "-T", "postgres", "psql", "-U", "postgres", "-d", database, "-XAtc", sql
    ).strip()


def phones() -> dict[str, str]:
    """Seeded user id → the 10 national digits (found in every way a number can be written)."""
    users = json.loads(MANIFEST.read_text(encoding="utf-8"))["users"]
    return {u["id"]: u["phone_number"][-10:] for u in users}


def national_id() -> str | None:
    value = os.environ.get(NATIONAL_ID_ENV, "")
    if not value and NATIONAL_ID_FILE.is_file():
        value = NATIONAL_ID_FILE.read_text(encoding="ascii")
    value = value.strip()
    if value and not re.fullmatch(r"\d{14}", value):
        pytest.fail("the demo National ID is not 14 ASCII digits")
    return value or None


# ---------------------------------------------------------------- the flows
@dataclass
class Flow:
    ticket_id: str
    photo_url: str = field(repr=False)
    otp_status: int = 0
    sos_status: str = ""
    kyc_record_id: str | None = None
    kyc_status: str | None = None
    kyc_puts: list[int] = field(default_factory=list)
    kyc_expires: set[str] = field(default_factory=set)
    kyc_front_url: str = field(default="", repr=False)


def _kyc(stack: StackClient, flow: Flow) -> None:
    """Ali submits the local demo card: the only way to a real ciphertext in ``kyc_records``."""
    issued = stack.call("ali", "POST", f"{IDENTITY}/kyc/upload-urls", json={}).body
    flow.kyc_record_id = issued["kyc_record_id"]
    for name, file in CARD.items():
        upload = issued["uploads"][name]
        flow.kyc_expires.add(dict(parse_qsl(urlsplit(upload["url"]).query))["X-Amz-Expires"])
        try:
            answer = httpx.put(
                upload["url"], content=(LOCAL / file).read_bytes(), headers=upload["headers"]
            )
        except httpx.TransportError as exc:
            pytest.fail(f"PUT {name} to storage: {type(exc).__name__}")
        flow.kyc_puts.append(answer.status_code)
    flow.kyc_front_url = issued["uploads"]["id_front"]["url"]
    blink = iso_z(datetime.now(UTC) - timedelta(seconds=5))
    stack.call(
        "ali",
        "POST",
        f"{IDENTITY}/kyc",
        json={
            "kyc_record_id": flow.kyc_record_id,
            "liveness": {"challenge": "BLINK", "completed_at": blink},
        },
        ok=(202,),
    )

    def decided() -> bool:
        view = stack.call("ali", "GET", f"{IDENTITY}/kyc/status").body
        flow.kyc_status = view["status"] + (f"/{c}" if (c := view.get("rejection_code")) else "")
        return bool(view["status"] != "PENDING")

    poll(decided, timeout_s=150, every_s=1)


@pytest.fixture(scope="module")
def stack() -> Iterator[StackClient]:
    client = StackClient()
    try:
        client.wait_ready()
        yield client
    finally:
        client.close()


@pytest.fixture(scope="module")
def flow(stack: StackClient) -> Iterator[Flow]:
    """Report and triage; SOS to close; one OTP; e-KYC with the local demo card."""
    report = stack.report("sara", ROADS_CATEGORY)
    stack.call(
        "mona", "POST", f"{CIVIC}/tickets/{report.ticket_id}/triage", json={"severity": "HIGH"}
    )
    photo = stack.ticket("sara", report.ticket_id)["photos"][0]
    done = Flow(report.ticket_id, photo["url"])

    stack.clear_active_alert("ali")
    alert = f"{EMERGENCY}/{stack.sos('ali').reply.body['emergency_id']}"
    steps: tuple[tuple[str, dict[str, str]], ...] = (
        ("acknowledge", {"branch": "AMBULANCE", "sub_type": "UNCONSCIOUS"}),
        ("dispatch", {}),
        ("on-scene", {}),
        ("close", {"note": "QA 5.3 check"}),
    )
    for action, body in steps:
        done.sos_status = stack.call("dina", "POST", f"{alert}/{action}", json=body).body["status"]

    otp = {"phone_number": PLACEHOLDER_PHONE, "purpose": "SIGNUP"}
    done.otp_status = httpx.post(f"{stack.base_url}{IDENTITY}/otp/request", json=otp).status_code
    time.sleep(3)  # the worker prints the code

    try:
        if all((LOCAL / file).is_file() for file in CARD.values()):
            _kyc(stack, done)
        yield done
    finally:
        if done.kyc_record_id is not None:  # Ali back to UNVERIFIED (upsert by fixed id)
            compose("run", "--rm", "-T", "--no-deps", "seed-identity")


# ---------------------------------------------------------------- 0. the flows themselves
def test_flows_ran(flow: Flow, record: Any) -> None:
    record(
        "Flow",
        "report, triage, SOS to close, OTP request, e-KYC with the local demo card",
        sos=flow.sos_status,
        otp_request=flow.otp_status,
        kyc_uploads=flow.kyc_puts or "not exercised",
        kyc=flow.kyc_status or "not exercised",
    )
    assert flow.sos_status == "CLOSED"
    assert flow.otp_status == 202


# ---------------------------------------------------------------- 1. logs
LEAKS = {
    "phone_e164": r"\+20\d{10}",
    "bearer_token": r"Bearer\s+ey",
    "presigned_signature": r"X-Amz-Signature=",
    "sdp": r'"sdp\\?"',
    "ice_candidate": r"a=candidate",
    "refresh_token": r"refresh_token",
    "otp_code": r"OTP[^\n]{0,60}?(?<!\d)\d{6}(?!\d)",
}
#: What ``ConsoleSmsSender`` prints in the worker when ``APP_ENV=local`` (CLAUDE.md §9): the number
#: is masked to its last two digits.
CONSOLE_SMS = re.compile(r"^OTP for \+20…\d{2}: \d{6}$", re.M)


def test_log_patterns_find_planted_leaks(record: Any) -> None:
    """A pattern that matches nothing would make the scan below pass for the wrong reason."""
    planted = {
        "phone_e164": '{"msg": "sent to ' + PLACEHOLDER_PHONE + '"}',
        "bearer_token": "authorization: Bearer eyJhbGciOi",
        "presigned_signature": "GET /media/x.jpg?X-Amz-Signature=00ff",
        "sdp": r'{"msg": "{\"type\": \"call.offer\", \"sdp\": \"v=0\"}"}',
        "ice_candidate": "a=candidate:1 1 udp",
        "refresh_token": '{"refresh_token": "abc"}',
        "otp_code": "OTP for +20…98: 123456",
    }
    missed = [name for name, text in planted.items() if not re.search(LEAKS[name], text)]
    record("Logs", "every pattern finds a planted leak", patterns=len(LEAKS), missed=len(missed))
    assert planted.keys() == LEAKS.keys()
    assert missed == []


def test_logs_hold_no_secret(flow: Flow, record: Any) -> None:
    services = compose("ps", "-a", "--services").split()
    assert set(TALKING) <= set(services)
    digits = [*phones().values(), PLACEHOLDER_PHONE[-10:]]
    card = national_id()
    hits = dict.fromkeys([*LEAKS, "known_phone_digits", "national_id"], 0)
    dirty: set[str] = set()
    lines, silent, console_sms = 0, [], 0
    for service in services:
        text = compose("logs", "--no-color", "--no-log-prefix", service)
        lines += text.count("\n")
        if service in TALKING and not text.strip():
            silent.append(service)
        if service == "worker":  # count the allowed line, then judge the rest
            console_sms = len(CONSOLE_SMS.findall(text))
            text = CONSOLE_SMS.sub("", text)
        found = {name: len(re.findall(pattern, text)) for name, pattern in LEAKS.items()}
        found["known_phone_digits"] = sum(text.count(d) for d in digits)
        found["national_id"] = text.count(card) if card else 0
        for name, count in found.items():
            hits[name] += count
            if count:
                dirty.add(f"{service}:{name}")
    app_env = compose("exec", "-T", "worker", "printenv", "APP_ENV").strip()
    record(
        "Logs",
        f"`docker compose logs` of {len(services)} services",
        lines=lines,
        leaks=sum(hits.values()),
        where=sorted(dirty) or "none",
        console_sms_lines=console_sms,
        app_env=app_env,
    )
    assert silent == []
    assert dirty == set()
    if app_env == "local":
        assert console_sms >= 1, "the console SMS line is the proof that an OTP was really sent"
    else:
        assert console_sms == 0


# ---------------------------------------------------------------- 2. database
def _dump() -> tuple[str, list[tuple[str, str, str]]]:
    """``pg_dump`` of ``identity_db`` and its data as ``(table, column, value)``."""
    text = compose("exec", "-T", "postgres", "pg_dump", "-U", "postgres", "identity_db")
    cells: list[tuple[str, str, str]] = []
    table, columns = "", []
    for line in text.splitlines():
        if not table:
            if start := re.fullmatch(r"COPY (\S+) \((.*)\) FROM stdin;", line):
                table, columns = start[1], [c.strip(' "') for c in start[2].split(",")]
        elif line == r"\.":
            table = ""
        else:
            cells += [(table, c, v) for c, v in zip(columns, line.split("\t"), strict=True)]
    return text, cells


def test_dump_holds_phones_only_where_designed(flow: Flow, record: Any) -> None:
    text, cells = _dump()
    seeded, placeholder = phones(), PLACEHOLDER_PHONE[-10:]
    where = {
        (table, column)
        for table, column, value in cells
        if any(d in value for d in [*seeded.values(), placeholder])
    }
    in_users = sum(
        any(d in value for d in seeded.values())
        for table, column, value in cells
        if (table, column) == ("public.users", "phone_number")
    )
    seeded_elsewhere = sum(
        any(d in value for d in seeded.values())
        for table, column, value in cells
        if (table, column) != ("public.users", "phone_number")
    )
    in_cells = sum(value.count(d) for _, _, value in cells for d in [*seeded.values(), placeholder])
    in_text = sum(text.count(d) for d in [*seeded.values(), placeholder])
    record(
        "Database",
        "`pg_dump identity_db`: phone numbers only in `users.phone_number` and, by design, "
        "`otp_attempts.phone_number`",
        seeded_in_users=f"{in_users}/{len(seeded)}",
        seeded_elsewhere=seeded_elsewhere,
        columns=sorted(f"{t.removeprefix('public.')}.{c}" for t, c in where),
        outside_table_data=in_text - in_cells,
    )
    assert in_users == len(seeded)
    assert seeded_elsewhere == 0
    assert where == PHONE_COLUMNS  # the unused sign-up number is in otp_attempts and nowhere else
    assert in_text == in_cells


#: Runs in the worker, the only holder of the AES key. Input: record id, ciphertext (hex), digits.
_SAME_NUMBER = """
import sys
from uuid import UUID
from citypulse_common.settings import BaseServiceSettings
from worker.identity.kyc.vault import Vault
record, blob, digits = sys.stdin.read().split()
plain = Vault.from_settings(BaseServiceSettings()).decrypt(
    bytes.fromhex(blob), kyc_record_id=UUID(record))
print(int(plain == digits.encode("ascii")))
"""


def test_dump_holds_no_national_id(flow: Flow, record: Any) -> None:
    card = national_id()
    if flow.kyc_record_id is None or card is None:
        record("Database", "`pg_dump identity_db`: National ID", why="no local demo card / number")
        pytest.skip("needs local/kyc-demo/ (see tests/security/README.md)")
    blob = psql(
        "identity_db",
        "SELECT encode(national_id_encrypted, 'hex') FROM kyc_records "
        f"WHERE id = '{flow.kyc_record_id}'",
    )
    stored = len(blob) // 2
    # The stored value decrypts to the digits searched below: "0 matches" is about the right ones.
    stdin = f"{flow.kyc_record_id}\n{blob}\n{card}\n"
    same = stored > 0 and (
        compose("exec", "-T", "worker", "python", "-c", _SAME_NUMBER, stdin=stdin).strip() == "1"
    )
    ascii_digits = int(
        psql(
            "identity_db",
            "SELECT count(*) FROM kyc_records "
            "WHERE encode(national_id_encrypted, 'escape') ~ '[0-9]{14}'",
        )
    )
    text, _ = _dump()
    forms = (card, card.encode().hex())
    matches = sum(text.count(form) for form in forms)
    record(
        "Database",
        "`pg_dump identity_db`: no National ID digits; `national_id_encrypted` is ciphertext",
        kyc=flow.kyc_status,
        ciphertext_bytes=stored,
        decrypts_to_the_number_searched=same,
        plaintext_matches=matches,
        ascii_digit_rows=ascii_digits,
    )
    assert stored > 14
    assert same
    assert (matches, ascii_digits) == (0, 0)


PSQL = ("docker", "compose", "exec", "-T", "postgres", "psql", "-U", "postgres")
INSERT_ONLY = (
    ("identity_svc", "identity_db", "public.audit_log"),
    ("civic_svc", "citypulse_db", "civic.audit_log"),
    ("civic_svc", "citypulse_db", "civic.ticket_status_history"),
    ("emergency_archive", "citypulse_db", "emergency.audit_log"),
    ("emergency_archive", "citypulse_db", "emergency.emergency_status_history"),
)


def test_audit_and_history_are_insert_only(flow: Flow, record: Any) -> None:
    denied, rows = 0, []
    for login, database, table in INSERT_ONLY:
        for statement in (f"UPDATE {table} SET actor_id = actor_id", f"DELETE FROM {table}"):
            sql = f"SET ROLE {login}; {statement} WHERE false"
            done = subprocess.run(
                [*PSQL, "-d", database, "-XAtc", sql],
                cwd=ROOT,
                capture_output=True,
                encoding="utf-8",
            )
            denied += f"permission denied for table {table.split('.')[1]}" in done.stderr
        rows.append(int(psql(database, f"SELECT count(*) FROM {table}")))
    record(
        "Database",
        "runtime logins cannot `UPDATE` or `DELETE` the 5 insert-only tables",
        permission_denied=f"{denied}/{2 * len(INSERT_ONLY)}",
        rows_written_by_the_services=rows,
    )
    assert denied == 2 * len(INSERT_ONLY)
    assert min(rows) > 0  # and inserting still works


# ---------------------------------------------------------------- 3. storage
def _get(url: str) -> tuple[int, str]:
    """Status and S3 error, e.g. ``(403, "AccessDenied: Request has expired")``."""
    try:
        answer = httpx.get(url, timeout=15)
    except httpx.TransportError as exc:
        pytest.fail(f"GET from storage: {type(exc).__name__}")
    if answer.status_code == 200:
        return 200, ""
    code = re.search(r"<Code>([^<]*)</Code>", answer.text)
    message = re.search(r"<Message>([^<]*)</Message>", answer.text)
    return answer.status_code, f"{code and code[1]}: {message and message[1]}"


def _with_query(url: str, **changes: str) -> str:
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query.update(changes)
    return urlunsplit(parts._replace(query=urlencode(query)))


def _anonymous(url: str) -> str:
    return urlunsplit(urlsplit(url)._replace(query=""))


def test_media_needs_a_valid_fresh_signature(flow: Flow, record: Any) -> None:
    url = flow.photo_url
    query = dict(parse_qsl(urlsplit(url).query))
    signature = query["X-Amz-Signature"]
    tampered = signature[:-1] + ("0" if signature[-1] != "0" else "1")
    old = (datetime.now(UTC) - timedelta(minutes=16)).strftime("%Y%m%dT%H%M%SZ")
    answers = {
        "presigned": _get(url),
        "anonymous": _get(_anonymous(url)),
        "one_signature_character_changed": _get(_with_query(url, **{"X-Amz-Signature": tampered})),
        "dated_16_min_ago": _get(_with_query(url, **{"X-Amz-Date": old})),
    }
    record(
        "Storage",
        "civic photo in `media`",
        expires_s=query["X-Amz-Expires"],
        **{name: f"{status} {why}".strip() for name, (status, why) in answers.items()},
    )
    assert query["X-Amz-Expires"] == "900"
    assert answers.pop("presigned")[0] == 200
    assert {status for status, _ in answers.values()} == {403}
    assert "expired" in answers["dated_16_min_ago"][1]  # refused for its age, not its signature


def test_kyc_bucket_is_private_and_encrypted(flow: Flow, record: Any) -> None:
    if flow.kyc_record_id is None:
        record("Storage", "ID card photo in `kyc-private`", why="no local demo card")
        pytest.skip("needs local/kyc-demo/ (see tests/security/README.md)")
    url = _anonymous(flow.kyc_front_url)
    anonymous = _get(url)
    path = urlsplit(url).path.lstrip("/")  # kyc-private/{user}/{record}/id_front.jpg
    # Root credentials from the container's own secret files, as infra/minio/init.sh does.
    script = (
        'export MC_HOST_s="http://$(cat /run/secrets/minio_root_user):'
        '$(cat /run/secrets/minio_root_password)@localhost:9000"; mc stat --json "s/$1"'
    )
    stat = json.loads(compose("exec", "-T", "minio", "sh", "-c", script, "sh", path))
    algorithm = stat["metadata"].get("X-Amz-Server-Side-Encryption")
    record(
        "Storage",
        "ID card photo in `kyc-private`",
        presigned_put=flow.kyc_puts,
        expires_s=sorted(flow.kyc_expires),
        anonymous=f"{anonymous[0]} {anonymous[1]}",
        mc_stat_sse=algorithm,
    )
    assert flow.kyc_puts == [200, 200, 200]
    assert flow.kyc_expires == {"900"}
    assert stat["size"] > 0  # the object exists, so the 403 is not a hidden 404
    assert anonymous[0] == 403
    assert algorithm == "AES256"


# ---------------------------------------------------------------- 4. gateway errors
def _assert_problem(answer: httpx.Response, statuses: tuple[int, ...], code: str) -> None:
    assert answer.status_code in statuses
    assert answer.headers["content-type"] == PROBLEM_JSON
    body = answer.json()
    assert {"type", "title", "status", "code"} <= body.keys()
    assert (body["status"], body["code"]) == (answer.status_code, code)


def test_gateway_404(stack: StackClient, record: Any) -> None:
    answer = httpx.get(f"{stack.base_url}/api/nope")
    record(
        "Gateway", "unknown `/api/*` path", status=answer.status_code, code=answer.json()["code"]
    )
    _assert_problem(answer, (404,), "NOT_FOUND")


def test_gateway_413(stack: StackClient, record: Any) -> None:
    body = json.dumps({"padding": "x" * 20_000})
    answer = httpx.post(
        f"{stack.base_url}{EMERGENCY}/sos",
        content=body,
        headers={"Content-Type": "application/json"},
    )
    code = answer.json()["code"]
    record("Gateway", "SOS with a 20 KB body", status=answer.status_code, code=code)
    _assert_problem(answer, (413,), "PAYLOAD_TOO_LARGE")


def _login_burst(stack: StackClient) -> tuple[int, httpx.Response]:
    """Empty bodies: they count against the limit and name no account."""
    for sent in range(1, 31):
        answer = httpx.post(f"{stack.base_url}{IDENTITY}/auth/login", json={})
        if answer.status_code == 429:
            return sent, answer
    pytest.fail("30 logins in a row and no 429")


def test_gateway_429(stack: StackClient, record: Any) -> None:
    sent, answer = _login_burst(stack)
    code = answer.json()["code"]
    record("Gateway", "login burst", status=answer.status_code, code=code, after_requests=sent)
    _assert_problem(answer, (429,), "RATE_LIMITED")


@pytest.mark.xfail(strict=True, reason="P0-01: the gateway sends no Retry-After on 429 (report §6)")
def test_gateway_429_says_when_to_retry(stack: StackClient, record: Any) -> None:
    _, answer = _login_burst(stack)
    header = answer.headers.get("Retry-After")
    record("Gateway", "429 carries `Retry-After` (SAD Table 4.9)", retry_after=header or "missing")
    assert header is not None


@pytest.mark.xfail(strict=True, reason="P0-01: gateway problem bodies have no trace_id (report §6)")
def test_gateway_problem_names_the_trace(stack: StackClient, record: Any) -> None:
    answer = httpx.get(f"{stack.base_url}/api/nope")
    found = "trace_id" in answer.json()
    record(
        "Gateway",
        "problem bodies of the gateway carry `trace_id` (SAD §4.7)",
        in_body=found,
        in_x_request_id_header="X-Request-ID" in answer.headers,
    )
    assert found


@pytest.fixture(scope="module")
def civic_stopped(stack: StackClient) -> tuple[httpx.Response, bool]:
    """The answer while ``civic`` is stopped, and whether it came back. Keep its tests last."""
    url = f"{stack.base_url}{CIVIC}/categories"
    compose("stop", "civic")
    try:
        answer = httpx.get(url, timeout=30)
    finally:
        compose("start", "civic")
        back = poll(lambda: httpx.get(url, timeout=30).status_code == 401, timeout_s=90, every_s=1)
    return answer, back


def test_gateway_answers_for_a_stopped_service(
    civic_stopped: tuple[httpx.Response, bool], record: Any
) -> None:
    answer, back = civic_stopped
    code = answer.json()["code"]
    record(
        "Gateway",
        "`docker compose stop civic`",
        status=answer.status_code,
        code=code,
        civic_back=back,
    )
    _assert_problem(answer, (502, 503), "SERVICE_UNAVAILABLE")
    assert back


@pytest.mark.xfail(strict=True, reason="P0-01: the gateway sends no Retry-After on 503 (report §6)")
def test_gateway_503_says_when_to_retry(
    civic_stopped: tuple[httpx.Response, bool], record: Any
) -> None:
    header = civic_stopped[0].headers.get("Retry-After")
    record("Gateway", "503 carries `Retry-After` (SAD Table 4.9)", retry_after=header or "missing")
    assert header is not None
