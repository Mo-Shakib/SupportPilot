from datetime import datetime
from decimal import Decimal
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Timestamped:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Tenant(Base):
    __tablename__ = "tenants"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    slug: Mapped[str] = mapped_column(unique=True)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("tenant_id", "email"),
        UniqueConstraint("tenant_id", "id"),
        CheckConstraint("role IN ('admin', 'agent', 'viewer')", name="valid_user_role"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"))
    email: Mapped[str]
    hashed_password: Mapped[str]
    role: Mapped[str] = mapped_column(server_default="viewer")


class Customer(Timestamped, Base):
    __tablename__ = "customers"
    __table_args__ = (
        UniqueConstraint("tenant_id", "email"),
        UniqueConstraint("tenant_id", "id"),
        CheckConstraint("plan IN ('free', 'pro', 'enterprise')", name="valid_customer_plan"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"))
    name: Mapped[str]
    email: Mapped[str]
    plan: Mapped[str] = mapped_column(server_default="free")


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (CheckConstraint("total >= 0", name="nonnegative_order_total"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    order_number: Mapped[str] = mapped_column(unique=True)
    status: Mapped[str]
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    items_json: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default="[]")


class KBArticle(Base):
    __tablename__ = "kb_articles"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    title: Mapped[str]
    body: Mapped[str]
    category: Mapped[str]
    embedding: Mapped[list[float] | None] = mapped_column(Vector(768))
    embedding_model: Mapped[str] = mapped_column(server_default="nomic-embed-text")


class Ticket(Base):
    __tablename__ = "tickets"
    __table_args__ = (
        # Keep references within the ticket's tenant, even for direct SQL writes.
        ForeignKeyConstraint(["tenant_id", "customer_id"], ["customers.tenant_id", "customers.id"]),
        UniqueConstraint("tenant_id", "id"),
        Index("ix_tickets_tenant_status", "tenant_id", "status"),
        CheckConstraint(
            "status IN ('new', 'triaged', 'waiting_human', 'resolved', 'escalated')",
            name="valid_ticket_status",
        ),
        CheckConstraint("priority IN ('low', 'medium', 'high')", name="valid_ticket_priority"),
        CheckConstraint(
            "sentiment IN ('neutral', 'frustrated', 'angry')", name="valid_ticket_sentiment"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"))
    customer_id: Mapped[int | None]
    subject: Mapped[str]
    body: Mapped[str]
    category: Mapped[str | None]
    priority: Mapped[str | None]
    sentiment: Mapped[str | None]
    status: Mapped[str] = mapped_column(server_default="new")
    channel: Mapped[str]


class TicketMessage(Timestamped, Base):
    __tablename__ = "ticket_messages"
    __table_args__ = (
        CheckConstraint("author_type IN ('customer', 'agent', 'human')", name="valid_author_type"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), index=True)
    author_type: Mapped[str]
    body: Mapped[str]


class AgentRun(Base):
    __tablename__ = "agent_runs"
    __table_args__ = (
        CheckConstraint("confidence BETWEEN 0 AND 1", name="valid_confidence"),
        CheckConstraint(
            "decision IN ('auto_resolve', 'needs_review', 'escalate')", name="valid_decision"
        ),
        CheckConstraint(
            "tokens_used >= 0 AND cost_usd >= 0 AND latency_ms >= 0", name="nonnegative_usage"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), index=True)
    steps_json: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default="[]")
    tools_used: Mapped[list[str]] = mapped_column(JSONB, server_default="[]")
    tokens_used: Mapped[int] = mapped_column(server_default="0")
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(14, 8), server_default="0")
    latency_ms: Mapped[int] = mapped_column(server_default="0")
    confidence: Mapped[float | None]
    decision: Mapped[str | None]


class AuditLog(Timestamped, Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id", "user_id"], ["users.tenant_id", "users.id"]),
        ForeignKeyConstraint(["tenant_id", "ticket_id"], ["tickets.tenant_id", "tickets.id"]),
        Index("ix_audit_logs_tenant_ticket", "tenant_id", "ticket_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"))
    user_id: Mapped[int | None]
    action: Mapped[str]
    ticket_id: Mapped[int | None]
    details_json: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")


class Feedback(Base):
    __tablename__ = "feedback"
    __table_args__ = (CheckConstraint("rating IN ('good', 'bad')", name="valid_rating"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), index=True)
    human_edited: Mapped[bool] = mapped_column(server_default="false")
    rating: Mapped[str]
    note: Mapped[str | None]


class RefundRequest(Timestamped, Base):
    """An internal request for a reviewer. No payment is executed."""

    __tablename__ = "refund_requests"
    __table_args__ = (
        CheckConstraint("amount > 0", name="positive_refund_amount"),
        CheckConstraint("status IN ('pending', 'approved', 'rejected')", name="valid_refund_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), unique=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    reason: Mapped[str]
    status: Mapped[str] = mapped_column(server_default="pending")
