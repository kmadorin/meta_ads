# shopify_dtu/order_sim.py  (extend the Task 2 stub)
from __future__ import annotations
import asyncio


def fetch_top_ad_id() -> str | None:
    # Replaced with a real DTU call in Task 7.
    return None


async def order_sim_loop() -> None:
    while True:
        await asyncio.sleep(3600)
