from __future__ import annotations

import json
from dataclasses import dataclass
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


async def _pay_curl(url: str, method: str = "POST", body: dict | None = None) -> dict:
    import asyncio
    args = ["pay", "--account", config.PAY_ACCOUNT, "curl", url, "--method", method]
    if body is not None:
        args += ["--body", json.dumps(body)]
    args += ["--json"]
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


def live_deps() -> Deps:
    """Wire real services. Used by `python -m agent_sdk.run` (not by unit tests)."""
    from creative_crew import generate_creative  # contracts §6

    dtu = httpx.AsyncClient(base_url=config.DTU_BASE_URL, timeout=30)
    shop = httpx.AsyncClient(base_url=config.SHOPIFY_BASE_URL, timeout=30)

    async def list_products() -> list[dict]:
        return await _get_json(shop, "/storefront/products")

    async def list_orders(ad_id: str | None = None) -> list[dict]:
        q = f"?ad_id={ad_id}" if ad_id else ""
        return await _get_json(shop, f"/admin/orders{q}")

    async def revenue_summary(window: str | None = None) -> dict:
        q = f"?window={window}" if window else ""
        return await _get_json(shop, f"/admin/revenue{q}")

    async def create_ad_full(**spec: Any) -> dict:
        # Sequence campaign→adset→creative→ad via DTU (meta-ads MCP equivalent routes).
        acct = spec["account_id"]
        camp = await _post_json(dtu, f"/{acct}/campaigns", spec["campaign"])
        spec["adset"]["campaign_id"] = camp["id"]
        adset = await _post_json(dtu, f"/{acct}/adsets", spec["adset"])
        cre = await _post_json(dtu, f"/{acct}/adcreatives", spec["creative"])
        ad = await _post_json(dtu, f"/{acct}/ads", {
            "adset_id": adset["id"], "creative_id": cre["id"],
            "name": spec["ad"]["name"], "status": "ACTIVE",
        })
        return {"campaign_id": camp["id"], "adset_id": adset["id"],
                "creative_id": cre["id"], "ad_id": ad["id"]}

    async def update_ad(ad_id: str, **fields: Any) -> dict:
        return await _post_json(dtu, f"/{ad_id}", fields)

    async def get_insights(ad_id: str) -> dict:
        return await _get_json(dtu, f"/{ad_id}/insights")

    async def get_sim_time() -> dict:
        return await _get_json(dtu, "/sim/time")

    async def destiny_schedule(rows: list[dict]) -> dict:
        return await _post_json(dtu, "/sim/destiny_schedule", rows)

    async def wallet_balance() -> float:
        res = await _pay_curl(f"{config.DTU_BASE_URL}/healthz", method="GET")
        return float(res.get("balance_usdc", 0.0))  # placeholder; real read via pay account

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
