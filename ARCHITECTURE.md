# SupportPilot architecture

## Ticket workflow

FastAPI serves `POST /api/tickets/{ticket_id}/run-agent` for the local ShopNova tenant. A PostgreSQL row lock serializes attempts on the same ticket. Once a run completes, retries return its stored result. There is no external message or payment integration.

LangGraph runs six nodes in order.

1. **Triage** masks contact details, card numbers and common password patterns before inference. Ollama returns a category, priority, sentiment and confidence under a Pydantic schema. Confidence is a model estimate.
2. **Retrieval** embeds the topic with `nomic-embed-text` and fetches the three closest articles by cosine distance within the tenant.
3. **Tools** look up referenced orders only for the ticket owner and fetch plan details for billing questions. An explicit refund request with one verified purchase and an unambiguous amount can create a pending review. No funds move.
4. **Drafting** uses the local chat model to select an article and paragraph. The backend numbers the source sentences, adds verified order or request status, and cites the title. A category mismatch caps confidence at 0.84.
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
- `frontend/` and `evals/` contain placeholders for the dashboard and evaluation suite.
