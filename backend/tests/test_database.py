"""Run against a pgvector-enabled PostgreSQL database with TEST_DATABASE_URL."""

import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema

from app.models import AgentRun, AuditLog, Base, Customer, KBArticle, Tenant, Ticket, User


@pytest.fixture
def db():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL tests")

    # DDL and data share one uncommitted transaction, isolated from application tables.
    engine = create_engine(url)
    schema = f"test_{uuid4().hex}"
    try:
        with engine.connect() as connection:
            connection.execute(CreateSchema(schema))
            connection.execution_options(schema_translate_map={None: schema})
            Base.metadata.create_all(connection)
            with Session(connection) as session:
                yield session
    finally:
        engine.dispose()


def test_schema_and_vector_search(db):
    connection = db.connection()
    schema = connection.get_execution_options()["schema_translate_map"][None]
    assert set(inspect(connection).get_table_names(schema=schema)) == {
        "tenants", "users", "customers", "orders", "kb_articles", "tickets",
        "ticket_messages", "agent_runs", "audit_logs", "feedback",
    }

    db.add(Tenant(id=1, name="ShopNova", slug="shopnova"))
    db.flush()
    query = [1.0, 0.0] + [0.0] * 766
    other = [0.0, 1.0] + [0.0] * 766
    for title, embedding in [("Billing", other), ("Shipping", query)]:
        db.add(KBArticle(tenant_id=1, title=title, body="Example", category=title, embedding=embedding))
    nearest = select(KBArticle.title).order_by(KBArticle.embedding.cosine_distance(query)).limit(1)
    assert db.scalar(nearest) == "Shipping"


def test_ticket_defaults_and_constraints(db):
    db.add(Tenant(id=1, name="ShopNova", slug="shopnova"))
    db.flush()
    ticket = Ticket(tenant_id=1, subject="Delivery", body="Where is my order?", channel="email")
    db.add(ticket)
    db.flush()
    assert ticket.status == "new"
    assert ticket.priority is None

    with pytest.raises(IntegrityError, match="valid_ticket_status"), db.begin_nested():
        ticket.status = "unknown"
        db.flush()

    with pytest.raises(IntegrityError, match="valid_confidence"), db.begin_nested():
        db.add(AgentRun(ticket_id=ticket.id, confidence=1.1))
        db.flush()


def test_cross_tenant_references_rejected(db):
    db.add_all([Tenant(id=1, name="One", slug="one"), Tenant(id=2, name="Two", slug="two")])
    db.flush()
    db.add(Customer(id=1, tenant_id=1, name="Test", email="customer@example.test"))
    db.add(User(id=1, tenant_id=1, email="agent@example.test", hashed_password="test"))
    ticket = Ticket(tenant_id=1, subject="Test", body="Example", channel="email")
    db.add(ticket)
    db.flush()

    for record in (
        Ticket(tenant_id=2, customer_id=1, subject="Test", body="Example", channel="email"),
        AuditLog(tenant_id=2, user_id=1, action="approve"),
        AuditLog(tenant_id=2, ticket_id=ticket.id, action="approve"),
    ):
        with pytest.raises(IntegrityError, match="foreign key"), db.begin_nested():
            db.add(record)
            db.flush()
