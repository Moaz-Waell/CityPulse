"""P5-02 R7: the six Phase 5 civic push texts (architecture.md §20.6), en + ar.

Every push the civic kernel can build (``pushes_for_move`` for every target status and both
dispute decisions, ``work_order_pushes`` for assign and reassign) renders in both languages, so a
P5-01/P5-02 push is never dead-lettered for a missing text.
"""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from civic.domain import notifications
from civic.domain.notifications import OutgoingPush, pushes_for_move, work_order_pushes
from civic.domain.tickets import TicketSource, TicketStatus
from civic.domain.workflow import Subscriber
from worker.identity.notify import templates
from worker.identity.notify.templates import PUSH_TEMPLATES, TemplateError, render_push

TID = UUID("abcdef01-2345-4678-9abc-def012345678")
REF = "CP-ABCDEF01"
SUBSCRIBERS = [
    Subscriber(uuid4(), TicketSource.REPORTER),
    Subscriber(uuid4(), TicketSource.UPVOTE),
]


def test_phase5_names_match_civic_domain() -> None:
    for name in sorted(notifications.WORKFLOW_TEMPLATES):
        assert getattr(templates, name) == getattr(notifications, name) == name
    assert set(PUSH_TEMPLATES) >= notifications.ALL_TEMPLATES


@pytest.mark.parametrize("name", sorted(notifications.ALL_TEMPLATES))
def test_every_civic_template_has_english_and_arabic(name: str) -> None:
    template = PUSH_TEMPLATES[name]
    assert set(template.title) == set(template.body) == {"en", "ar"}
    if template.body_by is not None:
        for texts in template.body_by[1].values():
            assert set(texts) == {"en", "ar"}


def _built() -> list[OutgoingPush]:
    out: list[OutgoingPush] = []
    for status in TicketStatus:
        out += pushes_for_move(TID, status, SUBSCRIBERS, None)
    for decision, status in notifications.DECISION_STATUS.items():
        out += pushes_for_move(TID, status, SUBSCRIBERS, None, decision=decision)
    out += work_order_pushes(
        TID,
        work_order_id=uuid4(),
        crew_members=[uuid4()],
        actor_user_id=None,
        cancelled_work_order_id=uuid4(),
        old_crew_members=[uuid4()],
    )
    return out


def test_the_kernel_builds_every_phase5_template() -> None:
    assert {p.push.template for p in _built()} == notifications.WORKFLOW_TEMPLATES


@pytest.mark.parametrize("lang", ["en", "ar"])
def test_every_push_the_kernel_builds_renders(lang: str) -> None:
    for item in _built():
        rendered = render_push(item.push.template, {**item.push.params, "lang": lang})
        assert rendered.title, item.push.template
        assert rendered.body, item.push.template
        assert REF in rendered.title, item.push.template
        assert "{" not in rendered.title + rendered.body


def test_english_texts() -> None:
    def en(name: str, **params: str) -> tuple[str, str]:
        r = render_push(name, {"ticket_ref": REF, **params})
        return r.title, r.body

    assert en("WORK_ORDER_ASSIGNED", work_order_id=str(TID)) == (
        f"New job {REF}",
        "Open it to see the location.",
    )
    assert en("WORK_ORDER_CANCELLED")[0] == f"Job {REF} was moved to another crew"
    assert en("TICKET_RESOLVED", ticket_id=str(TID)) == (
        f"{REF} is fixed — please check",
        "Confirm and rate, or dispute within 72 hours.",
    )
    assert en("TICKET_REJECTED", ticket_id=str(TID))[0] == f"{REF} was not accepted"
    assert en("DISPUTE_DECIDED", ticket_id=str(TID), decision="ACCEPTED")[1].startswith(
        "Your dispute was accepted. The crew will return."
    )
    assert en("DISPUTE_DECIDED", ticket_id=str(TID), decision="REJECTED")[1].startswith(
        "Your dispute was reviewed and the ticket is closed."
    )
    assert en("TICKET_UPDATED", ticket_id=str(TID), status="CLOSED_AUTO")[1].startswith(
        "The ticket was closed automatically"
    )


@pytest.mark.parametrize(
    "status", ["RESOLVED", "CLOSED_VERIFIED", "CLOSED_AUTO", "REOPENED", "CLOSED_BY_MANAGER"]
)
def test_ticket_updated_has_a_body_for_every_status_it_is_sent_for(status: str) -> None:
    bodies = {
        lang: render_push(
            "TICKET_UPDATED", {"ticket_ref": REF, "status": status, "lang": lang}
        ).body
        for lang in ("en", "ar")
    }
    assert bodies["en"] != bodies["ar"]


@pytest.mark.parametrize(
    ("name", "params"),
    [
        ("TICKET_UPDATED", {"ticket_ref": REF, "status": "SUBMITTED"}),
        ("DISPUTE_DECIDED", {"ticket_ref": REF, "decision": "ACCEPT"}),
        ("TICKET_RESOLVED", {}),
    ],
)
def test_unknown_choice_or_missing_param_is_permanent(name: str, params: dict[str, str]) -> None:
    with pytest.raises(TemplateError):
        render_push(name, params)


def test_texts_hold_no_names_or_phone_numbers() -> None:
    for name in notifications.WORKFLOW_TEMPLATES:
        template = PUSH_TEMPLATES[name]
        texts = [*template.title.values(), *template.body.values()]
        if template.body_by is not None:
            texts += [t for choice in template.body_by[1].values() for t in choice.values()]
        for text in texts:
            assert "+20" not in text
            assert "{name" not in text
            assert "{phone" not in text
