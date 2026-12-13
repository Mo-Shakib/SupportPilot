import os
from uuid import uuid4

import pytest
import pytest_asyncio
from app.agent import prompts
from app.agent.state import DraftSelection, Triage
from app.database import get_db
from app.main import app
from app.models import Base, KBArticle, Ticket, User
from app.seed.seed_tickets import seed_tickets
from app.services import kb_service
from bcrypt import gensalt, hashpw
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema


@pytest.fixture(autouse=True)
def local_providers(monkeypatch):
    # A developer's cloud configuration must never send test tickets or traces externally.
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("LANGFUSE_BASE_URL", "disabled")


@pytest.fixture
def db():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL tests")

    # DDL and data share one uncommitted transaction, isolated from application tables.
    engine = create_engine(url)
    schema = f"test_{uuid4().hex}"
    try:
        with engine.connect() as connection:
            connection.execute(CreateSchema(schema))
            connection.execution_options(schema_translate_map={None: schema})
            Base.metadata.create_all(connection)
            with Session(connection, join_transaction_mode="create_savepoint") as session:
                yield session
    finally:
        engine.dispose()


@pytest.fixture
def shop(db, monkeypatch):
    seed_tickets(db)
    ticket = db.scalar(select(Ticket).order_by(Ticket.id))
    article = KBArticle(
        id=1,
        tenant_id=ticket.tenant_id,
        title="Track your parcel",
        category="shipping",
        body="Open Orders. Choose Track package.",
    )
    monkeypatch.setattr(kb_service, "search_knowledge_base", lambda *args, **kwargs: [article])

    def complete(schema, instructions, payload):
        if schema is Triage:
            return Triage(
                category="shipping", priority="low", sentiment="neutral", confidence=0.92
            ), 52
        return DraftSelection(article=1, paragraph=1), 123

    monkeypatch.setattr(prompts, "complete", complete)
    return ticket


@pytest_asyncio.fixture
async def client(db, shop, monkeypatch):
    monkeypatch.setenv("JWT_SECRET", uuid4().hex)
    monkeypatch.setenv("DATABASE_URL", "postgresql://localhost/unused")
    hashed = hashpw(b"demo-fixture", gensalt(rounds=4)).decode()
    for role in ("agent", "admin", "viewer"):
        db.add(
            User(
                tenant_id=shop.tenant_id,
                email=f"{role}@shopnova.example",
                role=role,
                hashed_password=hashed,
            )
        )
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/auth/login", json={"email": "agent@shopnova.example", "password": "demo-fixture"}
            )
            assert response.status_code == 200
            client.headers["Authorization"] = f"Bearer {response.json()['access_token']}"
            yield client
    finally:
        app.dependency_overrides.pop(get_db)
