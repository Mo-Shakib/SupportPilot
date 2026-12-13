"""Exercise the hosted path with real graph/SQL and simulated provider HTTP replies."""

import json
from datetime import UTC, datetime
from unittest.mock import Mock

import httpx
import pytest
from fastapi import HTTPException
from sqlalchemy import func, select

from app.agent.state import Triage
from app.config import ModelSettings
from app.models import AgentRun, KBArticle, Ticket, User
from app.seed import cloud as bootstrap
from app.seed.seed_tickets import seed_tickets
from app.services import gemini
from app.services.quota import reserve_run
from app.services.ticket_service import run_agent


@pytest.fixture
def cloud(monkeypatch):
    for name, value in {
        "LLM_PROVIDER": "gemini",
        "DATABASE_URL": "postgresql://unused",
        "GEMINI_MODEL": "gemini-3.1-flash-lite",
        "GEMINI_API_KEY": "test-key",
        "UPSTASH_REDIS_REST_URL": "https://quota.example.test/",
        "UPSTASH_REDIS_REST_TOKEN": "test-token",
        "LANGFUSE_BASE_URL": "https://traces.example.test/",
        "LANGFUSE_PUBLIC_KEY": "test-public",
        "LANGFUSE_SECRET_KEY": "test-secret",
    }.items():
        monkeypatch.setenv(name, value)
    post = Mock()
    monkeypatch.setattr(httpx, "post", post)
    return post


def reply(data, status=200):
    return httpx.Response(status, json=data, request=httpx.Request("POST", "https://example.test"))


def generation(value):
    return reply(
        {
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {"parts": [{"text": json.dumps(value)}]},
                }
            ],
            "usageMetadata": {"totalTokenCount": 42},
        }
    )


def test_cloud_graph_and_redacted_trace(db, cloud):
    seed_tickets(db)
    ticket = db.scalar(select(Ticket).order_by(Ticket.id))
    ticket.body = "Where is ORD-1234? Email jane@example.test"
    vector = [1.0] + [0.0] * 767
    db.add(
        KBArticle(
            tenant_id=ticket.tenant_id,
            title="Tracking",
            category="shipping",
            body="Open Orders.",
            embedding=vector,
            embedding_model="gemini-embedding-2",
        )
    )
    db.add(
        KBArticle(
            tenant_id=ticket.tenant_id,
            title="Local",
            category="shipping",
            body="Other model.",
            embedding=vector,
        )
    )
    db.commit()
    cloud.side_effect = [
        reply([{"result": 100}, {"result": 1}]),
        generation(dict(category="shipping", priority="low", sentiment="neutral", confidence=0.98)),
        reply({"embeddings": [{"values": vector}]}),
        generation({"article": 1, "paragraph": 1}),
        httpx.ConnectTimeout("Langfuse unreachable"),
    ]
    result = run_agent(db, ticket.id, ticket.tenant_id)
    assert result.decision == "auto_resolve" and result.citation == "Tracking"
    assert result.tokens_used == 84
    assert run_agent(db, ticket.id, ticket.tenant_id) == result
    assert cloud.call_count == 5

    quota, triage, retrieval, draft, trace = cloud.call_args_list
    assert quota.args == ("https://quota.example.test/multi-exec",)
    assert quota.kwargs["headers"]["Authorization"] == "Bearer test-token"
    key = f"supportpilot:agent:{datetime.now(UTC).date()}"
    assert quota.kwargs["json"] == [["INCR", key], ["EXPIRE", key, 172800]]
    for call in (triage, retrieval, draft):
        assert "test-key" not in call.args[0]
        assert call.kwargs["headers"] == {"x-goog-api-key": "test-key"}
        assert "jane@example.test" not in json.dumps(call.kwargs["json"])
    assert triage.args[0].endswith("/gemini-3.1-flash-lite:generateContent")
    assert (
        triage.kwargs["json"]["generationConfig"]["responseJsonSchema"]
        == Triage.model_json_schema()
    )
    assert retrieval.args[0].endswith("/gemini-embedding-2:batchEmbedContents")
    assert "task: search result" in str(retrieval.kwargs["json"])
    assert "Other model." not in str(draft.kwargs["json"])
    assert trace.args == ("https://traces.example.test/api/public/otel/v1/traces",)
    assert trace.kwargs["auth"] == ("test-public", "test-secret")
    spans = trace.kwargs["json"]["resourceSpans"][0]["scopeSpans"][0]["spans"]
    assert [span["name"] for span in spans] == [
        "supportpilot.run",
        "triage",
        "retrieve_kb",
        "call_tools",
        "draft",
        "guardrail",
        "decide",
    ]
    assert all(s["parentSpanId"] == spans[0]["spanId"] for s in spans[1:])
    assert "ORD-1234" not in str(spans) and "jane" not in str(spans)


@pytest.mark.asyncio
async def test_101st_run_rejected_before_inference(client, db, shop, cloud):
    cloud.return_value = reply([{"result": 101}, {"result": 1}])
    assert (await client.post("/api/tickets/99999/run-agent")).status_code == 404
    response = await client.post(f"/api/tickets/{shop.id}/run-agent")
    assert response.status_code == 429 and response.json()["detail"] == "demo limit reached"
    cloud.assert_called_once()
    assert db.scalar(select(AgentRun)) is None and shop.status == "new"


@pytest.mark.parametrize(
    "failure",
    [
        reply([{"error": "quota error"}, {"result": 1}]),
        reply([{"result": 1}, {"result": 0}]),
        reply({}, 401),
        httpx.ReadTimeout("timeout"),
    ],
)
def test_quota_fails_closed(cloud, failure):
    cloud.side_effect = [failure]
    with pytest.raises(HTTPException) as error:
        reserve_run(ModelSettings())
    assert error.value.status_code == 503


def test_unconfigured_quota_cannot_make_requests(cloud):
    with pytest.raises(HTTPException) as error:
        reserve_run(ModelSettings(upstash_redis_rest_token=None))
    assert error.value.status_code == 503
    cloud.assert_not_called()


@pytest.mark.parametrize(
    "response",
    [
        reply({"candidates": []}),
        generation({"category": "unsupported"}),
        reply({"candidates": [{"finishReason": "SAFETY"}]}),
    ],
)
def test_gemini_requires_valid_structured_output(cloud, response):
    cloud.return_value = response
    with pytest.raises(gemini.ModelError):
        gemini.complete(ModelSettings(), Triage, "Classify", {})


def test_cloud_seed_and_reseed(db, cloud, tmp_path, monkeypatch, capsys):
    credentials = tmp_path / "demo.env"
    prompts = ["postgresql://example.test/neon?sslmode=require", "hidden-test-key"]
    monkeypatch.setattr(bootstrap, "getpass", Mock(side_effect=prompts * 2))
    monkeypatch.setattr(bootstrap, "CLOUD_CREDENTIALS", credentials)
    monkeypatch.setattr(bootstrap, "init_db", Mock())
    monkeypatch.setattr(bootstrap, "get_engine", db.connection)
    cloud.return_value = reply({"embeddings": [{"values": [1.0] * 768}] * 10})
    bootstrap.main()
    original = credentials.read_bytes()
    bootstrap.main()
    assert credentials.read_bytes() == original
    output = capsys.readouterr().out
    assert "ShopNova ready" in output and not any(value in output for value in prompts)
    assert cloud.call_count == 8
    request = cloud.call_args.kwargs["json"]["requests"][0]
    assert request["outputDimensionality"] == 768
    assert request["content"]["parts"][0]["text"].startswith("title: ")
    assert db.scalar(select(func.count(Ticket.id))) == 30
    assert db.scalar(select(func.count(User.id))) == 3
    assert credentials.stat().st_mode & 0o777 == 0o600
    assert (
        db.scalar(select(func.count(KBArticle.id)).filter_by(embedding_model="gemini-embedding-2"))
        == 40
    )


def test_cloud_seed_rejects_unencrypted_connection(monkeypatch):
    monkeypatch.setattr(bootstrap, "getpass", lambda _: "postgresql://localhost/demo")
    with pytest.raises(SystemExit, match="sslmode"):
        bootstrap.main()


@pytest.mark.parametrize("vectors", [[], [[1.0] * 3072], [[0.0] * 768]])
def test_invalid_cloud_embedding_rejected(cloud, vectors):
    cloud.return_value = reply({"embeddings": [{"values": v} for v in vectors]})
    with pytest.raises(gemini.ModelError):
        gemini.embed(ModelSettings(), ["test"])
