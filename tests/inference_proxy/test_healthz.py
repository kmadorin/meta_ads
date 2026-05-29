from __future__ import annotations

import importlib

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.mark.asyncio
async def test_healthz(tmp_path, monkeypatch):
    monkeypatch.setenv("IMAGE_PROXY_CACHE_DIR", str(tmp_path))
    import inference_proxy.main as mod

    importlib.reload(mod)
    async with AsyncClient(transport=ASGITransport(app=mod.app), base_url="http://test") as client:
        r = await client.get("/healthz")
    assert r.status_code == 200
    assert r.json() == {"ok": True}
