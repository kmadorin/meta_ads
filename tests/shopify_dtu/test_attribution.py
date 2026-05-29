# tests/shopify_dtu/test_attribution.py
import pytest


@pytest.mark.asyncio
async def test_post_click_ok(client):
    r = await client.post("/attribution/click", json={"ad_id": "A1", "click_id": "C1", "sku": "linden-honey-500g"})
    assert r.status_code == 200
    assert r.json()["ok"] is True


@pytest.mark.asyncio
async def test_attribution_join_returns_linked_order(client):
    # record a click for ad A1
    await client.post("/attribution/click", json={"ad_id": "A1", "click_id": "C1", "sku": "linden-honey-500g"})
    # create a checkout carrying click_id C1, then confirm it
    co = await client.post("/storefront/checkout", json={"sku": "linden-honey-500g", "click_id": "C1"})
    ref = co.json()["reference_pubkey"]
    await client.post(f"/storefront/checkout/{ref}/submit_tx", json={"tx_sig": "SIG_REAL_1"})

    att = await client.get("/attribution/A1")
    body = att.json()
    assert body["ad_id"] == "A1"
    assert body["clicks"] >= 1
    assert body["orders"] >= 1
    assert body["revenue_usdc"] >= 3.0
    assert any(row.get("tx_sig") == "SIG_REAL_1" for row in body["rows"])


@pytest.mark.asyncio
async def test_attribution_unknown_ad_zeros(client):
    att = await client.get("/attribution/UNKNOWN")
    body = att.json()
    assert body["clicks"] == 0
    assert body["orders"] == 0
