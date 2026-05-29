from __future__ import annotations

import uuid
from typing import Any

from agent_sdk import config, model_client
from agent_sdk.events import Event, emit_action
from agent_sdk.policy import AdSnapshot, Insights, Order, apply_policy


def _snapshot(ins: dict) -> tuple[AdSnapshot, Insights]:
    ad = AdSnapshot(
        ad_id=ins["ad_id"], adset_id=ins["adset_id"], sku=ins["sku"],
        lifecycle_state=ins["lifecycle_state"], review_feedback=ins.get("review_feedback"),
        sim_days_since_creation=int(ins["sim_days_since_creation"]),
    )
    metrics = Insights(
        hook_rate=float(ins["hook_rate"]), hold_rate=float(ins["hold_rate"]),
        roas=float(ins["roas"]), hold_rate_24h_decay=float(ins.get("hold_rate_24h_decay", 0.0)),
    )
    return ad, metrics


async def outer_loop(deps, http) -> dict[str, Any]:
    brand = {"name": "Apitherapy", "voice": "warm, artisanal"}

    # 1. read store → infer audience
    products = await deps.list_products()
    audience = await model_client.reason(
        "You infer ad audiences.", f"Products: {products}. One-line audience.")
    brand["products"] = products
    brand["audience"] = audience
    await emit_action(Event("ads-manager", "read_brand",
        thought=f"{len(products)} SKUs; audience: {audience}"), http)

    # 2. plan
    plan = await model_client.reason("You plan ad campaigns.", f"Plan for {brand}")
    await emit_action(Event("ads-manager", "plan", thought=plan or "objective=sales"), http)

    # 3. generate N variants (regen loop on Editor reject)
    creatives = []
    for i in range(config.N_VARIANTS):
        c = await deps.generate_creative(brand)
        while not c.approved:
            await emit_action(Event("editor", "creative_rejected",
                thought=f"QA reject: {c.reject_reason}", target_id=c.creative_id), http)
            c = await deps.generate_creative(brand, fix_hint=c.reject_reason)
        await emit_action(Event("creator", "creative_generated",
            thought=f"variant {i+1} approved (score {c.qa_score})",
            target_id=c.creative_id, cost_usdc=c.cost_usdc,
            asset_preview=c.image_url), http)
        creatives.append(c)

    # 4. ship to Meta + build storefront link with click_id+ad_id
    shipped = []
    for c in creatives:
        click_id = str(uuid.uuid4())
        sku = brand["products"][0]["sku"]
        res = await deps.create_ad_full(
            account_id=config.AD_ACCOUNT_ID,
            campaign={"name": "Apitherapy Sales", "objective": "OUTCOME_SALES",
                      "status": "ACTIVE", "special_ad_categories": []},
            adset={"name": f"adset-{c.creative_id}", "daily_budget": 500},
            creative={"name": c.creative_id, "image_url": c.image_url,
                      "body_text": c.primary_text, "headline": c.headline,
                      "link": f"{config.SHOPIFY_BASE_URL}/storefront/products/{sku}"
                              f"?click_id={click_id}&ad_id=PENDING"},
            ad={"name": c.hook[:40]},
        )
        ad_id = res["ad_id"]
        # NOTE: the creative's storefront link is immutable on this DTU
        # (CREATIVE_FIELDS = {"name"}; `link` lives in object_story_spec and the
        # update route silently drops it). The ad_id isn't known until the ad
        # exists — after the creative — so the link carries ad_id=PENDING and
        # attribution keys on click_id (orders carry click_id, contracts §5).
        # Resolving ad_id into the link pre-click needs a DTU contract change
        # (out of P5 scope); tracked as a follow-up.
        shipped.append({"ad_id": ad_id, "adset_id": res["adset_id"], "click_id": click_id})
        await emit_action(Event("ads-manager", "shipped",
            thought=f"shipped ad {ad_id}", tool_call="create_ad",
            target_id=ad_id, asset_preview=c.image_url), http)

    # 5. assign destinies (guarantees one of each decision fires — master §3.3)
    destinies = ["WINNER", "LOSER", "FATIGUE", "REJECT", "DERIVATIVE", "ORGANIC"]
    schedule = [{"ad_id": s["ad_id"], "destiny": destinies[i % len(destinies)]}
                for i, s in enumerate(shipped)]
    await deps.destiny_schedule(schedule)

    # 6. monitor loop (each sim-day)
    spent = sum(c.cost_usdc for c in creatives)
    earned = 0.0
    seen_orders: set[str] = set()
    while True:
        t = await deps.get_sim_time()
        sim_day = int(t["sim_day"])
        await emit_action(Event("ads-manager", "sim_advanced",
            thought=f"sim_day {sim_day}"), http)

        for s in list(shipped):
            ins = await deps.get_insights(s["ad_id"])
            ad, metrics = _snapshot(ins)
            orders_raw = await deps.list_orders(ad_id=ad.ad_id)
            orders = [Order(o["order_id"], o["ad_id"], o["tx_sig"], float(o["amount_usdc"]))
                      for o in orders_raw]

            # watch revenue: attribute + react
            for o in orders:
                if o.order_id not in seen_orders:
                    seen_orders.add(o.order_id)
                    earned += o.amount_usdc
                    await emit_action(Event("ads-manager", "order_seen",
                        thought=f"order {o.order_id} ${o.amount_usdc:.2f} → ad {o.ad_id}",
                        target_id=o.ad_id, tx_sig=o.tx_sig, cost_usdc=0.0,
                        args={"amount_usdc": o.amount_usdc, "order_id": o.order_id},
                        result={"amount_usdc": o.amount_usdc, "order_id": o.order_id}), http)

            decision = apply_policy(ad, metrics, orders)
            if decision.kind == "KILL":
                await deps.update_ad(ad.ad_id, status="PAUSED")
                await emit_action(Event("ads-manager", "killed",
                    thought=decision.reasoning, tool_call="update_ad",
                    target_id=ad.ad_id), http)
                shipped.remove(s)
            elif decision.kind == "SCALE":
                await deps.update_ad(ad.adset_id, daily_budget=1000)
                await emit_action(Event("ads-manager", "scaled",
                    thought=decision.reasoning, tool_call="update_ad",
                    target_id=ad.ad_id), http)
            elif decision.kind == "ROTATE":
                c2 = await deps.generate_creative(brand, hook=None, derivative_of=ad.ad_id)
                await deps.update_ad(ad.ad_id, status="PAUSED")
                await emit_action(Event("ads-manager", "rotated",
                    thought=decision.reasoning, target_id=ad.ad_id,
                    asset_preview=c2.image_url, cost_usdc=c2.cost_usdc), http)
                shipped.remove(s)
            elif decision.kind == "REGEN":
                c2 = await deps.generate_creative(brand, fix_hint=decision.fix_hint)
                await deps.update_ad(ad.ad_id, creative_id=c2.creative_id)
                await emit_action(Event("ads-manager", "regenerated",
                    thought=decision.reasoning, target_id=ad.ad_id,
                    asset_preview=c2.image_url, cost_usdc=c2.cost_usdc), http)

        # termination: 5 sim-days OR wallet < $1
        balance = await deps.wallet_balance()
        if sim_day >= config.MAX_SIM_DAYS - 1 or balance < config.MIN_WALLET_USDC:
            break

    # 7. report profit
    surplus = max(0.0, earned - spent)
    await emit_action(Event("ads-manager", "run_complete",
        thought=f"spent ${spent:.2f}, earned ${earned:.2f}, surplus ${surplus:.2f}",
        result={
            "spent_usdc": spent,
            "earned_usdc": earned,
            "surplus_usdc": surplus,
            "spent": spent,
            "earned": earned,
            "surplus": surplus,
        }), http)

    # 8. return surplus → owner-pocket
    tx = await deps.pay_send(config.OWNER_POCKET, surplus if surplus > 0 else 0.0)
    await emit_action(Event("ads-manager", "surplus_returned",
        thought=f"returned ${surplus:.2f} to owner-pocket",
        target_id=config.OWNER_POCKET, tx_sig=tx.get("tx_sig"),
        cost_usdc=0.0,
        result={"surplus_usdc": surplus, **tx}), http)

    return {"spent": spent, "earned": earned, "surplus": surplus}
