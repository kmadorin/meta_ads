from __future__ import annotations

import importlib

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.mark.asyncio
async def test_topup_returns_402_without_payment(tmp_path, monkeypatch):
    monkeypatch.setenv("DTU_DB_PATH", str(tmp_path / "dtu.sqlite"))
    monkeypatch.setenv("X402_FACILITATOR_URL", "https://x402.org/facilitator")
    monkeypatch.setenv("SOLANA_NETWORK_CAIP", "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1")
    monkeypatch.setenv("USDC_MINT_DEVNET", "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU")
    monkeypatch.setenv("DTU_TREASURY", "TreasuryAddress11111111111111111111111111111")
    monkeypatch.setattr("dtu.db.DB_PATH", str(tmp_path / "dtu.sqlite"))

    import dtu.main as main_module

    importlib.reload(main_module)

    async with AsyncClient(
        transport=ASGITransport(app=main_module.app), base_url="http://test"
    ) as client:
        response = await client.post("/act_X/topup", json={"amount_usdc": "25"})

    assert response.status_code == 402
    body = response.json()
    assert body["x402Version"] == 2
    assert body.get("error") == "X-PAYMENT required"
    assert "accepts" in body and len(body["accepts"]) >= 1

    accept = body["accepts"][0]
    assert accept["scheme"] == "exact"
    assert accept["network"] == "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1"
    assert accept["asset"] == "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU"
    assert accept["payTo"] == "TreasuryAddress11111111111111111111111111111"
    assert accept["maxAmountRequired"] == "25000000"
    assert accept["resource"] == "http://test/act_X/topup"
    assert accept["description"] == "Top up ad account X with 25 USDC"
    assert accept["mimeType"] == "application/json"
    assert accept["maxTimeoutSeconds"] == 60


@pytest.mark.asyncio
async def test_topup_non_topup_route_unaffected(tmp_path, monkeypatch):
    monkeypatch.setenv("DTU_DB_PATH", str(tmp_path / "dtu.sqlite"))
    monkeypatch.setenv("SOLANA_NETWORK_CAIP", "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1")
    monkeypatch.setenv("USDC_MINT_DEVNET", "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU")
    monkeypatch.setenv("DTU_TREASURY", "TreasuryAddress11111111111111111111111111111")
    monkeypatch.setattr("dtu.db.DB_PATH", str(tmp_path / "dtu.sqlite"))

    import dtu.main as main_module

    importlib.reload(main_module)

    async with AsyncClient(
        transport=ASGITransport(app=main_module.app), base_url="http://test"
    ) as client:
        response = await client.get("/")

    assert response.status_code == 200
