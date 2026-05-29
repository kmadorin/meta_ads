# shopify_dtu/routes/checkout.py
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from shopify_dtu.db import db, get_conn, iso_now, order_id
from shopify_dtu.solana_pay import (
    build_solana_pay_uri,
    new_reference_pubkey,
    poll_reference,
)


def _import_owner_and_mint() -> tuple[str, str]:
    import os

    return os.environ["SHOPIFY_OWNER_WALLET"], os.environ["USDC_MINT_DEVNET"]


router = APIRouter()


def _resolve_ad_id(conn, click_id: str | None) -> str | None:
    if not click_id:
        return None
    row = conn.execute(
        "SELECT ad_id FROM attribution_clicks WHERE click_id=?", (click_id,)
    ).fetchone()
    return row["ad_id"] if row else None


def _confirm_order(reference_pubkey: str, tx_sig: str) -> str | None:
    """Flip the pending order for this reference to paid. Returns order id or None.

    Live-purchase override: if the order has no resolvable ad_id, attribute to the
    current DTU top ad (best-effort; failures leave ad_id NULL).
    """
    from shopify_dtu.order_sim import fetch_top_ad_id

    with db() as conn:
        row = conn.execute(
            "SELECT * FROM orders WHERE reference_pubkey=?", (reference_pubkey,)
        ).fetchone()
        if row is None:
            return None
        if row["status"] == "paid":
            return row["id"]
        ad_id = row["ad_id"]
        if not ad_id:
            ad_id = fetch_top_ad_id()
        conn.execute(
            "UPDATE orders SET status='paid', tx_sig=?, ad_id=? WHERE id=?",
            (tx_sig, ad_id, row["id"]),
        )
        return row["id"]


@router.post("/storefront/checkout")
async def create_checkout(request: Request, conn=Depends(get_conn)) -> dict[str, Any]:
    body = await request.json()
    sku = body.get("sku")
    product = conn.execute("SELECT * FROM products WHERE sku=?", (sku,)).fetchone()
    if product is None:
        raise HTTPException(status_code=404, detail="product not found")

    click_id = body.get("click_id")
    ad_id = _resolve_ad_id(conn, click_id)
    reference = new_reference_pubkey()
    amount = float(product["price_usdc"])

    conn.execute(
        "INSERT INTO orders(id, sku, amount_usdc, tx_sig, reference_pubkey, click_id, ad_id, status, created_at)"
        " VALUES (?, ?, ?, NULL, ?, ?, ?, 'pending', ?)",
        (order_id(), sku, amount, reference, click_id, ad_id, iso_now()),
    )

    owner, mint = _import_owner_and_mint()
    uri = build_solana_pay_uri(
        amount_usdc=amount,
        reference_pubkey=reference,
        ad_id=ad_id,
        message=str(product["title"]),
    )
    return {
        "solana_pay_uri": uri,
        "reference_pubkey": reference,
        "recipient_address": owner,
        "amount_usdc": amount,
        "mint": mint,
    }


@router.get("/storefront/checkout/{ref}/status")
async def checkout_status(ref: str, conn=Depends(get_conn)) -> dict[str, Any]:
    row = conn.execute(
        "SELECT * FROM orders WHERE reference_pubkey=?", (ref,)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="unknown reference")
    if row["status"] == "paid":
        return {"paid": True, "tx_sig": row["tx_sig"], "order_id": row["id"]}

    tx_sig = await poll_reference(ref)
    if tx_sig:
        oid = _confirm_order(ref, tx_sig)
        return {"paid": True, "tx_sig": tx_sig, "order_id": oid}
    return {"paid": False}


@router.post("/storefront/checkout/{ref}/submit_tx")
async def submit_tx(ref: str, request: Request) -> dict[str, Any]:
    body = await request.json()
    tx_sig = body.get("tx_sig")
    if not tx_sig:
        raise HTTPException(status_code=400, detail="tx_sig required")
    # Solflare path posts the signature after signing. Server still trusts the
    # reference correlation; for the demo we accept the posted sig and confirm.
    oid = _confirm_order(ref, tx_sig)
    if oid is None:
        raise HTTPException(status_code=404, detail="unknown reference")
    return {"paid": True, "order_id": oid}
