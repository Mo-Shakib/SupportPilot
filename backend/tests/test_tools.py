import json
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.agent import prompts
from app.agent.state import DraftSelection, Triage
from app.agent.tools import TicketTools
from app.database import get_db
from app.main import app
from app.models import AgentRun, KBArticle, Order, RefundRequest, Ticket, TicketMessage
from app.seed.seed_tickets import seed_tickets
from app.services import kb_service
from app.services.ticket_service import run_agent


@pytest.fixture
def shop(db, monkeypatch):
    seed_tickets(db)
    ticket = db.scalar(select(Ticket).order_by(Ticket.id))
    article = KBArticle(
        id=1,
        tenant_id=ticket.tenant_id,
        title="Track your parcel",
        category="shipping",
        body="Open Orders. Choose Track package.",
    )
    monkeypatch.setattr(kb_service, "search_knowledge_base", lambda *args, **kwargs: [article])

    def complete(schema, instructions, payload):
        if schema is Triage:
            return Triage(
                category="shipping", priority="low", sentiment="neutral", confidence=0.92
            ), 52
        return DraftSelection(article=1, paragraph=1), 123

    monkeypatch.setattr(prompts, "complete", complete)
    return ticket


def test_order_and_customer_scoping(db, shop):
    tools = TicketTools(db, shop)
    assert tools.get_order_status("ORD-1234")["status"] == "shipped"
    assert (
        tools.get_order_status("ORD-1235")
        == tools.get_order_status("ORD-9999")
        == {"error": "order_not_found"}
    )
    assert tools.get_customer(shop.customer_id)["plan"] == "pro"
    assert "error" in tools.get_customer(shop.customer_id + 1)


@pytest.mark.asyncio
async def test_ticket_endpoint_and_retry(db, shop):
    app.dependency_overrides[get_db] = lambda: db
    url = f"/api/tickets/{shop.id}/run-agent"
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            assert (await client.post("/api/tickets/9999/run-agent")).status_code == 404
            response = await client.post(url)
            assert response.status_code == 200
            data = response.json()
            assert (await client.post(url)).json() == data
    finally:
        app.dependency_overrides.pop(get_db)
    assert data["decision"] == "auto_resolve"
    assert data["tools_used"] == ["search_knowledge_base", "get_order_status"]
    assert "ORD-1234 is marked shipped" in data["draft_reply"]
    assert "1. Open Orders." in data["draft_reply"] and data["citation"] in data["draft_reply"]
    assert shop.status == "resolved"
    run = db.scalars(select(AgentRun)).one()
    assert run.tokens_used == 175 and run.latency_ms >= 0
    assert run.steps_json[-1]["result"] == data
    assert (
        db.scalar(select(func.count()).select_from(TicketMessage).filter_by(author_type="agent"))
        == 1
    )


def test_pending_refund_is_logged_but_never_paid(db, shop):
    shop.body = "Please refund me $70 for ORD-1234."
    result = run_agent(db, shop.id, "shopnova")
    assert result.decision == "escalate"
    assert shop.status == "escalated"
    assert result.tools_used == [
        "search_knowledge_base",
        "get_order_status",
        "get_customer",
        "create_refund_request",
        "escalate_to_human",
    ]
    request = db.scalars(select(RefundRequest)).one()
    assert request.status == "pending" and request.amount == Decimal("70")
    assert db.scalar(select(Order.status).filter_by(order_number="ORD-1234")) == "shipped"
    run = db.scalars(select(AgentRun)).one()
    calls = [step for step in run.steps_json if "tool" in step]
    assert [call["tool"] for call in calls] == result.tools_used
    assert all(call["input"] and call["output"] for call in calls)


def test_unknown_order_escalates_without_disclosing_data(db, shop):
    shop.body = "Please refund me $10 for ORD-1235. My email is a@example.test."
    result = run_agent(db, shop.id, "shopnova")
    assert result.decision == "escalate" and not result.draft_reply
    assert "create_refund_request" not in result.tools_used
    assert "a@example.test" not in json.dumps(db.scalar(select(AgentRun.steps_json)))


def test_review_does_not_append_a_reply(db, shop):
    shop.body = "What is your refund policy?"
    result = run_agent(db, shop.id, "shopnova")
    assert result.decision == "needs_review" and shop.status == "waiting_human"
    assert result.tools_used == ["search_knowledge_base", "get_customer"]
    assert not db.scalar(select(TicketMessage).filter_by(author_type="agent"))


def test_full_refund_uses_verified_order_total(db, shop):
    shop.body = "I want a full refund for ORD-1234"
    result = run_agent(db, shop.id, "shopnova")
    assert result.decision == "escalate"
    assert db.scalar(select(RefundRequest.amount)) == Decimal("89.99")


def test_unsupported_source_cannot_auto_resolve(db, shop, monkeypatch):
    monkeypatch.setattr(kb_service, "search_knowledge_base", lambda *args, **kwargs: [])
    result = run_agent(db, shop.id, "shopnova")
    assert result.decision == "escalate"
    assert result.citation is None and not result.draft_reply
    assert not db.scalar(select(TicketMessage).filter_by(author_type="agent"))


@pytest.mark.asyncio
async def test_model_failure_rolls_back_pending_request(db, shop, monkeypatch):
    shop.body = "Please refund me $30 for ORD-1234."
    ticket_id = shop.id
    db.commit()
    original = prompts.complete

    def fail_draft(schema, instructions, payload):
        if schema is DraftSelection:
            assert db.scalar(select(RefundRequest)) is not None
            raise ConnectionError("Ollama offline")
        return original(schema, instructions, payload)

    monkeypatch.setattr(prompts, "complete", fail_draft)
    app.dependency_overrides[get_db] = lambda: db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(f"/api/tickets/{ticket_id}/run-agent")
    finally:
        app.dependency_overrides.pop(get_db)
    assert response.status_code == 503
    assert db.scalar(select(RefundRequest)) is None
    assert db.scalar(select(AgentRun)) is None
    assert db.get(Ticket, ticket_id).status == "new"
