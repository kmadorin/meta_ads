# tests/shopify_dtu/test_checkout.py
from urllib.parse import parse_qs, urlsplit

import pytest

from shopify_dtu.routes import checkout as checkout_mod


@pytest.mark.asyncio
async def test_checkout_returns_solana_pay_uri(client):
    r = await client.post("/storefront/checkout", json={"sku": "linden-honey-500g"})
    assert r.status_code == 200
    body = r.json()
    assert body["solana_pay_uri"].startswith("solana:")
    assert body["amount_usdc"] == 3.0
    assert body["reference_pubkey"]
    assert body["recipient_address"]
    assert body["mint"]
    q = parse_qs(urlsplit(body["solana_pay_uri"]).query)
    assert q["amount"] == ["3"]
    assert "spl-token" in q
    assert q["reference"] == [body["reference_pubkey"]]


@pytest.mark.asyncio
async def test_checkout_unknown_sku_404(client):
    r = await client.post("/storefront/checkout", json={"sku": "nope"})
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_status_unpaid_then_paid_via_poll(client, monkeypatch):
    co = await client.post("/storefront/checkout", json={"sku": "linden-honey-500g"})
    ref = co.json()["reference_pubkey"]

    s0 = await client.get(f"/storefront/checkout/{ref}/status")
    assert s0.json()["paid"] is False

    async def fake_poll(reference_pubkey):
        return "SIG_FROM_POLL"

    monkeypatch.setattr(checkout_mod, "poll_reference", fake_poll)
    s1 = await client.get(f"/storefront/checkout/{ref}/status")
    body = s1.json()
    assert body["paid"] is True
    assert body["tx_sig"] == "SIG_FROM_POLL"
    assert body["order_id"]


@pytest.mark.asyncio
async def test_submit_tx_writes_order(client):
    co = await client.post("/storefront/checkout", json={"sku": "linden-honey-500g"})
    ref = co.json()["reference_pubkey"]
    r = await client.post(f"/storefront/checkout/{ref}/submit_tx", json={"tx_sig": "SIG_X"})
    body = r.json()
    assert body["paid"] is True
    assert body["order_id"]
    got = await client.get(f"/admin/orders/{body['order_id']}")
    assert got.status_code == 200
    assert got.json()["tx_sig"] == "SIG_X"
