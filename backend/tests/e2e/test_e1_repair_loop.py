"""E1: report → triage → assign → travel → work → completion → rating, and the rating shows up in
``GET /analytics/crew-ratings`` (FR-03/05/09/10/11/14). The 80 m completion is tried first: once
the ticket is RESOLVED it would answer ``409`` instead of ``422 OUTSIDE_GEOFENCE``."""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta

from .client import CIVIC, ROADS_CATEGORY, ROADS_CREW, Record, StackClient, iso_z


def test_e1_repair_loop_ends_in_a_rating_on_the_dashboard(
    stack: StackClient, record: Record
) -> None:
    started = time.perf_counter()
    since = iso_z(datetime.now(UTC) - timedelta(hours=1))
    before = stack.crew_rating_count(ROADS_CREW, since)

    report = stack.report("sara", ROADS_CATEGORY)
    assert report.receipt["status"] == "ACCEPTED"
    work_order = stack.assign(report.ticket_id, ROADS_CREW, triage=True)
    assert work_order["ticket_status"] == "ASSIGNED"
    stack.start_work(work_order["id"])

    far = stack.complete("omar", work_order["id"], report, metres=80, ok=(422,))
    assert far.body["code"] == "OUTSIDE_GEOFENCE"
    assert 75 <= far.body["distance_m"] <= 85
    assert stack.ticket("mona", report.ticket_id)["status"] == "IN_PROGRESS"

    done = stack.complete("omar", work_order["id"], report, metres=10)
    assert (done.body["status"], done.body["ticket_status"]) == ("COMPLETED", "RESOLVED")

    closed = stack.call(
        "sara",
        "POST",
        f"{CIVIC}/tickets/{report.ticket_id}/confirmation",
        json={"speed_rating": 5, "quality_rating": 4, "comment": "E2E check"},
        ok=(201,),
    )
    assert closed.body["status"] == "CLOSED_VERIFIED"
    assert [h["to_status"] for h in closed.body["history"]] == [
        "SUBMITTED",
        "TRIAGED",
        "ASSIGNED",
        "EN_ROUTE",
        "IN_PROGRESS",
        "RESOLVED",
        "CLOSED_VERIFIED",
    ]

    after = stack.crew_rating_count(ROADS_CREW, since)
    assert after == before + 1
    record(
        "E1 repair loop",
        intake_202_ms=report.intake_ms,
        receipt_accepted_s=report.settle_s,
        distance_at_80_m=far.body["distance_m"],
        crew_1_ratings=f"{before} -> {after}",
        total_s=round(time.perf_counter() - started, 1),
    )
