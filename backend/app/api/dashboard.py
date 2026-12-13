from fastapi import APIRouter
from sqlalchemy import func, select

from ..models import AgentRun, Customer, Ticket
from ..schemas import AnalyticsSummary, CategoryCount, CustomerInfo
from .deps import Database, Reader, Reviewer

router = APIRouter(prefix="/api", tags=["dashboard"])


@router.get("/customers")
def customers(db: Database, user: Reviewer) -> list[CustomerInfo]:
    return db.scalars(
        select(Customer).filter_by(tenant_id=user.tenant_id).order_by(Customer.name)
    ).all()


@router.get("/analytics/summary")
def summary(db: Database, user: Reader) -> AnalyticsSummary:
    """Rates and average costs use handled tickets, without counting unprocessed ones."""
    total = db.scalar(select(func.count(Ticket.id)).where(Ticket.tenant_id == user.tenant_id))
    processed, resolved, latency, cost = db.execute(
        select(
            func.count(func.distinct(AgentRun.ticket_id)),
            func.count(func.distinct(AgentRun.ticket_id)).filter(
                AgentRun.decision == "auto_resolve"
            ),
            func.avg(AgentRun.latency_ms),
            func.sum(AgentRun.cost_usd),
        )
        .join(Ticket)
        .where(Ticket.tenant_id == user.tenant_id, AgentRun.decision.is_not(None))
    ).one()
    return AnalyticsSummary(
        total_tickets=total,
        processed_tickets=processed,
        auto_resolved=resolved,
        auto_resolve_rate=resolved / processed if processed else None,
        avg_response_ms=latency,
        total_cost_usd=cost or 0,
        cost_per_ticket_usd=cost / processed if processed else None,
    )


@router.get("/analytics/by-category")
def by_category(db: Database, user: Reader) -> list[CategoryCount]:
    counts = db.execute(
        select(Ticket.category, func.count(Ticket.id))
        .where(Ticket.tenant_id == user.tenant_id)
        .group_by(Ticket.category)
        .order_by(Ticket.category)
    )
    return [CategoryCount(category=category or "unclassified", count=n) for category, n in counts]
