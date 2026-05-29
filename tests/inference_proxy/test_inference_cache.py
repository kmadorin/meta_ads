from __future__ import annotations

import hashlib
import importlib
import json

import pytest
from httpx import ASGITransport, AsyncClient


class _FakeResp:
    def __init__(self, payload):
        self.status_code = 200
        self._payload = payload
        self.text = json.dumps(payload)
        self.headers = {"content-type": "application/json"}

    def json(self):
        return self._payload


class _FakeAsyncClient:
    """Stands in for httpx.AsyncClient inside x402_asgi: /verify ok, /settle ok."""

    def __init__(self, *a, **k):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def post(self, url, json=None):
        if url.endswith("/verify"):
            return _FakeResp({"isValid": True})
        if url.endswith("/settle"):
            return _FakeResp({"success": True, "transaction": "FakeSettleSig111"})
        raise AssertionError(f"unexpected facilitator call: {url}")


def _env(monkeypatch, tmp_path):
    monkeypatch.setenv("X402_FACILITATOR_URL", "https://x402.org/facilitator")
    monkeypatch.setenv("SOLANA_NETWORK_CAIP", "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1")
    monkeypatch.setenv("USDC_MINT_DEVNET", "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU")
    monkeypatch.setenv("DTU_TREASURY", "TreasuryAddress11111111111111111111111111111")
    monkeypatch.setenv("IMAGE_PROXY_CACHE_DIR", str(tmp_path))


@pytest.mark.asyncio
async def test_cache_miss_settles_and_writes(tmp_path, monkeypatch):
    _env(monkeypatch, tmp_path)
    import dtu.x402_asgi as x402
    import inference_proxy.main as mod

    importlib.reload(mod)
    monkeypatch.setattr(x402.httpx, "AsyncClient", _FakeAsyncClient)
    monkeypatch.setattr(mod, "generate_image_bytes", lambda p, s="1024x1024": b"\x89PNG\r\n\x1a\nNEW")

    prompt = "a robot riding a bicycle"
    h = hashlib.sha256(prompt.encode()).hexdigest()

    async with AsyncClient(transport=ASGITransport(app=mod.app), base_url="http://test") as client:
        r = await client.post(
            "/v1/images/generate",
            json={"prompt": prompt, "size": "1024x1024"},
            headers={"X-PAYMENT": "e30="},  # base64("{}") → decodes to a valid JSON object
        )

    assert r.status_code == 200
    data = r.json()
    assert data["cache_hit"] is False
    assert data["cost_usdc"] == 0.039
    assert data["prompt_sha256"] == h
    assert data["url"].endswith(f"/img/{h}.png")
    assert (tmp_path / f"{h}.png").read_bytes().endswith(b"NEW")


@pytest.mark.asyncio
async def test_cache_hit_still_settles_skips_generate(tmp_path, monkeypatch):
    _env(monkeypatch, tmp_path)
    import dtu.x402_asgi as x402
    import inference_proxy.main as mod

    importlib.reload(mod)
    monkeypatch.setattr(x402.httpx, "AsyncClient", _FakeAsyncClient)

    prompt = "a cat in a hat"
    h = hashlib.sha256(prompt.encode()).hexdigest()
    (tmp_path / f"{h}.png").write_bytes(b"\x89PNG\r\n\x1a\nCACHED")

    sentinel = {"called": False}

    def fake_generate(p, s="1024x1024"):
        sentinel["called"] = True
        return b""

    monkeypatch.setattr(mod, "generate_image_bytes", fake_generate)

    async with AsyncClient(transport=ASGITransport(app=mod.app), base_url="http://test") as client:
        r = await client.post(
            "/v1/images/generate",
            json={"prompt": prompt},
            headers={"X-PAYMENT": "e30="},
        )

    assert r.status_code == 200
    data = r.json()
    assert data["cache_hit"] is True
    assert data["prompt_sha256"] == h
    assert sentinel["called"] is False
