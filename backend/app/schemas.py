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


class TicketSummary(BaseModel):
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
