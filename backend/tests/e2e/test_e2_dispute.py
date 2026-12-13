"""E2: a resolved ticket is disputed; the manager sees before / after / dispute photos that load,
accepts, the ticket reopens and goes to another crew (FR-11, FR-12, §20.4)."""

from __future__ import annotations

import time

from .client import CIVIC, PARKS_CREW, ROADS_CATEGORY, ROADS_CREW, Record, StackClient


def test_e2_accepted_dispute_reopens_and_is_reassigned(stack: StackClient, record: Record) -> None:
    started = time.perf_counter()
    report = stack.report("sara", ROADS_CATEGORY)
    assert report.receipt["status"] == "ACCEPTED"
    work_order = stack.assign(report.ticket_id, ROADS_CREW, triage=True)
    stack.start_work(work_order["id"])
    stack.complete("omar", work_order["id"], report, metres=10)

    key = stack.upload_photo("sara", "DISPUTE", ticket_id=report.ticket_id)
    dispute = stack.call(
        "sara",
        "POST",
        f"{CIVIC}/tickets/{report.ticket_id}/disputes",
        json={"reason": "E2E check: the defect is still there", "media_key": key},
        ok=(201,),
    ).body
    assert (dispute["status"], dispute["work_order_id"]) == ("OPEN", work_order["id"])

    page = stack.call("mona", "GET", f"{CIVIC}/disputes", params={"status": "OPEN", "limit": 100})
    [item] = [d for d in page.body["items"] if d["id"] == dispute["id"]]
    assert item["ticket"]["status"] == "DISPUTED_ESCALATED"
    assert item["crew_id"] == ROADS_CREW
    photos = item["photos"]
    assert (len(photos["before"]), len(photos["after"])) == (1, 1)
    loaded = [
        stack.photo_status(photo["url"])
        for photo in (*photos["before"], *photos["after"], photos["dispute"])
    ]
    assert loaded == [200, 200, 200]

    decided = stack.call(
        "mona",
        "POST",
        f"{CIVIC}/disputes/{dispute['id']}/decision",
        json={"decision": "ACCEPT", "reason": "E2E check: accepted"},
    ).body
    assert decided["status"] == "ACCEPTED"
    reopened = stack.ticket("mona", report.ticket_id)
    assert (reopened["status"], reopened["resolved_at"]) == ("REOPENED", None)

    again = stack.assign(report.ticket_id, PARKS_CREW, triage=False)
    assert (again["crew_id"], again["status"], again["ticket_status"]) == (
        PARKS_CREW,
        "ACTIVE",
        "ASSIGNED",
    )
    assert again["id"] != work_order["id"]
    record(
        "E2 dispute",
        receipt_accepted_s=report.settle_s,
        photos_loaded="3/3 (200)",
        total_s=round(time.perf_counter() - started, 1),
    )
