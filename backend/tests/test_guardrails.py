import json

import pytest
from app.agent import prompts
from app.agent.guardrails import check_draft, redact
from app.models import AgentRun, KBArticle, TicketMessage
from app.services import kb_service
from app.services.ticket_service import run_agent
from sqlalchemy import select


@pytest.mark.parametrize(
    "text",
    [
        "You'll have it on Friday.",
        "It arrives in two hours.",
        "By 5 PM.",
        "On January 6.",
        "Delivery by 2027-01-05.",
        "In 2 hours.",
        "We will refund you today.",
        "Your passcode is abc123",
        "Card 4111-1111-1111-1111",
        "Guaranteed!",
        "Track at fake.example/abc",
    ],
)
def test_reject_unsupported_claims(text):
    assert check_draft(text, [], "Check your shipping page.")


def test_evidence_must_match():
    link = "https://shipping.example/track/abc"
    order = {"order_number": "ORD-1234", "tracking_url": link}
    assert check_draft(f"Track ORD-1234 at {link}.", [order], "") is None
    assert check_draft(f"Track at {link}/other", [order], "")
    assert check_draft("Delivered in 2 hours", [], "Dispatch in 12 hours.")
    assert check_draft("Delivered in 2 hours", [], "Delivery in 2 hours.") is None
    assert check_draft("We will refund you today.", [order], "Today") == "Unsupported promise"
    order["confirmed_promise"] = "We will refund you today."
    assert check_draft("We will refund you today.", [order], "") is None


def test_redact_formats():
    assert (
        redact("Email jane+test@example.org phone (555) 123-4567") == "Email [EMAIL] phone [PHONE]"
    )
    assert redact("4111111111111111") == "[CARD]"
    assert redact("Your password: sample") == "[PASSWORD]"


def test_refund_promise_escalates_with_recorded_reason(db, shop, monkeypatch):
    article = KBArticle(id=42, title="Refund", category="billing", body="We will refund you $200.")
    monkeypatch.setattr(kb_service, "search_knowledge_base", lambda *a, **kw: [article])
    result = run_agent(db, shop.id, shop.tenant_id)
    assert result.decision == "escalate" and shop.status == "escalated"
    assert not result.draft_reply and "Refund over $50" in result.reasoning
    steps = db.scalar(select(AgentRun.steps_json))
    assert {"step": "guardrail", "blocked": result.reasoning} in steps
    assert not db.scalar(select(TicketMessage).filter_by(author_type="agent"))


def test_pii_removed_before_both_llm_calls_embedding_and_trace(db, shop, monkeypatch):
    shop.subject = "Contact user@example.test"
    shop.body = "Phone +1 (555) 555-0199, card 4111 1111 1111 1111. My password is hidden123"
    calls = []
    complete, search = prompts.complete, kb_service.search_knowledge_base

    def capture_prompt(schema, instructions, payload):
        calls.append(json.dumps(payload))
        return complete(schema, instructions, payload)

    def capture_query(db, query, **kwargs):
        calls.append(query)
        return search(db, query, **kwargs)

    monkeypatch.setattr(prompts, "complete", capture_prompt)
    monkeypatch.setattr(kb_service, "search_knowledge_base", capture_query)
    run_agent(db, shop.id, shop.tenant_id)
    assert len(calls) == 3
    calls.append(json.dumps(db.scalar(select(AgentRun.steps_json))))
    for text in calls:
        for secret, marker in [
            ("user@example.test", "[EMAIL]"),
            ("0199", "[PHONE]"),
            ("4111", "[CARD]"),
            ("hidden123", "[PASSWORD]"),
        ]:
            assert secret not in text and marker in text
