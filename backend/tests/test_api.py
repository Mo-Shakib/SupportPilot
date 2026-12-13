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
