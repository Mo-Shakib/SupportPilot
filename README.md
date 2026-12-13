# SupportPilot

Support teams spend hours answering routine questions while complex tickets wait for attention. SupportPilot is a local-first demo for ShopNova, a fictional electronics store. It uses FastAPI, LangGraph, Ollama, and PostgreSQL with pgvector to triage tickets, draft replies from help articles and order records, and route sensitive cases to a person for review.

## Local setup

Use Python 3.11, Docker with Compose, and a running Ollama server. Local development needs no cloud API keys. Run these commands from the repository root.

```sh
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r backend/requirements.txt
cp -n backend/.env.example backend/.env
```

Replace the example `JWT_SECRET` in `backend/.env` with the output of `openssl rand -hex 32`. Leave the cloud API keys blank. Both the root `.env` and `backend/.env` are ignored by Git.

Compose binds PostgreSQL to `127.0.0.1:5432` and Redis to `127.0.0.1:6379`. If another PostgreSQL server uses port 5432, set `POSTGRES_PORT=5433` in a root `.env` file and change the port in `backend/.env`’s `DATABASE_URL` to 5433 before starting Compose.

```sh
docker compose up -d --wait
ollama pull llama3.2:3b
ollama pull nomic-embed-text
python backend/check_setup.py
python -m pytest -q
```

The setup check connects to PostgreSQL, checks for pgvector, pings Redis, and asks Ollama for an embedding and a short reply. It leaves the database schema unchanged. The default test run skips PostgreSQL tests unless `TEST_DATABASE_URL` is set.

## Load the ShopNova demo

With PostgreSQL and Ollama running, run both seed commands in the virtual environment. They initialize the schema, so the API can stay offline.

```sh
cd backend
python -m app.seed.seed_kb
python -m app.seed.seed_tickets
cd ..
```

The fictional dataset includes 40 help articles across six categories, 20 customers, 30 orders and 30 tickets with opening messages. The ticket file has ten cases at each difficulty level. Tickets start unclassified so the agent can triage them later.

The knowledge base seed embeds each title and paragraph with `nomic-embed-text`. It combines the title (40%) and average paragraph vector (60%) into one 768-dimensional vector per article, then prints the three closest results for “where is my order”. The tracking guide should appear near the top.

Rerunning the commands refreshes articles by title and skips existing purchases and tickets. It preserves ticket status and replies. To try a different query, run Python from `backend/` and use the tenant ID for ShopNova.

```python
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.database import get_engine
from app.models import Tenant
from app.services.kb_service import search_knowledge_base

with Session(get_engine()) as db:
    shop = db.scalars(select(Tenant).where(Tenant.slug == "shopnova")).one()
    for article in search_knowledge_base(db, "password reset", tenant_id=shop.id):
        print(article.title)
```

## Run the API

```sh
cd backend
python -m uvicorn app.main:app --reload
```

On startup, FastAPI reads `DATABASE_URL` from the environment or `backend/.env`, enables pgvector, and creates missing tables, including `refund_requests`. Restarting preserves existing rows. Schema changes to existing tables will require migrations.

Open [Swagger UI](http://localhost:8000/docs) or check [API health](http://localhost:8000/health) for `{"status":"ok"}`. From a second terminal, run the agent on the first seeded tracking ticket.

```sh
curl -fsS -X POST http://localhost:8000/api/tickets/1/run-agent | python3 -m json.tool
```

The response includes triage, confidence, a numbered draft and source title, the decision and reason, tools used, chat token count and latency. Each ticket's first completed run is saved. Repeating the POST returns that result without creating a second reply. Try ticket 2 for a password reset or ticket 22 for a large refund review on a fresh seed.

This local endpoint is scoped to ShopNova and has no authentication yet. Keep it on localhost. Automatic resolution records a message in the demo database. No emails are sent and no payments are made. See [the architecture notes](ARCHITECTURE.md) for the decision rules.

After the first startup, run the PostgreSQL tests from the repository root with the virtual environment active. Each test creates a separate schema inside a transaction that rolls back on exit.

```sh
docker compose exec db psql -U supportpilot -d supportpilot -c '\dt'
(source backend/.env && TEST_DATABASE_URL="$DATABASE_URL" python -m pytest -q)
```

Stop the API with Ctrl+C. From the repository root, run `docker compose down` to stop the services and preserve the PostgreSQL volume.
