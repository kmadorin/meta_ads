# tests/shopify_dtu/test_orders.py
import pytest


@pytest.mark.asyncio
async def test_list_orders_empty(client):
    r = await client.get("/admin/orders")
    assert r.status_code == 200
    assert r.json()["data"] == []


@pytest.mark.asyncio
async def test_list_then_get_order(client):
    co = await client.post("/storefront/checkout", json={"sku": "linden-honey-500g"})
    ref = co.json()["reference_pubkey"]
    sub = await client.post(f"/storefront/checkout/{ref}/submit_tx", json={"tx_sig": "SIG_Y"})
    oid = sub.json()["order_id"]

    listing = await client.get("/admin/orders")
    assert any(o["id"] == oid for o in listing.json()["data"])

    one = await client.get(f"/admin/orders/{oid}")
    assert one.json()["sku"] == "linden-honey-500g"


@pytest.mark.asyncio
async def test_get_missing_order_404(client):
    r = await client.get("/admin/orders/ord_missing")
    assert r.status_code == 404
