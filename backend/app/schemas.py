from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .agent.state import Decision, Triage

TicketStatus = Literal["new", "triaged", "waiting_human", "resolved", "escalated"]


class AgentResult(Triage):
    ticket_id: int
    draft_reply: str
    citation: str | None
    decision: Decision
    reasoning: str
    tools_used: list[str]
    tokens_used: int
    latency_ms: int


class CustomerInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    plan: str


class OrderInfo(BaseModel):
    order_number: str
    status: str
    total: str
    items_json: list[dict]


class AuditEntry(BaseModel):
    action: str
    user_id: int | None
    created_at: datetime
    reason: str | None


class TicketSummary(BaseModel):
    customer_name: str | None
    id: int
    customer_id: int | None
    subject: str
    channel: str
    status: TicketStatus
    category: str | None
    priority: str | None
    sentiment: str | None
    confidence: float | None
    decision: Decision | None


class Message(BaseModel):
    author_type: str
    body: str
    created_at: datetime


class TicketDetail(TicketSummary):
    customer: CustomerInfo | None
    orders: list[OrderInfo]
    audit_log: list[AuditEntry]
    run_id: int | None
    body: str
    messages: list[Message]
    draft_reply: str | None
    kb_citations: list[dict]
    tool_results: list[dict]
    reasoning: str | None


class EditDraft(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    draft_reply: str = Field(min_length=1, max_length=5000)
    rating: Literal["good", "bad"] = "bad"
    note: str | None = Field(default=None, max_length=1000)


class Escalate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    reason: str = Field(default="Reviewer requested escalation", min_length=1, max_length=1000)


class ReviewResult(BaseModel):
    ticket_id: int
    status: TicketStatus
    draft_reply: str | None


class NewTicket(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    customer_id: int | None = Field(default=None, gt=0)
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=5000)
    channel: Literal["email", "chat", "web"] = "web"


class ArticleInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    title: str = Field(min_length=1, max_length=200)
    category: Literal["shipping", "billing", "account", "orders", "product", "technical"]
    body: str = Field(min_length=1, max_length=5000)
    keywords: list[str] = Field(default_factory=list, max_length=20)


class ArticleResult(BaseModel):
    id: int
    title: str
    category: str
    body: str


class AnalyticsSummary(BaseModel):
    total_tickets: int
    processed_tickets: int
    auto_resolved: int
    auto_resolve_rate: float | None
    avg_response_ms: float | None
    total_cost_usd: float
    cost_per_ticket_usd: float | None


class CategoryCount(BaseModel):
    category: str
    count: int
