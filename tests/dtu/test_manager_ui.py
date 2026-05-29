from __future__ import annotations

import json

import pytest

from dtu.db import db, iso_now, snowflake


def _insert_rejected_ad():
    """Seed one campaign/adset/creative/ad with a REJECTED lifecycle, on act_X."""
    now = iso_now()
    with db() as conn:
        camp = snowflake()
        conn.execute(
            "INSERT INTO campaigns(id,account_id,name,objective,status,buying_type,"
            "special_ad_categories_json,created_at) VALUES (?,?,?,?,?,?,?,?)",
            (camp, "act_X", "Honey Sales", "OUTCOME_SALES", "ACTIVE", "AUCTION", "[]", now),
        )
        adset = snowflake()
        conn.execute(
            "INSERT INTO adsets(id,account_id,campaign_id,name,daily_budget,billing_event,"
            "optimization_goal,bid_strategy,targeting_json,status,start_time,created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (adset, "act_X", camp, "Broad", 5000, "IMPRESSIONS", "OFFSITE_CONVERSIONS",
             "LOWEST_COST_WITHOUT_CAP", "{}", "ACTIVE", now, now),
        )
        creative = snowflake()
        spec = {"page_id": "1", "link_data": {
            "name": "Pure Linden Honey", "message": "Raw from Fruska Gora.",
            "call_to_action": {"type": "SHOP_NOW"}, "link": "http://localhost:8002/p/honey",
            "picture": "http://localhost:8001/img/x.png"}}
        conn.execute(
            "INSERT INTO adcreatives(id,account_id,name,object_story_spec_json,image_url,"
            "body_text,hook_category,created_at) VALUES (?,?,?,?,?,?,?,?)",
            (creative, "act_X", "C1", json.dumps(spec), spec["link_data"]["picture"],
             "Raw from Fruska Gora.", None, now),
        )
        ad = snowflake()
        conn.execute(
            "INSERT INTO ads(id,account_id,name,adset_id,creative_id,status,review_status,"
            "review_feedback,lifecycle_state,state_entered_at,fingerprint,created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (ad, "act_X", "Ad Rejected", adset, creative, "ACTIVE", "DISAPPROVED",
             "Misleading claim", "REJECTED", now, None, now),
        )
    return ad


@pytest.mark.asyncio
async def test_manager_page_200_and_trio(client):
    r = await client.get("/manager")
    assert r.status_code == 200
    body = r.text
    for token in ["act_", "Campaigns", "Ad sets", "Ads", "Audiences", "+ Create"]:
        assert token in body, token


@pytest.mark.asyncio
async def test_manager_js_has_delivery_and_dot(client):
    r = await client.get("/manager/static/manager.js")
    assert r.status_code == 200
    for token in ["Delivery", "status-dot", "Shop Now", "dot--rejected"]:
        assert token in r.text, token


@pytest.mark.asyncio
async def test_snapshot_keys_and_account(client):
    r = await client.get("/manager/api/snapshot")
    assert r.status_code == 200
    data = r.json()
    assert set(["account", "campaigns", "adsets", "ads"]).issubset(data.keys())
    assert data["account"]["id"].startswith("act_")


@pytest.mark.asyncio
async def test_rejected_ad_renders_rejected_delivery(client, monkeypatch):
    monkeypatch.setenv("DTU_ACCOUNT_ID", "act_X")
    _insert_rejected_ad()
    r = await client.get("/manager/api/snapshot")
    assert r.status_code == 200
    ads = r.json()["ads"]
    assert ads, "expected at least one ad"
    rejected = [a for a in ads if a["delivery"]["label"] == "Rejected"]
    assert rejected, "expected a Rejected delivery label"
    assert rejected[0]["delivery"]["dot_class"] == "dot--rejected"
    assert rejected[0]["creative"]["headline"] == "Pure Linden Honey"
    assert rejected[0]["creative"]["cta"] == "Shop Now"
