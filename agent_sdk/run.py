from __future__ import annotations

import sys

import anyio
import httpx

from agent_sdk.deps import Deps, live_deps
from agent_sdk.loop import outer_loop


async def _main() -> None:
    deps = live_deps()
    async with httpx.AsyncClient(timeout=10) as http:
        await outer_loop(deps, http=http)


class _NullHTTP:
    """Stand-in for --dry-run: no SSE/DTU sinks, so emit_action's stdout sink
    (the legible terminal view) is the whole output."""

    async def post(self, url, json=None, **kw):  # noqa: A002
        class R:
            status_code = 204
        return R()


def _dry_run_deps() -> Deps:
    """Destiny-scripted in-memory deps so `--dry-run` prints the full plain-
    English event stream (read_brand … surplus_returned) with no services up.
    Mirrors the four-destiny script (WINNER/LOSER/FATIGUE/REJECT) that forces
    one of each decision (master §3.3)."""
    ads = {
        "ad_win": ("STEADY", 3, None, dict(hook_rate=0.40, hold_rate=0.35, roas=3.0)),
        "ad_lose": ("LEARNING", 2, None, dict(hook_rate=0.10, hold_rate=0.10, roas=0.2)),
        "ad_fat": ("FATIGUING", 3, None, dict(hook_rate=0.30, hold_rate=0.20, roas=1.0)),
        "ad_rej": ("REJECTED", 1, "text_overlay_too_high",
                   dict(hook_rate=0.0, hold_rate=0.0, roas=0.0)),
    }
    state = {"sim_day": 0, "first_creative": True}
    created = iter(["ad_win", "ad_lose", "ad_fat", "ad_rej"])

    def _creative(approved=True, reject="low_quality_image"):
        c = type("C", (), {})()
        c.creative_id = "cre_x"; c.hook = "rain on the window, honey in the tea"
        c.primary_text = "p"; c.headline = "h"; c.cta = "Shop Now"
        c.image_url = "http://localhost:8001/img/x.png"
        c.persona = "ritual-seeker"; c.value_driver = "outcome"
        c.qa_score = 9 if approved else 3
        c.approved = approved; c.reject_reason = None if approved else reject
        c.cost_usdc = 0.039
        return c

    async def list_products():
        return [{"sku": "linden-500", "title": "Linden Honey 500g",
                 "price_usdc": 3.0, "category": "honey", "image_url": "x"}]

    async def list_orders(ad_id=None):
        if state["sim_day"] >= 3 and ad_id == "ad_win":
            return [{"order_id": "o1", "ad_id": "ad_win", "tx_sig": "sim_abc", "amount_usdc": 3.0}]
        return []

    async def revenue_summary(window=None):
        return {"earned_usdc": 3.0}

    async def create_ad_full(**spec):
        aid = next(created)
        return {"campaign_id": "c", "adset_id": f"as_{aid}", "creative_id": "cre", "ad_id": aid}

    async def update_ad(ad_id, **fields):
        return {"ad_id": ad_id, **fields}

    async def get_insights(ad_id):
        st, days, fb, m = ads[ad_id]
        return {"ad_id": ad_id, "adset_id": f"as_{ad_id}", "sku": "linden-500",
                "lifecycle_state": st, "review_feedback": fb,
                "sim_days_since_creation": days, "hold_rate_24h_decay": 0.0, **m}

    async def get_sim_time():
        d = state["sim_day"]; state["sim_day"] += 1
        return {"now": "2026-05-29T00:00:00+00:00", "sim_day": d, "multiplier": 4800}

    async def destiny_schedule(rows):
        return {"updated": len(rows)}

    async def generate_creative(brand, hook=None, derivative_of=None, fix_hint=None):
        if state["first_creative"]:
            state["first_creative"] = False
            return _creative(approved=False)
        return _creative(approved=True)

    async def pay_curl(url, method="POST", body=None):
        return {"url": "http://localhost:8001/img/x.png", "cost_usdc": 0.039,
                "x402_settlement_tx": "txsig"}

    async def pay_send(to_account, amount_usdc):
        return {"tx_sig": "surplus_tx", "to": to_account, "amount_usdc": amount_usdc}

    async def wallet_balance():
        return 25.0

    return Deps(
        list_products=list_products, list_orders=list_orders,
        revenue_summary=revenue_summary, create_ad_full=create_ad_full,
        update_ad=update_ad, get_insights=get_insights, get_sim_time=get_sim_time,
        destiny_schedule=destiny_schedule, generate_creative=generate_creative,
        pay_curl=pay_curl, pay_send=pay_send, wallet_balance=wallet_balance,
    )


async def _dry_run() -> None:
    import agent_sdk.model_client as mc

    async def _stub_reason(system, prompt, **kw):
        return "ritual honey buyers seeking a warm evening wind-down"

    mc.reason = _stub_reason  # avoid a live model call in the offline demo
    await outer_loop(_dry_run_deps(), http=_NullHTTP())


if __name__ == "__main__":
    if "--dry-run" in sys.argv:
        anyio.run(_dry_run)
    else:
        anyio.run(_main)
