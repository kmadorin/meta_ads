from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from dtu.main import app


ENDPOINTS = [
    ("POST", "/stretch/youtube/v1/campaigns", "youtube"),
    ("GET", "/stretch/youtube/v1/insights", "youtube"),
    ("POST", "/stretch/youtube/v1/topup", "youtube"),
    ("POST", "/stretch/tiktok/v1/campaigns", "tiktok"),
    ("GET", "/stretch/tiktok/v1/insights", "tiktok"),
    ("POST", "/stretch/tiktok/v1/topup", "tiktok"),
]


@pytest.mark.asyncio
@pytest.mark.parametrize("method,path,platform", ENDPOINTS)
async def test_stub_returns_roadmap(method: str, path: str, platform: str) -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.request(method, path)

    assert response.status_code == 200, response.text
    assert response.json() == {
        "error": "not_implemented",
        "roadmap": True,
        "platform": platform,
    }


@pytest.mark.asyncio
async def test_stub_health_endpoint_for_agent_addendum() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/stretch/youtube/health")

    assert response.status_code == 200, response.text
    assert response.json() == {
        "error": "not_implemented",
        "roadmap": True,
        "platform": "youtube",
    }
