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
    # Settled amount is authoritative — comes from middleware after on-chain settle.
    # Body field amount_usdc is advisory (used by resolver to size the 402 challenge).
    tx_signature = request.scope.get("x402_settlement_tx") or "unsettled"
    settled_micro = int(request.scope.get("x402_settled_micro") or 0)
    if settled_micro == 0:
        try:
            body = await request.json()
            amount_usdc = float(body.get("amount_usdc", 0))
        except Exception:
            amount_usdc = 0.0
        if amount_usdc <= 0:
            raise HTTPException(status_code=400, detail="amount_usdc required")
        amount_cents = int(round(amount_usdc * 100))
    else:
        amount_cents = settled_micro // 10_000  # 1e6 micro USDC -> 1e2 cents

    new_balance, _ = settle_topup(
        account_id=account_id,
        amount_cents=amount_cents,
        tx_signature=tx_signature,
    )
    return {"new_balance_cents": new_balance, "tx_signature": tx_signature, "credited_cents": amount_cents}
