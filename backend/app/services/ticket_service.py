from time import perf_counter

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agent.graph import run_graph
from ..agent.tools import TicketTools
from ..config import ModelSettings
from ..models import AgentRun, Ticket, TicketMessage
from ..schemas import AgentResult
from .quota import reserve_run
from .tracing import trace_run


def run_agent(db: Session, ticket_id: int, tenant_id: int) -> AgentResult | None:
    """Serialize submissions per ticket and commit the decision with its trace."""
    ticket = db.scalar(
        select(Ticket)
        .where(Ticket.id == ticket_id, Ticket.tenant_id == tenant_id)
        .with_for_update(of=Ticket)
    )
    if ticket is None:
        return None

    # A retried POST must not send another reply or request another refund.
    prior = db.scalar(
        select(AgentRun).filter_by(ticket_id=ticket.id).order_by(AgentRun.id.desc()).limit(1)
    )
    if prior is not None:
        return AgentResult.model_validate(prior.steps_json[-1]["result"])

    if ticket.status != "new":
        raise HTTPException(409, "Only new tickets can start an agent run")

    settings = ModelSettings()
    reserve_run(settings)
    started = perf_counter()
    tools = TicketTools(db, ticket)
    state = run_graph(tools)
    elapsed = round((perf_counter() - started) * 1000)
    result = AgentResult(
        ticket_id=ticket.id,
        category=state["category"],
        priority=state["priority"],
        sentiment=state["sentiment"],
        confidence=state["confidence"],
        decision=state["decision"],
        reasoning=state["reasoning"],
        draft_reply=state["draft_reply"],
        citation=state.get("citation"),
        tokens_used=state["tokens_used"],
        tools_used=tools.used,
        latency_ms=elapsed,
    )
    ticket.category, ticket.priority, ticket.sentiment = (
        result.category,
        result.priority,
        result.sentiment,
    )
    if result.decision == "auto_resolve":
        ticket.status = "resolved"
        db.add(TicketMessage(ticket_id=ticket.id, author_type="agent", body=result.draft_reply))
    elif result.decision == "needs_review":
        ticket.status = "waiting_human"

    tools.steps.append({"step": "decide", "result": result.model_dump()})
    db.add(
        AgentRun(
            ticket_id=ticket.id,
            steps_json=tools.steps,
            tools_used=tools.used,
            tokens_used=result.tokens_used,
            cost_usd=0,
            latency_ms=elapsed,
            confidence=result.confidence,
            decision=result.decision,
        )
    )
    db.commit()
    trace_run(settings, result, tools.timings)
    return result
