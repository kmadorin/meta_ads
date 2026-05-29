from __future__ import annotations
import asyncio


async def order_sim_loop() -> None:
    # Replaced in Task 7.
    while True:
        await asyncio.sleep(3600)
