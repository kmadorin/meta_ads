from __future__ import annotations

import hashlib
import importlib

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.mark.asyncio
async def test_cache_hit_skips_openai(tmp_path, monkeypatch):
    monkeypatch.setenv("SOLANA_NETWORK_CAIP", "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1")
    monkeypatch.setenv("USDC_MINT_DEVNET", "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU")
    monkeypatch.setenv("DTU_TREASURY", "TreasuryAddress11111111111111111111111111111")
    monkeypatch.setenv("IMAGE_PROXY_CACHE_DIR", str(tmp_path))

    prompt = "a cat in a hat"
    h = hashlib.sha256(prompt.encode()).hexdigest()
    cached = tmp_path / f"{h}.png"
    cached.write_bytes(b"\x89PNG\r\n\x1a\nFAKE")

    import image_proxy.main as mod

    importlib.reload(mod)

    sentinel = {"called": False}

    def fake_generate(prompt: str) -> bytes:
        sentinel["called"] = True
        return b""

    monkeypatch.setattr(mod, "generate_image_bytes", fake_generate)

    async with AsyncClient(transport=ASGITransport(app=mod.app), base_url="http://test") as client:
        r = await client.post(
            "/image/generate",
            json={"prompt": prompt},
            headers={"X-PAYMENT": "fake-base64"},
        )

    assert r.status_code == 200
    data = r.json()
    assert data["cache_hit"] is True
    assert data["url"].endswith(f"/img/{h}.png")
    assert sentinel["called"] is False


@pytest.mark.asyncio
async def test_cache_miss_writes_to_disk(tmp_path, monkeypatch):
    monkeypatch.setenv("SOLANA_NETWORK_CAIP", "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1")
    monkeypatch.setenv("USDC_MINT_DEVNET", "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU")
    monkeypatch.setenv("DTU_TREASURY", "TreasuryAddress11111111111111111111111111111")
    monkeypatch.setenv("IMAGE_PROXY_CACHE_DIR", str(tmp_path))

    prompt = "a robot riding a bicycle"
    h = hashlib.sha256(prompt.encode()).hexdigest()

    import image_proxy.main as mod

    importlib.reload(mod)

    monkeypatch.setattr(mod, "generate_image_bytes", lambda p: b"\x89PNG\r\n\x1a\nNEWLY-GENERATED")

    async with AsyncClient(transport=ASGITransport(app=mod.app), base_url="http://test") as client:
        r = await client.post(
            "/image/generate",
            json={"prompt": prompt},
            headers={"X-PAYMENT": "fake-base64"},
        )

    assert r.status_code == 200
    data = r.json()
    assert data["cache_hit"] is False
    assert (tmp_path / f"{h}.png").exists()
    assert (tmp_path / f"{h}.png").read_bytes().endswith(b"NEWLY-GENERATED")
