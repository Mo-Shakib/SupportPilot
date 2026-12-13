from typing import Literal, TypedDict

from pydantic import BaseModel, ConfigDict, Field

Decision = Literal["auto_resolve", "needs_review", "escalate"]


class ModelError(ValueError):
    """A hosted model could not return a usable response."""


class Triage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: Literal["shipping", "billing", "account", "orders", "product", "technical"]
    priority: Literal["low", "medium", "high"]
    sentiment: Literal["neutral", "frustrated", "angry"]
    confidence: float = Field(ge=0, le=1)


class DraftSelection(BaseModel):
    """One-based references into the supplied evidence. Zero means unsupported."""

    article: int = Field(ge=0, le=3)
    paragraph: int = Field(ge=1)


class AgentState(TypedDict, total=False):
    ticket_id: int
    subject: str
    body: str
    customer_id: int | None
    category: str
    priority: str
    sentiment: str
    kb_results: list[dict]
    tool_results: dict
    draft_reply: str
    citation: str | None
    confidence: float
    decision: Decision
    reasoning: str
    blocked: str | None
    tokens_used: int
