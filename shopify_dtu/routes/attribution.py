# shopify_dtu/routes/attribution.py
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from shopify_dtu.db import get_conn, iso_now

router = APIRouter()


@router.post("/attribution/click")
async def record_click(request: Request, conn=Depends(get_conn)) -> dict[str, bool]:
    body = await request.json()
    ad_id = body.get("ad_id")
    click_id = body.get("click_id")
    if not ad_id or not click_id:
        raise HTTPException(status_code=400, detail="ad_id and click_id required")
    conn.execute(
        "INSERT OR REPLACE INTO attribution_clicks(click_id, ad_id, sku, created_at)"
        " VALUES (?, ?, ?, ?)",
        (click_id, ad_id, body.get("sku"), iso_now()),
    )
    return {"ok": True}


@router.get("/attribution/{ad_id}")
async def get_attribution(ad_id: str, conn=Depends(get_conn)) -> dict[str, Any]:
    clicks = conn.execute(
        "SELECT COUNT(*) AS n FROM attribution_clicks WHERE ad_id=?", (ad_id,)
    ).fetchone()["n"]
    # Orders attributed either directly by ad_id or by join through the click.
    rows = conn.execute(
        """
        SELECT o.id, o.sku, o.amount_usdc, o.tx_sig, o.click_id, o.ad_id, o.status, o.created_at
        FROM orders o
        LEFT JOIN attribution_clicks c ON c.click_id = o.click_id
        WHERE o.status = 'paid' AND (o.ad_id = ? OR c.ad_id = ?)
        ORDER BY o.created_at
        """,
        (ad_id, ad_id),
    ).fetchall()
    order_rows = [dict(r) for r in rows]
    revenue = sum(r["amount_usdc"] for r in order_rows)
    return {
        "ad_id": ad_id,
        "clicks": int(clicks),
        "orders": len(order_rows),
        "revenue_usdc": round(revenue, 2),
        "rows": order_rows,
    }
