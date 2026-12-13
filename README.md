# SupportPilot

Support teams spend hours answering routine questions while complex tickets wait for attention. SupportPilot is a local-first demo for ShopNova, a fictional electronics store. It uses FastAPI, LangGraph, Ollama, and PostgreSQL with pgvector to triage tickets, draft replies from help articles and order records, and route sensitive cases to a person for review.

[**Watch the SupportPilot demo on YouTube (1:34)**](https://youtu.be/GTdQY9fA8HY) to see how the agent handles order tracking, a refund request, and a checkout crash.

## How it works

[![An agent starts a ticket run. SupportPilot classifies the request, retrieves articles, checks records, drafts a cited reply and applies guardrails before choosing automatic resolution, human review or escalation.](docs/ticket-workflow.svg)](docs/ticket-workflow.svg)

A routine “Where is my order?” ticket can close automatically when SupportPilot verifies the order and finds a matching guide. A request for a $75 refund goes to a person because it exceeds the $50 escalation threshold. The agent can record a pending refund request, but it cannot issue a payment.

See the [system architecture and routing rules](ARCHITECTURE.md) for how the dashboard, API, database and models work together.

## Cloud demo

Follow the [cloud setup guide](CLOUD_SETUP.md) to seed Neon, configure Gemini or [Groq](CLOUD_SETUP.md#use-groq-on-render) with Upstash, and deploy the API on Render and the dashboard on Vercel. Groq uses PostgreSQL text search by default and works without a Gemini key. The cloud demo limits new agent runs to 100 per UTC day. Render's [free service](https://render.com/docs/free) sleeps after 15 minutes without traffic. The first request can take about a minute.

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
docker compose up -d --wait db redis
ollama pull llama3.2:3b
ollama pull nomic-embed-text
python backend/check_setup.py
python -m pytest -q
```

The setup check connects to PostgreSQL, checks for pgvector, pings Redis, and asks Ollama for an embedding and a short reply. It leaves the database schema unchanged. The default test run skips PostgreSQL tests unless `TEST_DATABASE_URL` is set.

## Load the ShopNova demo

With PostgreSQL and Ollama running, run the seed commands in the virtual environment. They initialize the schema, so the API can stay offline.

```sh
cd backend
python -m app.seed.seed_kb
python -m app.seed.seed_tickets
python -m app.seed.seed_users
cd ..
```

The user seed creates `agent@shopnova.example`, `admin@shopnova.example` and `viewer@shopnova.example`. It writes random passwords to the owner-only, Git-ignored `backend/.demo.env` file. Keep this file private. Running the seed again checks the existing credentials without changing them.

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

Choose one of the following ways to serve FastAPI on port 8000. Both use the same PostgreSQL volume and demo credentials.

### Docker Compose

From the repository root, start the backend, PostgreSQL with pgvector and Redis together. Compose waits for the database and cache before starting FastAPI.

```sh
docker compose up --build -d --wait
docker compose ps
curl --fail http://127.0.0.1:8000/health
```

The Python 3.11 image runs as a non-root user. Compose reads `backend/.env` at runtime if present and sets the database and cache addresses to the internal service names. A fresh checkout can pass the health check without credentials. Set a private `JWT_SECRET` and load the demo from the host as described above to sign in. Keep `backend/.demo.env` on the host.

Ollama runs on the host at `http://host.docker.internal:11434` from the container's perspective. If the container needs a different reachable address, set `OLLAMA_HOST_DOCKER` in the root `.env`. To change the published API port, set `BACKEND_PORT` there and update the frontend's `API_URL`. Rerun the Compose command after changing settings or backend code.

### Local Python with automatic reload

If the containerized backend is running, first run `docker compose stop backend` from the repository root. Keep the database and Redis running.

```sh
cd backend
python -m uvicorn app.main:app --reload
```

### Verify startup

On startup, FastAPI reads `DATABASE_URL` from the environment or `backend/.env`, enables pgvector, and creates missing tables. Existing local article vectors are labeled `nomic-embed-text` when the `embedding_model` column is added. Restarting preserves existing rows.

Open [Swagger UI](http://localhost:8000/docs) or check [API health](http://localhost:8000/health) for `{"status":"ok"}`. Ticket endpoints require a bearer token. To use Swagger, call `POST /auth/login` with a demo email and the matching password from `backend/.demo.env`, then paste the returned access token into **Authorize**. Tokens expire after 30 minutes. The tenant defaults to `shopnova`.

## Open the dashboard

Keep FastAPI running on port 8000. From the repository root in a second terminal, use Node.js 22 or newer and npm.

```sh
cd frontend
npm ci
npm run dev
```

Open [SupportPilot](http://localhost:3000). Use workspace `shopnova`, email `agent@shopnova.example` and the value of `AGENT_PASSWORD` in `backend/.demo.env`. To check read-only access, use `viewer@shopnova.example` and `VIEWER_PASSWORD`. The frontend forwards requests to `http://127.0.0.1:8000` by default. To change the backend, set `API_URL` in `frontend/.env.local` and restart Next.js.

- **Tickets** prioritizes tickets in review. Filter by status or category, or press `/` to search by customer, subject, channel or ID. Create a ticket with **New ticket**, then choose **Run agent** on its detail page.
- **Review** a draft alongside the customer’s orders and conversation. Expand its cited article, save edits, approve the reply or escalate the ticket. The audit log shows the resulting actions.
- **Analytics** shows the auto-resolution rate and cost per processed ticket, average agent response time, and category counts. Unprocessed tickets appear under Unclassified.
- **Knowledge base** returns the three closest articles. Agents and admins can publish an article and embed it locally.

Use `npm run check` and `npm run build` in `frontend/` to verify types and the production build.

## Try a human review through the API

In a second terminal, start at the repository root. This example signs in as an agent, runs the model on the first seeded duplicate-charge ticket and reads the review queue. It leaves the reply pending for inspection.

```sh
source .venv/bin/activate
python - <<'PYTHON'
from dotenv import dotenv_values
import httpx

with httpx.Client(base_url="http://127.0.0.1:8000", timeout=180) as api:
    login = api.post("/auth/login", json={
        "email": "agent@shopnova.example",
        "password": dotenv_values("backend/.demo.env")["AGENT_PASSWORD"],
    })
    login.raise_for_status()
    api.headers["Authorization"] = "Bearer " + login.json()["access_token"]
    result = api.post("/api/tickets/11/run-agent")
    result.raise_for_status()
    print(result.json())
    print(api.get("/api/tickets", params={"status": "waiting_human"}).json())
    print(api.get("/api/tickets/11").json())
PYTHON
```

Viewers can read their tenant's tickets, messages, drafts, citations and tool results. Agents and admins can also run the agent and review replies. Repeating `run-agent` returns the original saved result. Fetch ticket details to see later edits.

| Action | Request | Effect |
| --- | --- | --- |
| Save an edit | `POST /api/tickets/11/edit` with `{"draft_reply":"Please check whether both charges have posted.","rating":"good","note":"Shortened the reply"}` | Records feedback and keeps the draft in review. The optional rating defaults to `bad` for a correction. |
| Approve | `POST /api/tickets/11/approve` | Records the latest draft as a human reply and resolves the ticket. |
| Escalate | `POST /api/tickets/11/escalate` with `{"reason":"Billing specialist needed"}` | Escalates an open ticket without posting a reply. |

Approval and escalation are alternative decisions. Each action records an audit entry. No email leaves the demo and no money moves. For the decision rules see [the architecture notes](ARCHITECTURE.md).

## Run the integration tests

After the first startup, run the PostgreSQL tests from the repository root with the virtual environment active. Each test creates a separate schema inside a transaction that rolls back on exit.

```sh
docker compose exec db psql -U supportpilot -d supportpilot -c '\dt'
(source backend/.env && TEST_DATABASE_URL="$DATABASE_URL" python -m pytest -q)
```

To include the six live Ollama category checks and enforce the 70% coverage minimum, run this from the repository root with PostgreSQL and Ollama running.

```sh
(
  source backend/.env &&
  cd backend &&
  TEST_DATABASE_URL="$DATABASE_URL" RUN_OLLAMA_TESTS=1 \
    python -m pytest -v --cov=app --cov-report=term-missing --cov-fail-under=70
)
```

## Evaluate the support agent

After loading the ShopNova knowledge base, run `python evals/run_eval.py` from the repository root. This runs the local graph on [30 labeled tickets](evals/eval_tickets.json) with real inference, retrieval and order tools. It uses a temporary PostgreSQL schema and rolls back all ticket and refund changes. The API can stay offline.

The runner compares each prediction with the [baseline](evals/baseline.json) and updates [predictions.json](evals/predictions.json) and the [evaluation report](evals/results.md). It checks that the dataset and model match. To start a new comparison, run `python evals/run_eval.py --save-baseline` **before** changing the prompts. This replaces the saved baseline.

The Phase 8 baseline used the prompts from `50b7672` with the order tool already enabled. Clarifying how to classify receipts, damaged items and checkout failures raised triage accuracy from 26/30 to 29/30. Retrieval found the expected article in the top three for all 30 tickets in both runs.

The tuned prompt also asks for review when a customer requests a person. Case 4 went to a reviewer, improving automatic resolution precision from 11/12 to 10/10. Case 16, a cancellation, was misclassified as shipping and went to review too. That reduced automatic resolution recall from 11/11 to 10/11. Both runs made 29/30 correct routing decisions. These results measure regression on the examples used for tuning. They do not establish accuracy on unseen tickets.

## Continuous integration

[GitHub Actions](https://github.com/Mo-Shakib/SupportPilot/actions/workflows/ci.yml) checks every push and pull request to `main`. It checks TypeScript and builds the frontend with Node.js 22. The backend job installs Python 3.11 dependencies, runs `ruff check backend evals`, builds the Compose stack, checks API health and runs pytest against a fresh pgvector database with a 70% minimum coverage requirement. The six live Ollama cases run locally with `RUN_OLLAMA_TESTS=1`. CI uses simulated cloud responses and requires no model credentials.

## Stop local services

Stop any foreground development servers with Ctrl+C. From the repository root, run `docker compose down` to stop the services and preserve the PostgreSQL volume.
