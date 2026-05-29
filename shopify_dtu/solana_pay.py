# shopify_dtu/solana_pay.py
from __future__ import annotations

import os
import secrets
from urllib.parse import quote

import httpx

_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def new_reference_pubkey() -> str:
    """A throwaway base58-ish reference token used to correlate the payment.

    Real Solana Pay uses a fresh keypair pubkey; for the devnet demo a random
    44-char base58 string is sufficient as the `reference` query param and as
    the address fed to getSignaturesForAddress.
    """
    return "".join(secrets.choice(_B58) for _ in range(44))


def build_solana_pay_uri(
    *,
    amount_usdc: float,
    reference_pubkey: str,
    ad_id: str | None = None,
    message: str = "",
) -> str:
    owner = os.environ["SHOPIFY_OWNER_WALLET"]
    mint = os.environ["USDC_MINT_DEVNET"]
    amount = f"{amount_usdc:g}"
    params = [
        ("amount", amount),
        ("spl-token", mint),
        ("reference", reference_pubkey),
        ("label", "Apitherapy"),
        ("message", message or "Apitherapy order"),
        ("memo", f"ad_{ad_id}" if ad_id else "ad_none"),
    ]
    query = "&".join(f"{k}={quote(str(v), safe='')}" for k, v in params)
    return f"solana:{owner}?{query}"


async def poll_reference(reference_pubkey: str) -> str | None:
    """Return the first confirmed tx signature referencing `reference_pubkey`, or None.

    Calls devnet getSignaturesForAddress(REF). The reference pubkey is included as
    an account key in the transfer instruction, so it appears in this listing once
    the payment lands.
    """
    rpc = os.environ.get("SOLANA_RPC", "https://api.devnet.solana.com")
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "getSignaturesForAddress",
        "params": [reference_pubkey, {"limit": 1}],
    }
    async with httpx.AsyncClient(timeout=15) as cl:
        resp = await cl.post(rpc, json=body)
    if resp.status_code != 200:
        return None
    result = resp.json().get("result") or []
    if not result:
        return None
    return result[0].get("signature")
