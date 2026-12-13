from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from app.agent import prompts
from app.agent.guardrails import check_draft, decide, redact
from app.agent.state import Triage


def test_triage_requires_structured_output(monkeypatch):
    client = Mock()
    monkeypatch.setattr(prompts, "client", lambda: client)
    monkeypatch.setattr(prompts, "Settings", lambda: Mock(ollama_model="test"))
    reply = client.chat.return_value
    reply.message.content = (
        '{"category":"shipping","priority":"low","sentiment":"neutral","confidence":0.98}'
    )
    reply.prompt_eval_count, reply.eval_count = 120, 25
    classification, tokens = prompts.classify("Tracking", "Where is it?")
    assert client.chat.call_args.kwargs["format"] == Triage.model_json_schema()
    assert classification.category == "shipping" and tokens == 145
    reply.message.content = '{"category":"other","confidence":5}'
    with pytest.raises(ValidationError):
        prompts.classify("Tracking", "Where is it?")


@pytest.mark.parametrize(
    "changes,expected",
    [
        ({"confidence": 0.85}, "auto_resolve"),
        ({"confidence": 0.849}, "needs_review"),
        ({"confidence": 0.60}, "needs_review"),
        ({"confidence": 0.59}, "escalate"),
        ({"category": "technical"}, "needs_review"),
        ({"category": "account"}, "auto_resolve"),
        ({"category": "orders", "body": "Change my $51 purchase"}, "needs_review"),
        ({"sentiment": "angry"}, "needs_review"),
        ({"body": "I want a $50 refund"}, "needs_review"),
        ({"body": "Refund me $50.01", "sentiment": "angry"}, "escalate"),
        ({"body": "My app crashes at checkout"}, "escalate"),
        ({"body": "Can you erase all my data?"}, "escalate"),
        ({"blocked": "Unsafe draft"}, "escalate"),
    ],
)
def test_decision_priority(changes, expected):
    state = dict(
        subject="Question", body="Help", category="shipping", sentiment="neutral", confidence=0.9
    )
    assert decide({**state, **changes})[0] == expected


@pytest.mark.parametrize(
    "reply",
    [
        "We will refund $200",
        "Delivery tomorrow",
        "Guaranteed delivery",
        "See https://example.test/tracking",
        "Order ORD-9999 shipped",
        "My password is example",
    ],
)
def test_block_unsupported_drafts(reply):
    assert check_draft(reply, [{"order_number": "ORD-1234"}], "Tracking") is not None


def test_redaction_before_inference():
    assert (
        redact("a@example.test +1 (555) 555-0199 or 4111 1111 1111 1111")
        == "[EMAIL] [PHONE] or [CARD]"
    )
