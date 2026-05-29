from __future__ import annotations

import os
import re
import subprocess

import httpx

PAY_ACCOUNT = os.environ.get("COCKPIT_PAY_ACCOUNT", "shopify_owner")
PER_CALL_CAP_USDC = float(os.environ.get("COCKPIT_PER_CALL_CAP_USDC", "0.50"))
SHOPIFY_DTU_URL = os.environ.get("COCKPIT_SHOPIFY_DTU_URL", "http://localhost:8002")

_USDC_RE = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*USDC", re.IGNORECASE)


def _parse_usdc(text: str) -> float | None:
    match = _USDC_RE.search(text)
    return float(match.group(1)) if match else None


def read_balance_usdc() -> float | None:
    """Best-effort balance read via the pay CLI for the configured account."""
    try:
        proc = subprocess.run(
            ["pay", "--account", PAY_ACCOUNT, "account", "list"],
            capture_output=True,
            text=True,
            timeout=8,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return _parse_usdc(proc.stdout or "")


def read_revenue_usdc() -> float | None:
    """Optional revenue reconcile against Shopify DTU (:8002)."""
    try:
        resp = httpx.get(f"{SHOPIFY_DTU_URL}/admin/orders", timeout=2.0)
        resp.raise_for_status()
        body = resp.json()
    except Exception:
        return None
    orders = body.get("data") if isinstance(body, dict) else body
    if not isinstance(orders, list):
        return None
    total = 0.0
    for order in orders:
        try:
            total += float(order.get("amount_usdc", 0) or 0)
        except (AttributeError, TypeError, ValueError):
            continue
    return total
