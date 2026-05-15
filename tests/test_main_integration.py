from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_root_returns_ok(client):
    response = await client.get("/")
    assert response.status_code == 200
    assert response.json() == {"service": "dtu", "status": "ok"}


@pytest.mark.asyncio
async def test_unknown_path_returns_meta_404(client):
    response = await client.get("/no-such-thing")
    assert response.status_code == 404
    assert "error" in response.json()
