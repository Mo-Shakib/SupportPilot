from unittest.mock import Mock

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.mark.asyncio
async def test_health():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.asyncio
async def test_startup_initializes_database(monkeypatch):
    initialize = Mock()
    monkeypatch.setattr("app.main.init_db", initialize)
    async with app.router.lifespan_context(app):
        initialize.assert_called_once_with()


@pytest.mark.asyncio
async def test_create_run_and_review_as_two_roles(client, shop):
    created = await client.post(
        "/api/tickets",
        json={
            "customer_id": shop.customer_id,
            "subject": "Parcel inquiry",
            "body": "Where is my $80 parcel ORD-1234?",
        },
    )
    assert created.status_code == 200
    path = f"/api/tickets/{created.json()['id']}"
    run = await client.post(path + "/run-agent")
    assert run.json()["decision"] == "needs_review"
    viewer = await client.post(
        "/auth/login", json={"email": "viewer@shopnova.example", "password": "demo-fixture"}
    )
    viewer_auth = {"Authorization": "Bearer " + viewer.json()["access_token"]}
    assert (await client.post(path + "/approve", headers=viewer_auth)).status_code == 403
    assert (await client.post(path + "/approve")).json()["status"] == "resolved"
    detail = (await client.get(path)).json()
    assert detail["audit_log"][-1]["action"] == "approve"
    assert detail["messages"][-1]["body"] == run.json()["draft_reply"]
