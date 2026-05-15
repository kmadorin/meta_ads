from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from dtu.db import db, iso_now

router = APIRouter()


def settle_topup(
    *,
    account_id: str,
    amount_cents: int,
    tx_signature: str,
    note: str | None = None,
) -> tuple[int, int]:
    with db() as conn:
        conn.execute(
            "INSERT INTO account_balance(account_id, balance_cents) VALUES(?, ?) "
            "ON CONFLICT(account_id) DO UPDATE SET balance_cents = balance_cents + excluded.balance_cents",
            (f"act_{account_id}", amount_cents),
        )
        cursor = conn.execute(
            "INSERT INTO tx_log(kind, amount_usdc_cents, tx_signature, note, created_at) "
            "VALUES(?, ?, ?, ?, ?)",
            ("topup", amount_cents, tx_signature, note, iso_now()),
        )
        row = conn.execute(
            "SELECT balance_cents FROM account_balance WHERE account_id = ?",
            (f"act_{account_id}",),
        ).fetchone()

    return int(row["balance_cents"]), int(cursor.lastrowid)


@router.post("/act_{account_id}/topup")
async def topup(account_id: str, request: Request) -> dict[str, int | str]:
    body = await request.json()
    amount_usdc = body.get("amount_usdc")
    if amount_usdc is None:
        raise HTTPException(status_code=400, detail="amount_usdc required")

    settlement = getattr(request.state, "x402_settlement", None)
    tx_signature = getattr(settlement, "tx_signature", "unsettled")
    amount_cents = int(round(float(amount_usdc) * 100))
    new_balance, _ = settle_topup(
        account_id=account_id,
        amount_cents=amount_cents,
        tx_signature=tx_signature,
    )
    return {"new_balance_cents": new_balance, "tx_signature": tx_signature}
