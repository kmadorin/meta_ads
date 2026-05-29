# shopify_dtu/order_sim.py
from __future__ import annotations

import asyncio
import math
import os
import random
from typing import Callable

import httpx

from shopify_dtu.db import db, iso_now, order_id

DTU_BASE_URL = os.environ.get("DTU_BASE_URL", "http://localhost:8000")
SIM_INTERVAL_SECONDS = float(os.environ.get("SHOPIFY_SIM_INTERVAL", "5"))
SIM_BASE_RATE = float(os.environ.get("SHOPIFY_SIM_RATE", "0.4"))  # expected orders per interval
DEMO_SKU = "linden-honey-500g"


def fetch_top_ad_id() -> str | None:
    """Best-effort read of DTU GET /top_ad. Returns ad_id or None if DTU is down."""
    try:
        resp = httpx.get(f"{DTU_BASE_URL}/top_ad", timeout=2.0)
        if resp.status_code == 200:
            return resp.json().get("ad_id")
    except Exception:
        return None
    return None


def poisson_should_emit(rate: float, dt: float, rng: Callable[[], float] = random.random) -> bool:
    """Probability of >=1 event in dt for a Poisson process of intensity `rate`:
    P = 1 - e^{-rate*dt}. Emit when rng() < P."""
    if rate <= 0:
        return False
    p = 1.0 - math.exp(-rate * dt)
    return rng() < p


def emit_sim_order(ad_id: str | None = None) -> str:
    """Write a paid sim order (tx_sig prefixed sim_) attributed to the top ad."""
    if ad_id is None:
        ad_id = fetch_top_ad_id()
    oid = order_id()
    with db() as conn:
        product = conn.execute(
            "SELECT price_usdc FROM products WHERE sku=?", (DEMO_SKU,)
        ).fetchone()
        amount = float(product["price_usdc"]) if product else 3.0
        conn.execute(
            "INSERT INTO orders(id, sku, amount_usdc, tx_sig, reference_pubkey, click_id, ad_id, status, created_at)"
            " VALUES (?, ?, ?, ?, NULL, NULL, ?, 'paid', ?)",
            (oid, DEMO_SKU, amount, f"sim_{oid}", ad_id, iso_now()),
        )
    return oid


async def order_sim_loop() -> None:
    """Background Poisson trickle. Bias toward the winning ad via DTU /top_ad."""
    while True:
        await asyncio.sleep(SIM_INTERVAL_SECONDS)
        try:
            top = fetch_top_ad_id()
            # Higher base rate once a winner exists (the agent is selling).
            rate = SIM_BASE_RATE * (2.0 if top else 1.0)
            if poisson_should_emit(rate, 1.0):
                emit_sim_order(top)
        except Exception:
            # Never let the trickle crash the service.
            continue
