"""Tenant-scoped reads and atomic transitions for the human review queue."""

from typing import Literal

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agent.guardrails import check_draft, redact
from ..models import (
    AgentRun,
    AuditLog,
    Customer,
    Feedback,
    Order,
    Ticket,
    TicketMessage,
    User,
)
from ..schemas import (
    AuditEntry,
    EditDraft,
    Message,
    NewTicket,
    ReviewResult,
    TicketDetail,
    TicketSummary,
)


def summary(
    ticket: Ticket, confidence: float | None, decision: str | None, name: str | None
) -> TicketSummary:
    return TicketSummary(
        id=ticket.id,
        customer_name=name,
        customer_id=ticket.customer_id,
        subject=redact(ticket.subject),
        channel=ticket.channel,
        status=ticket.status,
        category=ticket.category,
        priority=ticket.priority,
        sentiment=ticket.sentiment,
        confidence=confidence,
        decision=decision,
    )


def list_tickets(
    db: Session, tenant_id: int, status: str | None, category: str | None, limit: int, offset: int
) -> list[TicketSummary]:
    latest = (
        select(AgentRun.id)
        .where(AgentRun.ticket_id == Ticket.id)
        .order_by(AgentRun.id.desc())
        .limit(1)
        .correlate(Ticket)
        .scalar_subquery()
    )
    query = (
        select(Ticket, AgentRun.confidence, AgentRun.decision, Customer.name)
        .outerjoin(Customer, Customer.id == Ticket.customer_id)
        .outerjoin(AgentRun, AgentRun.id == latest)
        .where(Ticket.tenant_id == tenant_id)
        .order_by(Ticket.id)
    )
    if status:
        query = query.where(Ticket.status == status)
    if category:
        query = query.where(Ticket.category == category)
    return [summary(*row) for row in db.execute(query.offset(offset).limit(limit))]


def get_ticket(db: Session, tenant_id: int, ticket_id: int, *, lock: bool = False) -> Ticket:
    query = select(Ticket).filter_by(id=ticket_id, tenant_id=tenant_id)
    ticket = db.scalar(query.with_for_update() if lock else query)
    if ticket is None:
        raise HTTPException(404, "Ticket not found")
    return ticket


def ticket_detail(db: Session, ticket: Ticket) -> TicketDetail:
    run = db.scalar(
        select(AgentRun).filter_by(ticket_id=ticket.id).order_by(AgentRun.id.desc()).limit(1)
    )
    steps = run.steps_json if run else []
    result = next((s["result"] for s in reversed(steps) if s.get("step") == "decide"), {})
    draft = result.get("draft_reply") or None
    # Preserve the immutable model trace. Review revisions live in the audit history.
    edit = db.scalar(
        select(AuditLog)
        .filter_by(tenant_id=ticket.tenant_id, ticket_id=ticket.id, action="edit")
        .order_by(AuditLog.id.desc())
        .limit(1)
    )
    if edit and run and edit.details_json.get("run_id") == run.id:
        draft = edit.details_json["draft_reply"]
    citations, tools = [], []
    for step in steps:
        if step.get("tool") == "search_knowledge_base":
            citations = [a for a in step["output"] if a["title"] == result.get("citation")]
        elif "tool" in step:
            tools.append(step)
    messages = db.scalars(
        select(TicketMessage).filter_by(ticket_id=ticket.id).order_by(TicketMessage.id)
    )
    customer = (
        db.scalar(select(Customer).filter_by(tenant_id=ticket.tenant_id, id=ticket.customer_id))
        if ticket.customer_id
        else None
    )
    orders = (
        db.scalars(select(Order).filter_by(customer_id=customer.id).order_by(Order.id.desc())).all()
        if customer
        else []
    )
    audit = db.scalars(
        select(AuditLog)
        .filter_by(tenant_id=ticket.tenant_id, ticket_id=ticket.id)
        .order_by(AuditLog.id)
    )
    return TicketDetail(
        **summary(
            ticket,
            run.confidence if run else None,
            run.decision if run else None,
            customer.name if customer else None,
        ).model_dump(),
        customer=customer,
        orders=[
            dict(
                order_number=o.order_number,
                status=o.status,
                total=str(o.total),
                items_json=o.items_json,
            )
            for o in orders
        ],
        audit_log=[
            AuditEntry(
                user_id=a.user_id,
                action=a.action,
                reason=a.details_json.get("reason"),
                created_at=a.created_at,
            )
            for a in audit
        ],
        run_id=run.id if run else None,
        body=redact(ticket.body),
        messages=[
            Message(author_type=m.author_type, body=redact(m.body), created_at=m.created_at)
            for m in messages
        ],
        draft_reply=draft,
        kb_citations=citations,
        tool_results=tools,
        reasoning=result.get("reasoning"),
    )


def review_ticket(
    db: Session,
    user: User,
    ticket_id: int,
    action: Literal["edit", "approve", "escalate"],
    *,
    edit: EditDraft | None = None,
    reason: str | None = None,
) -> ReviewResult:
    ticket = get_ticket(db, user.tenant_id, ticket_id, lock=True)
    if ticket.status in {"resolved", "escalated"} or (
        action != "escalate" and ticket.status != "waiting_human"
    ):
        raise HTTPException(409, "Ticket is not available for this review action")
    details = {"previous_status": ticket.status}
    draft = None
    if action == "escalate":
        ticket.status = "escalated"
        details["reason"] = redact(reason or "Reviewer requested escalation")
    else:
        view = ticket_detail(db, ticket)
        if not view.draft_reply or view.decision != "needs_review":
            raise HTTPException(409, "No draft awaiting review")
        draft = edit.draft_reply if edit else view.draft_reply
        orders = [
            step["output"] for step in view.tool_results if step["tool"] == "get_order_status"
        ]
        source = "\n".join(article["body"] for article in view.kb_citations)
        blocked = check_draft(draft, orders, source)
        if blocked:
            raise HTTPException(422, blocked)
        details["run_id"] = view.run_id
        if action == "edit":
            if edit is None:
                raise ValueError("A draft is required for editing")
            details["draft_reply"] = draft
            db.add(
                Feedback(
                    ticket_id=ticket.id,
                    human_edited=True,
                    rating=edit.rating,
                    note=redact(edit.note) if edit.note else None,
                )
            )
        else:
            ticket.status = "resolved"
            db.add(TicketMessage(ticket_id=ticket.id, author_type="human", body=draft))
    details["status"] = ticket.status
    db.add(
        AuditLog(
            tenant_id=user.tenant_id,
            user_id=user.id,
            ticket_id=ticket.id,
            action=action,
            details_json=details,
        )
    )
    response = ReviewResult(ticket_id=ticket.id, status=ticket.status, draft_reply=draft)
    db.commit()
    return response


def create_ticket(db: Session, tenant_id: int, data: NewTicket) -> TicketDetail:
    if data.customer_id is not None and not db.scalar(
        select(Customer.id).filter_by(id=data.customer_id, tenant_id=tenant_id)
    ):
        raise HTTPException(404, "Customer not found")
    ticket = Ticket(tenant_id=tenant_id, **data.model_dump())
    db.add(ticket)
    db.flush()
    db.add(TicketMessage(ticket_id=ticket.id, author_type="customer", body=ticket.body))
    db.flush()
    result = ticket_detail(db, ticket)
    db.commit()
    return result
