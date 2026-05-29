# shopify_dtu/routes/orders.py
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from shopify_dtu.db import get_conn

router = APIRouter()


def _order(row) -> dict[str, Any]:
    return dict(row)


@router.get("/admin/orders")
async def list_orders(conn=Depends(get_conn)) -> dict[str, Any]:
    rows = conn.execute("SELECT * FROM orders ORDER BY created_at").fetchall()
    return {"data": [_order(r) for r in rows]}


@router.get("/admin/orders/{order_id}")
async def get_order(order_id: str, conn=Depends(get_conn)) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="order not found")
    return _order(row)
