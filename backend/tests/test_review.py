import pytest
from app.auth import signing_key
from app.models import AgentRun, AuditLog, Feedback, Tenant, Ticket, TicketMessage, User
from jose import jwt
from sqlalchemy import select

pytestmark = pytest.mark.asyncio


async def as_role(client, role):
    response = await client.post(
        "/auth/login", json={"email": f"{role}@shopnova.example", "password": "demo-fixture"}
    )
    assert response.status_code == 200 and response.json()["role"] == role
    client.headers["Authorization"] = f"Bearer {response.json()['access_token']}"


async def waiting(client, shop):
    shop.body = "Where can I track ORD-1234? I also have a billing question about $70."
    path = f"/api/tickets/{shop.id}"
    result = await client.post(path + "/run-agent")
    assert result.status_code == 200 and result.json()["decision"] == "needs_review"
    return path


async def test_viewer_queue_and_role_checks(db, shop, client):
    path = await waiting(client, shop)
    await as_role(client, "viewer")
    queue = await client.get("/api/tickets?status=waiting_human&category=shipping")
    assert [row["id"] for row in queue.json()] == [shop.id]
    detail = (await client.get(path)).json()
    assert detail["kb_citations"][0]["title"] in detail["draft_reply"]
    assert detail["tool_results"][0]["output"]["status"] == "shipped"
    assert detail["messages"][0]["author_type"] == "customer"
    for action in ("approve", "edit", "escalate", "run-agent"):
        response = await client.post(path + "/" + action, json={"draft_reply": "Edited"})
        assert response.status_code == 403
    assert shop.status == "waiting_human"
    assert db.scalar(select(AuditLog)) is None


@pytest.mark.parametrize("role", ["agent", "admin"])
async def test_approve_once_and_audit(db, shop, client, role):
    path = await waiting(client, shop)
    await as_role(client, role)
    reviewer = db.scalar(select(User).filter_by(role=role))
    original = (await client.get(path)).json()["draft_reply"]
    response = await client.post(path + "/approve")
    assert response.status_code == 200 and response.json()["status"] == "resolved"
    assert (await client.post(path + "/approve")).status_code == 409
    assert (await client.post(path + "/escalate")).status_code == 409
    audit = db.scalars(select(AuditLog)).one()
    assert (audit.tenant_id, audit.user_id, audit.ticket_id, audit.action) == (
        shop.tenant_id,
        reviewer.id,
        shop.id,
        "approve",
    )
    assert db.scalars(select(TicketMessage).filter_by(author_type="human")).one().body == original
    assert (await client.get("/api/tickets?status=waiting_human")).json() == []


async def test_edit_saves_feedback_and_approval_uses_latest_draft(db, shop, client):
    path = await waiting(client, shop)
    for invalid in ("  ", "We will refund you $200.", "Track https://fake.example/1234"):
        assert (await client.post(path + "/edit", json={"draft_reply": invalid})).status_code == 422
    assert db.scalar(select(Feedback)) is None
    for text in ("Open Orders.", "Open Orders and choose Track package."):
        response = await client.post(
            path + "/edit", json={"draft_reply": text, "rating": "good", "note": "Shorter"}
        )
        assert response.status_code == 200 and response.json()["status"] == "waiting_human"
        assert (await client.get(path)).json()["draft_reply"] == text
    assert db.scalar(select(TicketMessage).filter_by(author_type="human")) is None
    feedback = db.scalars(select(Feedback)).all()
    assert len(feedback) == 2 and all(
        row.human_edited and row.note == "Shorter" for row in feedback
    )
    assert (await client.post(path + "/approve")).status_code == 200
    assert db.scalar(select(TicketMessage.body).filter_by(author_type="human")) == text
    assert db.scalar(select(AgentRun.steps_json))[-1]["result"]["draft_reply"] != text
    assert db.scalars(select(AuditLog.action).order_by(AuditLog.id)).all() == [
        "edit",
        "edit",
        "approve",
    ]


async def test_manual_escalation(db, shop, client):
    path = await waiting(client, shop)
    result = await client.post(path + "/escalate", json={"reason": "Billing specialist needed"})
    assert result.json()["status"] == "escalated"
    assert (await client.post(path + "/approve")).status_code == 409
    assert db.scalar(select(TicketMessage).filter_by(author_type="human")) is None
    assert db.scalar(select(AuditLog.details_json))["reason"] == "Billing specialist needed"


async def test_tenant_boundaries(db, client):
    other = Tenant(slug="other", name="Other")
    db.add(other)
    db.flush()
    ticket = Ticket(tenant_id=other.id, channel="email", subject="Hidden", body="Example")
    db.add(ticket)
    db.commit()
    path = f"/api/tickets/{ticket.id}"
    assert ticket.id not in [item["id"] for item in (await client.get("/api/tickets")).json()]
    assert (await client.get(path)).status_code == 404
    for action in ("run-agent", "approve", "escalate", "edit"):
        payload = {"draft_reply": "Change"} if action == "edit" else None
        response = await client.post(path + "/" + action, json=payload)
        assert response.status_code == 404, action


async def test_authentication_and_role_changes(db, client, shop):
    path = f"/api/tickets/{shop.id}"
    assert (
        await client.post(
            "/auth/login", json={"email": "agent@shopnova.example", "password": "wrong"}
        )
    ).status_code == 401
    actor = db.scalar(select(User).filter_by(role="agent"))
    actor.role = "viewer"
    db.commit()
    assert (await client.post(path + "/run-agent")).status_code == 403
    client.headers.pop("Authorization")
    assert (await client.get(path)).status_code == 401
    expired = jwt.encode(
        {"sub": str(actor.id), "tenant_id": actor.tenant_id, "iat": 1, "exp": 2},
        signing_key(),
        algorithm="HS256",
    )
    for token in (expired, "broken"):
        response = await client.get(path, headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401
