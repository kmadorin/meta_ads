from __future__ import annotations

import os


def test_inference_resolver_shape(monkeypatch):
    monkeypatch.setenv("SOLANA_NETWORK_CAIP", "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1")
    monkeypatch.setenv("USDC_MINT_DEVNET", "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU")
    monkeypatch.setenv("DTU_TREASURY", "TreasuryAddress11111111111111111111111111111")
    monkeypatch.delenv("INFERENCE_TREASURY", raising=False)

    from dtu.x402_asgi import inference_resolver

    assert inference_resolver("GET", "/v1/images/generate", {}) is None
    assert inference_resolver("POST", "/other", {}) is None

    req = inference_resolver("POST", "/v1/images/generate", {"prompt": "cat"})
    assert req is not None
    assert req["scheme"] == "exact"
    assert req["maxAmountRequired"] == "39000"
    assert req["asset"] == "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU"
    assert req["payTo"] == "TreasuryAddress11111111111111111111111111111"  # falls back to DTU_TREASURY
    assert req["mimeType"] == "application/json"
    assert req["maxTimeoutSeconds"] == 60
    assert req["extra"]["feePayer"]  # present and non-empty

    monkeypatch.setenv("INFERENCE_TREASURY", "InferenceTreasury2222222222222222222222222")
    req2 = inference_resolver("POST", "/v1/images/generate", {"prompt": "cat"})
    assert req2["payTo"] == "InferenceTreasury2222222222222222222222222"
