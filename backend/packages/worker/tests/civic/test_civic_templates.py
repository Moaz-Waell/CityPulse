"""P3-02 R6: civic push templates in the one registry, names equal to the civic domain's."""

from __future__ import annotations

from uuid import UUID

import pytest

from civic.domain import notifications
from civic.domain.receipts import FAILURE_CODES, ReceiptStatus
from worker.identity.notify import templates
from worker.identity.notify.templates import PUSH_TEMPLATES, TemplateError, render_push

TID = UUID("abcdef01-2345-4678-9abc-def012345678")


def test_names_match_civic_domain() -> None:
    assert templates.REPORT_ACCEPTED == notifications.REPORT_ACCEPTED
    assert templates.REPORT_MERGED == notifications.REPORT_MERGED
    assert templates.REPORT_FAILED == notifications.REPORT_FAILED
    assert set(PUSH_TEMPLATES) >= notifications.ALL_TEMPLATES


@pytest.mark.parametrize("lang", ["en", "ar"])
def test_accepted_and_merged_render_ticket_ref(lang: str) -> None:
    for status in (ReceiptStatus.ACCEPTED, ReceiptStatus.MERGED):
        push = notifications.push_for(status, TID, None)
        rendered = render_push(push.template, {**push.params, "lang": lang})
        assert "CP-ABCDEF01" in rendered.body
        assert rendered.title


def test_english_texts() -> None:
    accepted = render_push("REPORT_ACCEPTED", {"ticket_ref": "CP-ABCDEF01"})
    assert (accepted.title, accepted.body) == (
        "Report received",
        "Your report CP-ABCDEF01 is now open.",
    )
    merged = render_push("REPORT_MERGED", {"ticket_ref": "CP-ABCDEF01"})
    assert (merged.title, merged.body) == (
        "Added to an existing report",
        "Your report was added to CP-ABCDEF01.",
    )
    failed = render_push("REPORT_FAILED", {"failure_code": "MEDIA_MISSING"})
    assert failed.title == "Report not sent"
    assert failed.body.startswith("Your photos didn't upload completely.")


@pytest.mark.parametrize("code", sorted(FAILURE_CODES))
@pytest.mark.parametrize("lang", ["en", "ar"])
def test_failed_has_a_body_for_every_receipt_failure_code(code: str, lang: str) -> None:
    push = notifications.push_for(ReceiptStatus.FAILED, None, code)
    rendered = render_push(push.template, {**push.params, "lang": lang})
    assert rendered.title
    assert rendered.body


def test_failed_with_unknown_code_is_permanent() -> None:
    with pytest.raises(TemplateError):
        render_push("REPORT_FAILED", {"failure_code": "NOPE"})
