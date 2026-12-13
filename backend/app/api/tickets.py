from fastapi import APIRouter, HTTPException, Query
from httpx import HTTPError
from ollama import ResponseError
from pydantic import ValidationError

from ..schemas import (
    AgentResult,
    EditDraft,
    Escalate,
    NewTicket,
    ReviewResult,
    TicketDetail,
    TicketStatus,
    TicketSummary,
)
from ..services import review_service
from ..services.gemini import ModelError
from ..services.ticket_service import run_agent
from .deps import Database, Reader, Reviewer

router = APIRouter(prefix="/api/tickets", tags=["tickets"])


@router.post("")
def create(payload: NewTicket, db: Database, user: Reviewer) -> TicketDetail:
    return review_service.create_ticket(db, user.tenant_id, payload)


@router.get("")
def list_tickets(
    db: Database,
    user: Reader,
    status: TicketStatus | None = None,
    category: str | None = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> list[TicketSummary]:
    return review_service.list_tickets(db, user.tenant_id, status, category, limit, offset)


@router.get("/{ticket_id}")
def get_ticket(ticket_id: int, db: Database, user: Reader) -> TicketDetail:
    ticket = review_service.get_ticket(db, user.tenant_id, ticket_id)
    return review_service.ticket_detail(db, ticket)


@router.post("/{ticket_id}/run-agent")
def run_ticket_agent(ticket_id: int, db: Database, user: Reviewer) -> AgentResult:
    try:
        result = run_agent(db, ticket_id, tenant_id=user.tenant_id)
    except (ConnectionError, HTTPError, ResponseError, ValidationError, ModelError) as exc:
        db.rollback()
        raise HTTPException(503, "Model unavailable or returned invalid output") from exc
    if result is None:
        raise HTTPException(404, "Ticket not found")
    return result


@router.post("/{ticket_id}/approve")
def approve(ticket_id: int, db: Database, user: Reviewer) -> ReviewResult:
    return review_service.review_ticket(db, user, ticket_id, "approve")


@router.post("/{ticket_id}/edit")
def edit(ticket_id: int, payload: EditDraft, db: Database, user: Reviewer) -> ReviewResult:
    return review_service.review_ticket(db, user, ticket_id, "edit", edit=payload)


@router.post("/{ticket_id}/escalate")
def escalate(
    ticket_id: int, db: Database, user: Reviewer, payload: Escalate | None = None
) -> ReviewResult:
    return review_service.review_ticket(
        db, user, ticket_id, "escalate", reason=payload.reason if payload else None
    )
