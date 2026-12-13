# SupportPilot architecture

[![The browser connects through Next.js to FastAPI. FastAPI checks access and cloud quota, runs LangGraph with PostgreSQL and the configured model, saves the result and optionally exports a trace to Langfuse.](docs/architecture.svg)](docs/architecture.svg)

The browser talks to Next.js. FastAPI handles authentication, database access and model calls. The same backend runs locally and on Render. See the [ticket workflow](README.md#how-it-works) for the steps a support agent sees.

## Ticket workflow

FastAPI serves `POST /api/tickets/{ticket_id}/run-agent` for the ShopNova tenant. A PostgreSQL row lock serializes attempts on the same ticket. Once a run completes, retries return its stored result. There is no external message or payment integration.

In [cloud mode](CLOUD_SETUP.md), each new run reserves one of 100 slots per UTC day with an atomic Upstash transaction before calling Groq or Gemini. Both providers share the same counter. If the counter is unavailable, the request stops before inference. An optional Langfuse export sends timing and decision metadata after the database commit.

LangGraph runs six nodes in order.

1. **Triage** masks contact details, card numbers and common password patterns before inference. Ollama, Gemini or Groq returns a category, priority, sentiment and confidence under a Pydantic schema. Confidence is a model estimate.
2. **Retrieval** returns up to three articles from the ticket's tenant. Groq defaults to PostgreSQL full-text search with higher weight on titles. Vector search uses cosine distance within the selected embedding model, `nomic-embed-text` locally or `gemini-embedding-2` for Gemini and optionally Groq.
3. **Tools** look up referenced orders only for the ticket owner and fetch plan details for billing questions. An explicit refund request with one verified purchase and an unambiguous amount can create a pending review. No funds move.
4. **Drafting** uses the selected chat model to choose an article and paragraph. The backend numbers the source sentences, adds verified order or request status, and cites the title. A category mismatch caps confidence at 0.84.
5. **Guardrails** suppress drafts with missing evidence, unverifiable orders, sensitive text, unverified links or unsupported promises.
6. **Decision** applies the first matching policy below. The ticket update, tool inputs and outputs, decision, draft, chat token usage and latency are committed together. The local model has zero API cost.

| Condition | Decision | Database effect |
| --- | --- | --- |
| Blocked draft, confidence below 0.60, software bug or crash, data deletion, or refund over $50 | Escalate | Mark the ticket `escalated` and log the reason |
| Other refund questions, angry sentiment, confidence below 0.85, amounts over $50 in the request or reply, or a category outside shipping, account and orders | Human review | Mark the ticket `waiting_human` and keep the draft in the run |
| Remaining routine cases | Automatic resolution | Append one agent message and mark the ticket `resolved` |

## Repository layout

- `backend/app/` holds the API, graph, data services, database models and fictional seed data.
- `backend/tests/` holds API, database and agent tests. PostgreSQL tests use temporary schemas.
- `frontend/` contains the Next.js App Router dashboard, TypeScript components, Tailwind styling and Recharts chart.
- `evals/` contains 30 labeled ShopNova tickets, a command-line runner, baseline and tuned predictions, and a [comparison report](evals/results.md). The runner calls the production graph via `backend/app/services/eval_service.py`. It copies the seeded article vectors into a temporary PostgreSQL schema, seeds fictional order data there and rolls back each case before starting the next.

## Dashboard and metrics

The browser calls the same-origin Next.js API route. Next.js forwards credentials to FastAPI on login and stores the returned JWT in a 30-minute HTTP-only cookie. FastAPI validates the token on each request and scopes database queries to the authenticated tenant. The UI reads the current role from `GET /auth/me`.

The summary counts distinct tickets with a completed decision. The auto-resolution rate is the fraction of these tickets with an automatic decision. Cost per processed ticket divides total recorded API cost by that same denominator. Average response time uses recorded agent run latency in milliseconds and excludes time waiting for human review. The category chart counts all tickets including those awaiting classification.

## Human review

Login verifies a bcrypt password for an email within a tenant. Each authenticated request validates a signed, expiring JWT and loads the user's current role and tenant. Viewers can read tickets. Agents and admins can also run the graph, save a revision, approve a reply or escalate a ticket.

The review queue filters tickets by status and category. The detail view reconstructs evidence from the saved run, so reading a ticket never invokes Ollama. The original customer text stays in PostgreSQL. Pattern-based redaction masks contact details, card numbers and passwords before model and embedding calls, and in ticket responses. These checks cover common formats and can miss unusual phrasing.

A review action locks the tenant's ticket row. Editing adds feedback and stores the revised draft in the audit history while preserving the original agent run. Approval checks the latest draft against the recorded evidence, appends a human message, resolves the ticket and writes the audit record in one transaction. An unsafe manual revision returns HTTP 422. An unsafe generated reply escalates automatically with a reason in the run trace. A second approval or a review of a closed ticket returns HTTP 409.
