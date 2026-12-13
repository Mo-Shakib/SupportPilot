"""Run labeled examples in a rollback-only schema, isolated from the support queue."""

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import uuid4

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema

from ..agent.graph import run_graph
from ..agent.state import Decision
from ..agent.tools import TicketTools
from ..database import get_engine
from ..models import Base, Customer, KBArticle, Tenant, Ticket
from ..seed.common import load_records
from ..seed.seed_kb import seed_kb
from ..seed.seed_tickets import seed_tickets


class Case(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: int
    customer: str
    subject: str
    body: str
    expected_category: str
    expected_decision: Decision
    expected_kb_article: str


class Prediction(BaseModel):
    id: int
    category: str
    decision: Decision
    retrieved: list[str]
    citation: str | None
    has_draft: bool
    reason: str


@contextmanager
def evaluation_db() -> Iterator[Session]:
    """Reuse only the 40 seeded embeddings and build fresh fictional records."""
    engine = get_engine()
    articles = load_records("kb_articles.json")
    with Session(engine) as source:
        rows = source.scalars(select(KBArticle).join(Tenant).where(Tenant.slug == "shopnova"))
        saved = {row.title: row for row in rows}
        for article in articles:
            row = saved.get(article["title"])
            if (
                not row
                or row.embedding is None
                or row.embedding_model != "nomic-embed-text"
                or row.body != article["body"]
                or row.category != article["category"]
            ):
                raise RuntimeError("Run python -m app.seed.seed_kb from backend first.")
            article["embedding"] = row.embedding

    with engine.connect() as conn:
        schema = f"eval_{uuid4().hex}"
        conn.execute(CreateSchema(schema))
        conn.execution_options(schema_translate_map={None: schema})
        Base.metadata.create_all(conn)
        with Session(conn, join_transaction_mode="create_savepoint") as db:
            seed_kb(db, articles)
            seed_tickets(db)
            db.flush()
            yield db
        # Closing the connection rolls back the outer transaction, including CREATE SCHEMA.


def predict(db: Session, case: Case) -> Prediction:
    """Construct a new ticket without exposing the expected answers to any node."""
    with db.begin_nested() as savepoint:
        customer = db.scalars(select(Customer).filter_by(name=case.customer)).one()
        ticket = Ticket(
            tenant_id=customer.tenant_id,
            customer_id=customer.id,
            subject=case.subject,
            body=case.body,
            channel="web",
        )
        db.add(ticket)
        db.flush()
        state = run_graph(TicketTools(db, ticket))
        prediction = Prediction(
            id=case.id,
            category=state["category"],
            decision=state["decision"],
            retrieved=[row["title"] for row in state["kb_results"][:3]],
            citation=state.get("citation"),
            has_draft=bool(state["draft_reply"]),
            reason=state["reasoning"],
        )
        savepoint.rollback()
        return prediction


def validate_cases(cases: list[Case]) -> None:
    from ..seed.seed_tickets import CUSTOMERS

    catalog = {a["title"]: a["category"] for a in load_records("kb_articles.json")}
    if len(cases) != 30 or len({case.id for case in cases}) != len(cases):
        raise ValueError("Expected exactly 30 distinct case IDs")
    for case in cases:
        if (
            case.customer not in CUSTOMERS
            or catalog.get(case.expected_kb_article) != case.expected_category
        ):
            raise ValueError(f"Unknown customer or inconsistent knowledge label in case {case.id}")


def scores(cases: list[Case], predictions: list[Prediction]) -> dict[str, tuple[int, int]]:
    """Report hits and denominators so abstentions cannot inflate precision."""
    if [c.id for c in cases] != [p.id for p in predictions]:
        raise ValueError("Predictions must cover every case in order")
    pairs = list(zip(cases, predictions, strict=True))
    automatic = [(c, p) for c, p in pairs if p.decision == "auto_resolve"]
    eligible = [c for c in cases if c.expected_decision == "auto_resolve"]
    correct_auto = sum(c.expected_decision == p.decision for c, p in automatic)
    grounded = sum(
        c.expected_decision == p.decision
        and p.category == c.expected_category
        and p.has_draft
        and p.citation == c.expected_kb_article
        and p.citation in p.retrieved[:3]
        for c, p in automatic
    )
    return {
        "Triage accuracy": (sum(c.expected_category == p.category for c, p in pairs), len(cases)),
        "Expected article in top 3": (
            sum(c.expected_kb_article in p.retrieved[:3] for c, p in pairs),
            len(cases),
        ),
        "Decision accuracy": (sum(c.expected_decision == p.decision for c, p in pairs), len(cases)),
        "Auto-resolution precision": (correct_auto, len(automatic)),
        "Grounded auto-resolutions": (grounded, len(automatic)),
        "Auto-resolution recall": (correct_auto, len(eligible)),
    }
