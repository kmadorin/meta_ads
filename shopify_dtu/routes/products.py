# shopify_dtu/routes/products.py
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from shopify_dtu.db import get_conn, iso_now

router = APIRouter()


def _row_to_product(row) -> dict[str, Any]:
    return {
        "sku": row["sku"],
        "title": row["title"],
        "variant": row["variant"],
        "price_rsd": row["price_rsd"],
        "price_usdc": row["price_usdc"],
        "image_url": row["image_url"],
        "category": row["category"],
        "description": row["description"],
    }


@router.get("/storefront/products")
async def list_products(conn=Depends(get_conn)) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM products ORDER BY rowid").fetchall()
    return [_row_to_product(r) for r in rows]


@router.get("/storefront/products/{sku}")
async def get_product(sku: str, request: Request, conn=Depends(get_conn)) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM products WHERE sku=?", (sku,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="product not found")

    click_id = request.query_params.get("click_id")
    ad_id = request.query_params.get("ad_id")
    if click_id and ad_id:
        conn.execute(
            "INSERT OR REPLACE INTO attribution_clicks(click_id, ad_id, sku, created_at)"
            " VALUES (?, ?, ?, ?)",
            (click_id, ad_id, sku, iso_now()),
        )
    return _row_to_product(row)
