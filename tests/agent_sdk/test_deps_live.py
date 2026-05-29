"""Contract test: live_deps() wrappers against the REAL DTU + shopify_dtu ASGI
apps, in-process via httpx ASGITransport (no ports, no x402 settlement — only
/topup is gated). This is what verifies the create→insights→orders wiring the
mocked outer-loop test cannot exercise (reviewer rec: a contract test per
wrapper catches the whole class of shape-mismatch bugs).
"""
from __future__ import annotations

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from agent_sdk import config
from agent_sdk.deps import live_deps


@pytest_asyncio.fixture
async def shop_client(tmp_path, monkeypatch):
    from shopify_dtu import db as shop_db

    path = tmp_path / "shopify.sqlite"
    monkeypatch.setattr(shop_db, "DB_PATH", str(path))
    shop_db.init_db()
    from shopify_dtu.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://shop") as c:
        yield c


@pytest_asyncio.fixture
async def dtu_client():
    # `isolate_db` (autouse, conftest) already points DTU at a tmp sqlite + init.
    from dtu.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://dtu") as c:
        yield c


@pytest.mark.asyncio
async def test_create_ad_full_and_insights_against_real_dtu(dtu_client):
    deps = live_deps(dtu=dtu_client, shop=None)

    res = await deps.create_ad_full(
        account_id=config.AD_ACCOUNT_ID,
        campaign={"name": "Apitherapy Sales", "objective": "OUTCOME_SALES",
                  "status": "ACTIVE", "special_ad_categories": []},
        adset={"name": "adset-cre", "daily_budget": 500},
        creative={"name": "cre", "image_url": "http://localhost:8001/img/x.png",
                  "body_text": "warm honey ritual", "headline": "Sip slow",
                  "link": "http://localhost:8002/storefront/products/linden-500"
                          "?click_id=abc&ad_id=PENDING"},
        ad={"name": "rain on the window"},
    )
    # All four nodes were created and IDs returned.
    for key in ("campaign_id", "adset_id", "creative_id", "ad_id"):
        assert res[key], f"missing {key} from create_ad_full: {res}"

    ad_id = res["ad_id"]

    # update_ad only sends route-allowed fields → succeeds.
    await deps.update_ad(ad_id, status="PAUSED")

    # get_insights flattens the Meta envelope + ad node into the loop's shape.
    ins = await deps.get_insights(ad_id)
    assert ins["ad_id"] == ad_id
    assert ins["adset_id"] == res["adset_id"]
    assert ins["lifecycle_state"]                      # sourced from the ad node
    assert isinstance(ins["roas"], float)              # parsed from purchase_roas[0]
    assert isinstance(ins["sim_days_since_creation"], int)
    assert 0.0 <= ins["hook_rate"] <= 1.0
    assert 0.0 <= ins["hold_rate"] <= 1.0
    # The loop's _snapshot must be buildable from this dict.
    from agent_sdk.loop import _snapshot
    snap, metrics = _snapshot(ins)
    assert snap.ad_id == ad_id


@pytest.mark.asyncio
async def test_list_orders_and_revenue_against_real_shopify(shop_client):
    from shopify_dtu.db import db

    with db() as conn:
        conn.execute(
            "INSERT INTO orders(id, sku, amount_usdc, tx_sig, reference_pubkey, "
            "click_id, ad_id, status, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            ("ord_1", "linden-500", 3.0, "sim_abc", None, "click_1", "ad_win",
             "paid", "2026-05-29T00:00:00+00:00"),
        )
        conn.execute(
            "INSERT INTO orders(id, sku, amount_usdc, tx_sig, reference_pubkey, "
            "click_id, ad_id, status, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            ("ord_2", "linden-500", 5.0, "sim_def", None, "click_2", "ad_other",
             "paid", "2026-05-29T00:01:00+00:00"),
        )

    deps = live_deps(dtu=None, shop=shop_client)

    # client-side ad_id filter (route returns all orders in a {"data":[...]} env)
    win_orders = await deps.list_orders(ad_id="ad_win")
    assert len(win_orders) == 1
    o = win_orders[0]
    assert o["order_id"] == "ord_1"          # mapped from row `id`
    assert o["ad_id"] == "ad_win"
    assert o["tx_sig"] == "sim_abc"
    assert o["amount_usdc"] == 3.0

    # revenue aggregates across all orders (no /admin/revenue route exists)
    rev = await deps.revenue_summary()
    assert rev["earned_usdc"] == 8.0
    assert rev["order_count"] == 2
