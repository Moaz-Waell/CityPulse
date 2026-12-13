"""E3: a panic SOS from an UNVERIFIED citizen reaches the console in under a second, is handled to
CLOSED, ends the tracker with 4000 and lands in the archive (FR-06/07/08, QA 5.1, D6-3)."""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta

from .client import EMERGENCY, Record, StackClient, iso_z, poll

RECEIPT_LIMIT_MS = 500
CONSOLE_LIMIT_MS = 1000
ARCHIVE_LIMIT_S = 10


def test_e3_sos_reaches_the_console_and_the_archive(stack: StackClient, record: Record) -> None:
    stack.clear_active_alert("ali")
    with stack.console("dina") as console:
        sos = stack.sos("ali")
        assert sos.reply.status == 201
        assert sos.reply.body["status"] == "RECEIVED"
        assert sos.reply.body["priority"] == "P1"
        alert_id = sos.reply.body["emergency_id"]
        frame = console.wait_for(lambda f: f.is_new_alert(alert_id), timeout_s=5)
        assert frame is not None, "no alert.new on the console within 5 s"
        console_ms = round((frame.at - sos.sent_at) * 1000, 1)
        assert frame.data["alert"]["reporter_kyc_status"] == "UNVERIFIED"
        assert "reporter_phone" not in frame.data["alert"]

        with stack.tracker("ali", sos.reply.body["track_url"]) as tracker:
            assert tracker.wait_for(lambda f: f.type == "ready", timeout_s=5) is not None
            path = f"{EMERGENCY}/{alert_id}"
            steps: tuple[tuple[str, dict[str, str], str], ...] = (
                ("acknowledge", {"branch": "AMBULANCE", "sub_type": "UNCONSCIOUS"}, "ACKNOWLEDGED"),
                ("dispatch", {}, "DISPATCHED"),
                ("on-scene", {}, "ON_SCENE"),
                ("close", {"note": "E2E check"}, "CLOSED"),
            )
            for action, body, status in steps:
                view = stack.call("dina", "POST", f"{path}/{action}", json=body).body
                assert view["status"] == status
            closed_at = time.perf_counter()
            assert tracker.wait_closed(timeout_s=5) == 4000
        updated = console.wait_for(
            lambda f: f.type == "alert.updated" and f.data.get("status") == "CLOSED", timeout_s=5
        )
        assert updated is not None, "no alert.updated CLOSED on the console"

    def archived() -> bool:
        since = iso_z(datetime.now(UTC) - timedelta(hours=1))
        page = stack.call(
            "mona", "GET", f"{EMERGENCY}/history", params={"from": since, "limit": 100}
        )
        return any(i["id"] == alert_id and i["status"] == "CLOSED" for i in page.body["items"])

    assert poll(archived, timeout_s=ARCHIVE_LIMIT_S, every_s=0.25), "not archived within 10 s"
    archive_s = round(time.perf_counter() - closed_at, 2)

    # Recorded before the two latency checks, so a slow run still leaves its numbers.
    record(
        "E3 SOS",
        sos_201_ms=sos.reply.ms,
        alert_new_ms=console_ms,
        tracker_close=4000,
        archive_after_close_s=archive_s,
    )
    assert sos.reply.ms < RECEIPT_LIMIT_MS
    assert console_ms < CONSOLE_LIMIT_MS
