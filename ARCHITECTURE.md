# SupportPilot architecture

## Planned workflow

1. The Next.js dashboard sends a ticket to the FastAPI backend.
2. A LangGraph workflow classifies the request and retrieves relevant ShopNova articles from PostgreSQL using pgvector and local Ollama embeddings.
3. The agent uses order details and retrieved articles to draft a response. Guardrails determine whether to resolve the ticket, request human review, or escalate it.
4. The backend records the decision and any reviewer edits. The evaluation suite checks behavior against fictional tickets.

## Repository layout

- `backend/app/` holds API routes, workflow nodes, data services, and fictional seed data.
- `backend/tests/` holds API and agent tests.
- `frontend/` holds the ticket queue, review screen, and analytics dashboard.
- `evals/` holds evaluation cases, the runner, and results.
