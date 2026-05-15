from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from dtu.main import app


@pytest.mark.asyncio
async def test_dtu_root_returns_hello():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/")
    assert resp.status_code == 200
    assert resp.json() == {"service": "dtu", "status": "ok"}
