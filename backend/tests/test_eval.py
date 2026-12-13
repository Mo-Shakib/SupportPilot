import json
from collections import Counter
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.models import RefundRequest, Ticket
from app.services import eval_service
from app.services.eval_service import Case, Prediction, predict, scores, validate_cases


@pytest.fixture
def cases():
    path = Path(__file__).resolve().parents[2] / "evals" / "eval_tickets.json"
    return [Case.model_validate(row) for row in json.loads(path.read_text(encoding="utf-8"))]


def test_case_labels_and_balance(cases):
    validate_cases(cases)
    assert len({case.subject for case in cases}) == 30
    assert Counter(c.expected_category for c in cases) == {
        category: 5
        for category in ("billing", "shipping", "orders", "product", "technical", "account")
    }
    assert {c.expected_decision for c in cases} == {"auto_resolve", "needs_review", "escalate"}
    with pytest.raises(ValueError):
        validate_cases(cases[:-1] + cases[:1])
    cases[0].expected_kb_article = "Unknown article"
    with pytest.raises(ValueError):
        validate_cases(cases)


def test_score_denominators_and_top_three(cases):
    selected = [cases[0], cases[1], cases[3]]
    predictions = [
        Prediction(
            id=c.id,
            category=c.expected_category,
            decision=c.expected_decision,
            retrieved=["Other", "Third", c.expected_kb_article],
            citation=c.expected_kb_article,
            has_draft=True,
            reason="Test",
        )
        for c in selected
    ]
    predictions[1].decision = "needs_review"
    predictions[1].category = "billing"
    predictions[1].retrieved.insert(0, "Fourth")
    predictions[2].decision = "auto_resolve"
    summary = scores(selected, predictions)
    assert summary["Triage accuracy"] == (2, 3)
    assert summary["Expected article in top 3"] == (2, 3)
    assert summary["Decision accuracy"] == (1, 3)
    assert summary["Auto-resolution precision"] == (1, 2)
    assert summary["Auto-resolution recall"] == (1, 2)
    predictions[0].citation = "Wrong article"
    assert scores(selected, predictions)["Grounded auto-resolutions"] == (0, 2)
    for row in predictions:
        row.decision = "needs_review"
    assert scores(selected, predictions)["Auto-resolution precision"] == (0, 0)
    with pytest.raises(ValueError):
        scores(selected, predictions[::-1])


def test_predict_rolls_back_side_effects_and_hides_labels(db, shop, cases, monkeypatch):
    original = eval_service.run_graph
    seen = []

    def observe(tools):
        seen.append(tools.ticket)
        assert not hasattr(tools.ticket, "expected_decision")
        return original(tools)

    monkeypatch.setattr(eval_service, "run_graph", observe)
    before = db.scalar(select(func.count(Ticket.id)))
    case = cases[7]
    first, second = predict(db, case), predict(db, case)
    assert first == second and first.decision == "escalate"
    assert len(seen) == 2 and seen[0] is not seen[1]
    assert db.scalar(select(func.count(Ticket.id))) == before
    assert db.scalar(select(RefundRequest)) is None
