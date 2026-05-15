from __future__ import annotations

import importlib

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.mark.asyncio
async def test_image_generate_returns_402(tmp_path, monkeypatch):
    monkeypatch.setenv("X402_FACILITATOR_URL", "https://x402.org/facilitator")
    monkeypatch.setenv("SOLANA_NETWORK_CAIP", "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1")
    monkeypatch.setenv("USDC_MINT_DEVNET", "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU")
    monkeypatch.setenv("DTU_TREASURY", "TreasuryAddress11111111111111111111111111111")
    monkeypatch.setenv("IMAGE_PROXY_CACHE_DIR", str(tmp_path))

    import image_proxy.main as mod

    importlib.reload(mod)

    async with AsyncClient(transport=ASGITransport(app=mod.app), base_url="http://test") as client:
        r = await client.post("/image/generate", json={"prompt": "cat"})

    assert r.status_code == 402
    body = r.json()
    assert body["x402Version"] == 2
    accept = body["accepts"][0]
    assert accept["scheme"] == "exact"
    assert accept["maxAmountRequired"] == "40000"
    assert accept["payTo"] == "TreasuryAddress11111111111111111111111111111"
    assert accept["asset"] == "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU"
    assert accept["mimeType"] == "application/json"
    assert accept["maxTimeoutSeconds"] == 60
