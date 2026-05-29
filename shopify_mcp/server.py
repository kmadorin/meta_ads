from __future__ import annotations

import os
from typing import Any

import httpx
from mcp.server.fastmcp import FastMCP

BASE_URL = os.environ.get("SHOPIFY_BASE_URL", "http://localhost:8002")

mcp_server = FastMCP("shopify")


async def _get(path: str, params: dict[str, Any] | None = None) -> Any:
    async with httpx.AsyncClient(timeout=15) as cl:
        resp = await cl.get(f"{BASE_URL}{path}", params=params)
        return resp.json()


@mcp_server.tool()
async def list_products() -> list[dict[str, Any]]:
    """List all storefront products (sku, title, price_rsd, price_usdc, image_url, category)."""
    return await _get("/storefront/products")


@mcp_server.tool()
async def get_product(sku: str) -> dict[str, Any]:
    """Get a single product's detail by SKU."""
    return await _get(f"/storefront/products/{sku}")


@mcp_server.tool()
async def list_orders(since: str | None = None, ad_id: str | None = None) -> dict[str, Any]:
    """List orders, optionally filtered by ISO `since` timestamp and/or `ad_id`."""
    params: dict[str, Any] = {}
    if since:
        params["since"] = since
    if ad_id:
        params["ad_id"] = ad_id
    return await _get("/admin/orders", params=params or None)


@mcp_server.tool()
async def get_order(id: str) -> dict[str, Any]:
    """Get a single order by id."""
    return await _get(f"/admin/orders/{id}")


@mcp_server.tool()
async def get_revenue_summary(window: str | None = None) -> dict[str, Any]:
    """Summarize paid revenue. Optional `window` (e.g. '24h') is advisory."""
    data = await _get("/admin/orders")
    orders = [o for o in data.get("data", []) if o.get("status") == "paid"]
    total = round(sum(float(o.get("amount_usdc", 0)) for o in orders), 2)
    return {"orders": len(orders), "revenue_usdc": total, "window": window or "all"}


@mcp_server.tool()
async def get_attribution(ad_id: str) -> dict[str, Any]:
    """Get ROAS-ready attribution rows for an ad (clicks, orders, revenue)."""
    return await _get(f"/attribution/{ad_id}")


def main() -> None:
    mcp_server.run(transport="stdio")
