"""E4: a department and category created by the manager reach a citizen within 65 s, without a
restart, and can be reported with (FR-14, QA 5.5 functional half; D5-2: 60 s category cache, no
explicit clear)."""

from __future__ import annotations

import secrets
import time

from .client import CIVIC, Record, StackClient, poll

VISIBLE_LIMIT_S = 65


def test_e4_new_category_is_usable_without_a_restart(stack: StackClient, record: Record) -> None:
    def sees(category_id: int) -> bool:
        rows = stack.call("sara", "GET", f"{CIVIC}/categories").body
        return any(row["id"] == category_id for row in rows)

    tag = secrets.token_hex(4).upper()
    department = category = None
    # The list is cached for 60 s: read it now so the measured delay includes a live cache entry.
    stack.call("sara", "GET", f"{CIVIC}/categories")
    try:
        department = stack.call(
            "mona",
            "POST",
            f"{CIVIC}/departments",
            json={"code": f"E2E_{tag}", "name": f"E2E {tag}"},
            ok=(201,),
        ).body
        category = stack.call(
            "mona",
            "POST",
            f"{CIVIC}/categories",
            json={
                "code": f"E2E_CAT_{tag}",
                "name": f"E2E category {tag}",
                "department_id": department["id"],
                "sla_hours": 24,
            },
            ok=(201,),
        ).body
        created_at = time.perf_counter()
        category_id = category["id"]
        assert poll(lambda: sees(category_id), timeout_s=VISIBLE_LIMIT_S, every_s=0.5), (
            f"category not visible within {VISIBLE_LIMIT_S} s"
        )
        visible_s = round(time.perf_counter() - created_at, 1)

        report = stack.report("sara", category_id)
        record(
            "E4 live config",
            category_visible_s=visible_s,
            receipt=report.receipt["status"],
            receipt_accepted_s=report.settle_s,
        )
        assert report.receipt["status"] == "ACCEPTED"
        assert stack.ticket("mona", report.ticket_id)["category_id"] == category_id
    finally:
        for path, row in (("categories", category), ("departments", department)):
            if row is not None:
                off = stack.call(
                    "mona", "PATCH", f"{CIVIC}/{path}/{row['id']}", json={"is_active": False}
                )
                assert off.body["is_active"] is False
