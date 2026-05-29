from __future__ import annotations

import json

import pytest

from creative_crew import proxy


@pytest.mark.asyncio
async def test_stub_image_returns_contract_shape():
    result = await proxy.stub_generate_image("a warm UGC honey jar on a kitchen table")
    assert result["url"] == "http://localhost:8001/img/stub.png"
    assert result["cache_hit"] is False
    assert result["cost_usdc"] == 0.039


@pytest.mark.asyncio
async def test_generate_image_uses_pay_curl_argv(monkeypatch):
    captured = {}

    async def fake_run(argv: list[str]) -> str:
        captured["argv"] = argv
        return json.dumps({"url": "http://x/img/abc.png", "cache_hit": False, "cost_usdc": 0.039})

    monkeypatch.setattr(proxy, "_run_argv", fake_run)
    out = await proxy.generate_image("hero shot", account="shopify_owner")
    assert out["cost_usdc"] == 0.039
    assert out["url"] == "http://x/img/abc.png"
    argv = captured["argv"]
    assert argv[:5] == ["pay", "--account", "shopify_owner", "curl", "http://localhost:8001/v1/images/generate"]
    body_idx = argv.index("--body") + 1
    body = json.loads(argv[body_idx])
    assert body == {"prompt": "hero shot", "size": "1024x1024"}
