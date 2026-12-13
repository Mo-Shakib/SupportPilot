"""Database tools scoped to a single ticket and its agent run."""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Customer, Order, RefundRequest, Ticket
from ..services import kb_service
from .guardrails import redact


class TicketTools:
    def __init__(self, db: Session, ticket: Ticket):
        self.db = db
        self.ticket = ticket
        self.steps: list[dict] = []
        self.used: list[str] = []
        self.timings: list[tuple[str, int, int]] = []

    def record(self, name: str, inputs: dict, output):
        """Collect JSON-safe tool observations for the enclosing AgentRun transaction."""
        self.used.append(name)
        self.steps.append({"tool": name, "input": inputs, "output": output})
        return output

    def search_knowledge_base(self, query: str) -> list[dict]:
        """Retrieve the three closest articles belonging to this tenant."""
        rows = kb_service.search_knowledge_base(self.db, query, tenant_id=self.ticket.tenant_id)
        articles = [
            {"id": a.id, "title": redact(a.title), "category": a.category, "body": redact(a.body)}
            for a in rows
        ]
        return self.record("search_knowledge_base", {"query": query}, articles)

    def get_order_status(self, order_number: str) -> dict:
        """Look up only this customer's orders, without revealing other owners."""
        order = self.db.scalar(
            select(Order)
            .join(Customer)
            .where(
                Customer.tenant_id == self.ticket.tenant_id,
                Order.customer_id == self.ticket.customer_id,
                Order.order_number == order_number,
            )
        )
        result = (
            {"order_number": order.order_number, "status": order.status, "total": str(order.total)}
            if order
            else {"error": "order_not_found"}
        )
        return self.record("get_order_status", {"order_number": order_number}, result)

    def get_customer(self, customer_id: int) -> dict:
        """Return the ticket owner's billing plan without contact details."""
        customer = (
            self.db.scalar(
                select(Customer).filter_by(tenant_id=self.ticket.tenant_id, id=customer_id)
            )
            if customer_id == self.ticket.customer_id
            else None
        )
        result = (
            {"customer_id": customer.id, "plan": customer.plan}
            if customer
            else {"error": "customer_not_found"}
        )
        return self.record("get_customer", {"customer_id": customer_id}, result)

    def create_refund_request(self, ticket_id: int, amount: Decimal, reason: str) -> dict:
        """Queue a single pending review for this ticket. Never transfer funds."""
        if ticket_id != self.ticket.id or amount <= 0:
            raise ValueError("Invalid ticket or amount")
        request = self.db.scalar(select(RefundRequest).filter_by(ticket_id=ticket_id))
        if request is None:
            request = RefundRequest(ticket_id=ticket_id, amount=amount, reason=reason)
            self.db.add(request)
            self.db.flush()
        return self.record(
            "create_refund_request",
            {"ticket_id": ticket_id, "amount": str(amount), "reason": reason},
            {"request_id": request.id, "status": request.status, "amount": str(request.amount)},
        )

    def escalate_to_human(self, ticket_id: int, summary: str) -> dict:
        """Place this ticket in the escalation queue with the reason in the run trace."""
        if ticket_id != self.ticket.id:
            raise ValueError("Invalid ticket")
        self.ticket.status = "escalated"
        return self.record(
            "escalate_to_human",
            {"ticket_id": ticket_id, "summary": summary},
            {"ticket_id": ticket_id, "status": self.ticket.status},
        )
