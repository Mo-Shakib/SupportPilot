from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from httpx import HTTPError
from ollama import ResponseError
from pydantic import ValidationError
from sqlalchemy.orm import Session

from ..auth import current_user, reviewer
from ..database import get_db
from ..models import User
from ..schemas import (
    AgentResult,
    EditDraft,
    Escalate,
    ReviewResult,
    TicketDetail,
    TicketStatus,
    TicketSummary,
)
from ..services import review_service
from ..services.ticket_service import run_agent

router = APIRouter(prefix="/api/tickets", tags=["tickets"])
Database = Annotated[Session, Depends(get_db)]
Reader = Annotated[User, Depends(current_user)]
Reviewer = Annotated[User, Depends(reviewer)]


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
    except (ConnectionError, HTTPError, ResponseError, ValidationError) as exc:
        db.rollback()
        raise HTTPException(503, "Local model unavailable or returned invalid output") from exc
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
