from .agent.state import Decision, Triage


class AgentResult(Triage):
    ticket_id: int
    draft_reply: str
    citation: str | None
    decision: Decision
    reasoning: str
    tools_used: list[str]
    tokens_used: int
    latency_ms: int
