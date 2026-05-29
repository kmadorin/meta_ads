# tests/shopify_dtu/test_products.py
import pytest


@pytest.mark.asyncio
async def test_list_products_returns_skus(client):
    r = await client.get("/storefront/products")
    assert r.status_code == 200
    data = r.json()
    skus = {p["sku"] for p in data}
    assert "linden-honey-500g" in skus
    assert len(data) >= 4
    demo = next(p for p in data if p["sku"] == "linden-honey-500g")
    assert demo["price_usdc"] == 3.0
    assert set(demo) >= {"sku", "title", "price_rsd", "price_usdc", "image_url", "category", "description"}


@pytest.mark.asyncio
async def test_get_product_detail(client):
    r = await client.get("/storefront/products/linden-honey-500g")
    assert r.status_code == 200
    assert r.json()["title"].startswith("Linden Honey")


@pytest.mark.asyncio
async def test_get_product_records_click(client):
    r = await client.get("/storefront/products/linden-honey-500g?click_id=C1&ad_id=A1")
    assert r.status_code == 200
    att = await client.get("/attribution/A1")
    assert att.json()["clicks"] >= 1


@pytest.mark.asyncio
async def test_get_missing_product_404(client):
    r = await client.get("/storefront/products/does-not-exist")
    assert r.status_code == 404
