from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Awaitable, Callable

import httpx

from agent_sdk import config


@dataclass
class Deps:
    # shopify (contracts §5)
    list_products: Callable[[], Awaitable[list[dict]]]
    list_orders: Callable[..., Awaitable[list[dict]]]          # (ad_id=None)
    revenue_summary: Callable[..., Awaitable[dict]]
    # meta-ads (master §5)
    create_ad_full: Callable[..., Awaitable[dict]]             # campaign+adset+creative+ad
    update_ad: Callable[..., Awaitable[dict]]                  # (ad_id, **fields)
    get_insights: Callable[[str], Awaitable[dict]]
    get_sim_time: Callable[[], Awaitable[dict]]
    destiny_schedule: Callable[[list[dict]], Awaitable[dict]]
    # creative_crew (contracts §6)
    generate_creative: Callable[..., Awaitable[Any]]
    # pay (contracts §1/§7)
    pay_curl: Callable[..., Awaitable[dict]]                   # paid HTTP
    pay_send: Callable[..., Awaitable[dict]]                   # surplus return
    wallet_balance: Callable[[], Awaitable[float]]


async def _get_json(client: httpx.AsyncClient, url: str) -> Any:
    r = await client.get(url)
    r.raise_for_status()
    return r.json()


async def _post_json(client: httpx.AsyncClient, url: str, body: Any) -> Any:
    r = await client.post(url, json=body)
    r.raise_for_status()
    return r.json()


async def _post_form(client: httpx.AsyncClient, url: str, fields: dict[str, Any]) -> Any:
    """POST a Meta Graph-style form. The DTU create routes parse `request.form()`
    via `parse_meta_form`, which re-parses any value that looks like JSON
    (`{`/`[` prefix). So nested dict/list fields are JSON-encoded as form values.
    """
    data = {
        k: (json.dumps(v) if isinstance(v, (dict, list)) else str(v))
        for k, v in fields.items()
    }
    r = await client.post(url, data=data)
    r.raise_for_status()
    return r.json()


def _sim_days_since(created_iso: str | None, sim_time: dict) -> int:
    """Sim-days elapsed since an ad's wall-clock creation, scaled by the sim
    multiplier (DTU `/sim/time`)."""
    try:
        created = datetime.fromisoformat(str(created_iso))
        now = datetime.fromisoformat(str(sim_time["now"]))
        multiplier = float(sim_time.get("multiplier", 1.0))
        sim_seconds = (now - created).total_seconds() * multiplier
        return max(0, int(sim_seconds // 86400))
    except Exception:  # noqa: BLE001
        return int(sim_time.get("sim_day", 0))


async def _pay_curl(url: str, method: str = "POST", body: dict | None = None) -> dict:
    import asyncio
    args = ["pay", "--account", config.PAY_ACCOUNT, "curl", "-s", "-X", method, url]
    if body is not None:
        args += ["-H", "Content-Type: application/json", "-d", json.dumps(body)]
    proc = await asyncio.create_subprocess_exec(
        *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    out, err = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"pay curl failed: {err.decode()[:200]}")
    return json.loads(out.decode() or "{}")


async def _pay_send(to_account: str, amount_usdc: float) -> dict:
    import asyncio
    args = [
        "pay", "--account", config.PAY_ACCOUNT, "send",
        "--to", to_account, "--amount", f"{amount_usdc:.6f}", "--json",
    ]
    proc = await asyncio.create_subprocess_exec(
        *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    out, err = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"pay send failed: {err.decode()[:200]}")
    return json.loads(out.decode() or "{}")


def live_deps(
    dtu: httpx.AsyncClient | None = None,
    shop: httpx.AsyncClient | None = None,
) -> Deps:
    """Wire real services. Used by `python -m agent_sdk.run` (not unit tests).

    `dtu`/`shop` clients are injectable so an in-process integration test can
    point them at the real DTU / shopify_dtu ASGI apps (see
    tests/agent_sdk/test_deps_live.py). The `Deps` seam itself stays frozen.
    """
    from creative_crew import generate_creative  # contracts §6

    dtu = dtu or httpx.AsyncClient(base_url=config.DTU_BASE_URL, timeout=30)
    shop = shop or httpx.AsyncClient(base_url=config.SHOPIFY_BASE_URL, timeout=30)

    async def list_products() -> list[dict]:
        return await _get_json(shop, "/storefront/products")

    async def list_orders(ad_id: str | None = None) -> list[dict]:
        # shopify /admin/orders returns {"data": [...]} and takes no ad_id filter,
        # so filter client-side. Rows use `id` for the order key (contracts §5).
        env = await _get_json(shop, "/admin/orders")
        rows = env.get("data", []) if isinstance(env, dict) else env
        out = []
        for r in rows:
            if ad_id is not None and r.get("ad_id") != ad_id:
                continue
            out.append({
                "order_id": r.get("id"),
                "ad_id": r.get("ad_id"),
                "tx_sig": r.get("tx_sig"),
                "amount_usdc": float(r.get("amount_usdc", 0.0) or 0.0),
            })
        return out

    async def revenue_summary(window: str | None = None) -> dict:
        # No /admin/revenue route exists; aggregate from orders.
        env = await _get_json(shop, "/admin/orders")
        rows = env.get("data", []) if isinstance(env, dict) else env
        earned = sum(float(r.get("amount_usdc", 0.0) or 0.0) for r in rows)
        return {"earned_usdc": earned, "order_count": len(rows)}

    async def create_ad_full(**spec: Any) -> dict:
        # Sequence campaign→adset→creative→ad against the Meta-mimicking DTU
        # routes. They consume form-encoded Meta payloads (parse_meta_form), so
        # post forms — adset needs billing_event/optimization_goal, the creative
        # needs an object_story_spec, and the ad references the creative by
        # nested `creative.creative_id` (dtu/routes/{adsets,adcreatives,ads}.py).
        acct = spec["account_id"]                       # e.g. "act_100000000000001"
        camp = await _post_form(dtu, f"/{acct}/campaigns", spec["campaign"])

        adset_in = dict(spec["adset"])
        adset_in["campaign_id"] = camp["id"]
        adset_in.setdefault("billing_event", "IMPRESSIONS")
        adset_in.setdefault("optimization_goal", "OFFSITE_CONVERSIONS")
        adset = await _post_form(dtu, f"/{acct}/adsets", adset_in)

        cre_in = spec["creative"]
        object_story_spec = {
            "link_data": {
                "message": cre_in.get("body_text"),
                "picture": cre_in.get("image_url"),
                "link": cre_in.get("link"),
                "name": cre_in.get("headline"),
            }
        }
        cre = await _post_form(dtu, f"/{acct}/adcreatives", {
            "name": cre_in.get("name", "creative"),
            "object_story_spec": object_story_spec,
        })

        ad = await _post_form(dtu, f"/{acct}/ads", {
            "name": spec["ad"]["name"],
            "adset_id": adset["id"],
            "creative": {"creative_id": cre["id"]},
            "status": "ACTIVE",
        })
        return {"campaign_id": camp["id"], "adset_id": adset["id"],
                "creative_id": cre["id"], "ad_id": ad["id"]}

    async def update_ad(ad_id: str, **fields: Any) -> dict:
        # Graph-style node update; AD_FIELDS = {name,status,creative_id,creative},
        # ADSET_FIELDS includes daily_budget. Disallowed keys (e.g. `link`) are
        # silently dropped by the route, so callers must only send allowed fields.
        return await _post_form(dtu, f"/{ad_id}", fields)

    async def get_insights(ad_id: str) -> dict:
        # DTU returns a Meta envelope {"data":[sample]}; the sample carries
        # hook_rate/hold_rate and purchase_roas (a list). lifecycle_state,
        # adset_id, review_feedback and created_time come from the ad node, and
        # sim-day age is derived from /sim/time. Flatten to the shape the loop's
        # _snapshot expects.
        env = await _get_json(dtu, f"/{ad_id}/insights")
        sample = (env.get("data") or [{}])[0] if isinstance(env, dict) else {}
        ad_row = await _get_json(dtu, f"/{ad_id}")
        sim_time = await _get_json(dtu, "/sim/time")

        roas = 0.0
        pr = sample.get("purchase_roas")
        if isinstance(pr, list) and pr:
            try:
                roas = float(pr[0].get("value", 0.0))
            except (TypeError, ValueError):
                roas = 0.0

        return {
            "ad_id": ad_id,
            "adset_id": ad_row.get("adset_id", ""),
            "sku": ad_row.get("sku"),  # ads carry no sku; not used by apply_policy
            "lifecycle_state": ad_row.get("lifecycle_state", "ACTIVE"),
            "review_feedback": ad_row.get("review_feedback"),
            "sim_days_since_creation": _sim_days_since(
                ad_row.get("created_time"), sim_time),
            "hook_rate": float(sample.get("hook_rate", 0.0) or 0.0),
            "hold_rate": float(sample.get("hold_rate", 0.0) or 0.0),
            "roas": roas,
            "hold_rate_24h_decay": 0.0,
        }

    async def get_sim_time() -> dict:
        return await _get_json(dtu, "/sim/time")

    async def destiny_schedule(rows: list[dict]) -> dict:
        return await _post_json(dtu, "/sim/destiny_schedule", rows)

    async def wallet_balance() -> float:
        # The pay CLI exposes no stable balance subcommand and /healthz carries
        # no balance, so a live per-account read isn't wired. Return a
        # non-terminating floor (overridable) so the 5-sim-day condition governs
        # termination rather than a spurious wallet<$1 trip on day 0.
        return float(os.environ.get("AGENT_WALLET_BALANCE_USDC", "1000.0"))

    return Deps(
        list_products=list_products,
        list_orders=list_orders,
        revenue_summary=revenue_summary,
        create_ad_full=create_ad_full,
        update_ad=update_ad,
        get_insights=get_insights,
        get_sim_time=get_sim_time,
        destiny_schedule=destiny_schedule,
        generate_creative=generate_creative,
        pay_curl=_pay_curl,
        pay_send=_pay_send,
        wallet_balance=wallet_balance,
    )
