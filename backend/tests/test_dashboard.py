from unittest.mock import Mock

import pytest
from sqlalchemy import select

from app.models import AgentRun, Customer, KBArticle, Tenant, Ticket, User
from app.services import kb_service

pytestmark = pytest.mark.asyncio


async def test_create_filter_and_order_details(client, shop):
    customers = (await client.get("/api/customers")).json()
    assert len(customers) == 20 and customers[0]["name"] == "Ayesha"
    payload = {"customer_id": shop.customer_id, "subject": "Tracking", "body": "Where is ORD-1234?"}
    response = await client.post("/api/tickets", json=payload)
    assert response.status_code == 200
    detail = response.json()
    assert detail["status"] == "new" and detail["customer"]["name"] == "Ayesha"
    assert detail["orders"][0]["order_number"] == "ORD-1234"
    assert detail["messages"][0]["body"] == payload["body"]
    path = f"/api/tickets/{detail['id']}"
    assert (await client.post(path + "/run-agent")).status_code == 200
    results = (await client.get("/api/tickets?status=resolved&category=shipping")).json()
    assert [row["id"] for row in results] == [detail["id"]]
    assert (await client.post("/api/tickets", json={**payload, "subject": " "})).status_code == 422


async def test_audit_visible_after_review(client, shop):
    shop.body = "Question about my $75 order."
    path = f"/api/tickets/{shop.id}"
    assert (await client.post(path + "/run-agent")).json()["decision"] == "needs_review"
    assert (await client.post(path + "/approve")).status_code == 200
    detail = (await client.get(path)).json()
    assert detail["status"] == "resolved" and detail["audit_log"][-1]["action"] == "approve"


async def test_summary_empty_and_populated(db, client, shop):
    url = "/api/analytics/summary"
    empty = (await client.get(url)).json()
    assert empty["total_tickets"] == 30 and empty["auto_resolve_rate"] is None
    tickets = db.scalars(select(Ticket).order_by(Ticket.id).limit(2)).all()
    for ticket, decision, duration in zip(
        tickets, ["auto_resolve", "needs_review"], [100, 300], strict=True
    ):
        ticket.category = "shipping"
        db.add(AgentRun(ticket_id=ticket.id, latency_ms=duration, cost_usd=0.01, decision=decision))
    other = Tenant(slug="other", name="Other")
    db.add(other)
    db.flush()
    outsider = Ticket(
        tenant_id=other.id, channel="chat", subject="Hidden", body="Test", category="billing"
    )
    db.add(outsider)
    db.flush()
    db.add(AgentRun(ticket_id=outsider.id, latency_ms=2000, cost_usd=20, decision="escalate"))
    db.commit()
    assert (await client.get(url)).json() == dict(
        total_tickets=30,
        processed_tickets=2,
        auto_resolved=1,
        auto_resolve_rate=0.5,
        avg_response_ms=200,
        total_cost_usd=0.02,
        cost_per_ticket_usd=0.01,
    )
    assert (await client.get("/api/analytics/by-category")).json() == [
        {"category": "shipping", "count": 2},
        {"category": "unclassified", "count": 28},
    ]


async def test_article_publish_search_and_permissions(db, client, monkeypatch):
    model = Mock()
    model.embed_documents.return_value = [[1.0] * 768] * 2
    model.embed_query.return_value = [1.0] * 768
    monkeypatch.setattr(kb_service, "embedding_model", lambda: model)
    article = {"title": "Shipping times", "category": "shipping", "body": "Check your order."}
    response = await client.post("/api/kb/articles", json=article)
    assert response.status_code == 200
    assert (await client.post("/api/kb/articles", json=article)).status_code == 409
    assert "embedding" not in response.json()
    assert db.scalar(select(KBArticle.title)) == article["title"]
    search = await client.get("/api/kb/search", params={"q": "shipping"})
    assert search.json() == [response.json()]
    agent = db.scalar(select(User).filter_by(role="agent"))
    agent.role = "viewer"
    db.commit()
    assert (await client.post("/api/kb/articles", json=article)).status_code == 403
    assert (
        await client.post("/api/tickets", json={"subject": "Test", "body": "Test"})
    ).status_code == 403


async def test_customer_scope(db, client):
    other = Tenant(slug="other", name="Other")
    db.add(other)
    db.flush()
    customer = Customer(tenant_id=other.id, name="Private", email="private@example.test")
    db.add(customer)
    db.commit()
    assert len((await client.get("/api/customers")).json()) == 20
    res = await client.post(
        "/api/tickets", json={"subject": "Test", "body": "Test", "customer_id": customer.id}
    )
    assert res.status_code == 404
