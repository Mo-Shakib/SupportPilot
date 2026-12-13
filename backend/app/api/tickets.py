from fastapi import APIRouter, Depends, HTTPException
from httpx import HTTPError
from ollama import ResponseError
from pydantic import ValidationError
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas import AgentResult
from ..services.ticket_service import run_agent

router = APIRouter(prefix="/api/tickets", tags=["tickets"])


@router.post("/{ticket_id}/run-agent")
def run_ticket_agent(ticket_id: int, db: Session = Depends(get_db)) -> AgentResult:
    try:
        result = run_agent(db, ticket_id, tenant_slug="shopnova")
    except (ConnectionError, HTTPError, ResponseError, ValidationError) as exc:
        db.rollback()
        raise HTTPException(503, "Local model unavailable or returned invalid output") from exc
    if result is None:
        raise HTTPException(404, "Ticket not found")
    return result
