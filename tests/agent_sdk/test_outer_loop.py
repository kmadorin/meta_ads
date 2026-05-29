from __future__ import annotations

import pytest

from agent_sdk.deps import Deps
from agent_sdk.loop import outer_loop


class Captured:
    def __init__(self):
        self.events = []
        self.timeline = []

    async def post(self, url, json=None, **kw):
        if "/api/timeline" in url:
            self.timeline.append(json)
        elif url.endswith("/decision"):
            self.events.append(json["action"])
        class R: status_code = 200
        return R()


def _fake_creative(approved=True, reject="low_quality_image"):
    class C:
        creative_id = "cre_x"
        hook = "rain on the window, honey in the tea"
        primary_text = "p"; headline = "h"; cta = "Shop Now"
        image_url = "http://localhost:8001/img/x.png"
        persona = "ritual-seeker"; value_driver = "outcome"
        qa_score = 9 if approved else 3
    c = C(); c.approved = approved; c.reject_reason = None if approved else reject
    c.cost_usdc = 0.039
    return c


def make_deps(captured):
    # 4 ads: one each WINNER(SCALE), LOSER(KILL), FATIGUE(ROTATE), REJECT(REGEN)
    ads = {
        "ad_win":  ("STEADY", 3, None,                 dict(hook_rate=0.4, hold_rate=0.35, roas=3.0)),
        "ad_lose": ("LEARNING", 2, None,               dict(hook_rate=0.10, hold_rate=0.10, roas=0.2)),
        "ad_fat":  ("FATIGUING", 3, None,              dict(hook_rate=0.3, hold_rate=0.2, roas=1.0)),
        "ad_rej":  ("REJECTED", 1, "text_overlay_too_high", dict(hook_rate=0.0, hold_rate=0.0, roas=0.0)),
    }
    state = {"sim_day": 0, "first_creative": True}

    async def list_products():
        return [{"sku": "linden-500", "title": "Linden Honey 500g",
                 "price_usdc": 3.0, "category": "honey", "image_url": "x"}]

    async def list_orders(ad_id=None):
        if state["sim_day"] >= 3 and ad_id == "ad_win":
            return [{"order_id": "o1", "ad_id": "ad_win", "tx_sig": "sim_abc", "amount_usdc": 3.0}]
        return []

    async def revenue_summary(window=None):
        return {"earned_usdc": 3.0}

    created = iter(["ad_win", "ad_lose", "ad_fat", "ad_rej"])

    async def create_ad_full(**spec):
        aid = next(created)
        return {"campaign_id": "c", "adset_id": f"as_{aid}",
                "creative_id": "cre", "ad_id": aid}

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
        # First call after a REJECT is the regen; otherwise normal. One initial reject drama:
        if state["first_creative"]:
            state["first_creative"] = False
            return _fake_creative(approved=False)
        return _fake_creative(approved=True)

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


@pytest.mark.asyncio
async def test_full_run_emits_every_decision_and_surplus(monkeypatch):
    captured = Captured()
    import agent_sdk.events as events
    import agent_sdk.model_client as mc
    monkeypatch.setattr(mc, "reason", lambda system, prompt, **k: _aretn("audience: ritual honey buyers"))
    # inject the captured http into emit_action via loop's http factory
    deps = make_deps(captured)
    await outer_loop(deps, http=captured)

    seen = set(captured.events)
    for action in {"read_brand", "plan", "creative_generated", "creative_rejected",
                   "shipped", "sim_advanced", "killed", "scaled", "rotated",
                   "regenerated", "order_seen", "run_complete", "surplus_returned"}:
        assert action in seen, f"missing event: {action} (saw {sorted(seen)})"

    shipped = [e for e in captured.timeline if e["action"] == "shipped"]
    assert shipped
    assert shipped[0]["args"]["ad_id"].startswith("ad_")

    order_seen = [e for e in captured.timeline if e["action"] == "order_seen"]
    assert order_seen
    assert order_seen[0]["args"]["amount_usdc"] == 3.0
    assert order_seen[0]["result"]["amount_usdc"] == 3.0

    run_complete = [e for e in captured.timeline if e["action"] == "run_complete"][-1]
    assert run_complete["result"]["spent_usdc"] > 0
    assert run_complete["result"]["earned_usdc"] == 3.0

    surplus_returned = [e for e in captured.timeline if e["action"] == "surplus_returned"][-1]
    assert surplus_returned["result"]["surplus_usdc"] >= 0


async def _aretn(v):
    return v
