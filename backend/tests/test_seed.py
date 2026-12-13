import re
from collections import Counter
from decimal import Decimal
from unittest.mock import Mock

import pytest
from sqlalchemy import func, select

from app.models import Customer, KBArticle, Order, Tenant, Ticket, TicketMessage
from app.seed.common import load_records
from app.seed.seed_kb import seed_kb
from app.seed.seed_tickets import CUSTOMERS, ORDERS, seed_tickets
from app.services import kb_service
from app.services.kb_service import embed_article


def test_help_center_content():
    articles = load_records("kb_articles.json")
    assert len(articles) == len({a["title"] for a in articles}) == 40
    assert {a["category"] for a in articles} == {
        "account",
        "billing",
        "orders",
        "product",
        "shipping",
        "technical",
    }
    for article in articles:
        assert article["title"].strip() and "\n" not in article["title"]
        assert 80 <= len(article["body"].split()) <= 150
        assert article["keywords"] and all(article["keywords"])


def test_ticket_mix_and_order_ownership():
    samples = load_records("sample_tickets.json")
    assert Counter(t["difficulty"] for t in samples) == {"easy": 10, "medium": 10, "hard": 10}
    assert len(CUSTOMERS) == 20
    assert set(CUSTOMERS.values()) == {"free", "pro", "enterprise"}
    owners = {number: name for number, name, *_ in ORDERS}
    assert len(owners) == len(ORDERS) == 30
    assert {row[-1] for row in ORDERS} == {"delivered", "shipped", "processing", "refunded"}
    assert {ticket["customer"] for ticket in samples} == set(CUSTOMERS)
    for sample in samples:
        for number in re.findall(r"ORD-\d+", sample["body"]):
            assert owners[number] == sample["customer"]


def test_embedding_includes_title_and_both_paragraphs(monkeypatch):
    model = Mock()
    monkeypatch.setattr("app.services.kb_service.embedding_model", lambda: model)
    model.embed_documents.return_value = [[1.0] * 768, [0.0] * 768, [1.0] * 768]
    article = load_records("kb_articles.json")[0]
    assert embed_article(article) == pytest.approx([0.7] * 768)
    inputs = model.embed_documents.call_args.args[0]
    assert all(chunk.startswith("search_document: ") for chunk in inputs)
    assert all(
        body in chunk for body, chunk in zip(article["body"].split("\n\n"), inputs[1:], strict=True)
    )
    model.embed_documents.return_value = [[1.0]] * 3
    with pytest.raises(ValueError, match="Invalid embeddings"):
        embed_article(article)


def test_reseeding_preserves_ticket_progress(db):
    seed_tickets(db)
    first = db.scalar(select(Ticket).order_by(Ticket.id))
    first.status = "triaged"
    seed_tickets(db)
    db.expire_all()
    assert first.status == "triaged"
    for table, expected in [
        (Tenant, 1),
        (Customer, 20),
        (Order, 30),
        (Ticket, 30),
        (TicketMessage, 30),
    ]:
        assert db.scalar(select(func.count()).select_from(table)) == expected

    example = db.execute(
        select(Customer.name, Order.status, Order.total)
        .join(Order)
        .where(Order.order_number == "ORD-1234")
    ).one()
    assert tuple(example) == ("Ayesha", "shipped", Decimal("89.99"))


def test_kb_refresh_and_tenant_search(db, monkeypatch):
    near = [1.0, 0.0] + [0.0] * 766
    far = [0.0, 1.0] + [0.0] * 766
    articles = load_records("kb_articles.json")
    for article in articles:
        article["embedding"] = far
    tenant_id = seed_kb(db, articles)
    articles[0]["embedding"] = near
    seed_kb(db, articles)
    assert db.scalar(select(func.count()).select_from(KBArticle)) == 40

    other = Tenant(name="Other", slug="other")
    db.add(other)
    db.flush()
    db.add(
        KBArticle(
            tenant_id=other.id, title="Other", body="Other", category="shipping", embedding=near
        )
    )
    model = Mock()
    model.embed_query.return_value = near
    monkeypatch.setattr(kb_service, "embedding_model", lambda: model)
    results = kb_service.search_knowledge_base(db, "where is my order", tenant_id=tenant_id)
    model.embed_query.assert_called_once_with("search_query: where is my order")
    assert len(results) == 3
    assert results[0].title == articles[0]["title"]
    assert all(row.tenant_id == tenant_id for row in results)
