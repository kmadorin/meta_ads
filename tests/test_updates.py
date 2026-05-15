from __future__ import annotations

import pytest

from dtu import db as db_module


async def _make_full_ad(client):
    campaign = await client.post(
        "/act_X/campaigns",
        data={"name": "C", "objective": "OUTCOME_SALES"},
    )
    campaign_id = campaign.json()["id"]
    adset = await client.post(
        "/act_X/adsets",
        data={
            "name": "AS",
            "campaign_id": campaign_id,
            "daily_budget": "500",
            "billing_event": "IMPRESSIONS",
            "optimization_goal": "OFFSITE_CONVERSIONS",
            "targeting": '{"geo_locations":{"countries":["US"]}}',
        },
    )
    adset_id = adset.json()["id"]
    creative = await client.post(
        "/act_X/adcreatives",
        data={"name": "CR", "object_story_spec": '{"page_id":"P1"}'},
    )
    creative_id = creative.json()["id"]
    ad = await client.post(
        "/act_X/ads",
        data={"name": "Ad1", "adset_id": adset_id, "creative": f'{{"creative_id":"{creative_id}"}}'},
    )
    return campaign_id, adset_id, creative_id, ad.json()["id"]


@pytest.mark.asyncio
async def test_update_campaign_status(client):
    campaign_id, _, _, _ = await _make_full_ad(client)
    response = await client.post(f"/{campaign_id}", data={"status": "ACTIVE", "name": "Renamed"})
    assert response.status_code == 200
    assert response.json() == {"success": True}

    listing = await client.get("/act_X/campaigns")
    row = [campaign for campaign in listing.json()["data"] if campaign["id"] == campaign_id][0]
    assert row["status"] == "ACTIVE"
    assert row["name"] == "Renamed"


@pytest.mark.asyncio
async def test_update_adset_daily_budget(client):
    _, adset_id, _, _ = await _make_full_ad(client)
    response = await client.post(f"/{adset_id}", data={"daily_budget": "2000"})
    assert response.status_code == 200

    listing = await client.get("/act_X/adsets")
    row = [adset for adset in listing.json()["data"] if adset["id"] == adset_id][0]
    assert row["daily_budget"] == 2000


@pytest.mark.asyncio
async def test_update_ad_status(client):
    _, _, _, ad_id = await _make_full_ad(client)
    response = await client.post(f"/{ad_id}", data={"status": "PAUSED", "name": "Renamed"})
    assert response.status_code == 200

    listing = await client.get("/act_X/ads")
    row = [ad for ad in listing.json()["data"] if ad["id"] == ad_id][0]
    assert row["status"] == "PAUSED"
    assert row["name"] == "Renamed"


@pytest.mark.asyncio
async def test_update_ad_creative_id_resets_review_state(client):
    _, _, _, ad_id = await _make_full_ad(client)
    replacement = await client.post(
        "/act_X/adcreatives",
        data={"name": "CR2", "object_story_spec": '{"page_id":"P2"}'},
    )
    replacement_id = replacement.json()["id"]

    with db_module.db() as conn:
        conn.execute(
            "UPDATE ads SET review_status=?, review_feedback=?, lifecycle_state=? WHERE id=?",
            ("APPROVED", "old feedback", "ACTIVE", ad_id),
        )

    response = await client.post(f"/{ad_id}", data={"creative_id": replacement_id})
    assert response.status_code == 200
    assert response.json() == {"success": True}

    listing = await client.get("/act_X/ads")
    row = [ad for ad in listing.json()["data"] if ad["id"] == ad_id][0]
    assert row["creative_id"] == replacement_id
    assert row["review_status"] == "PENDING_REVIEW"
    assert row["review_feedback"] is None
    assert row["lifecycle_state"] == "PENDING_REVIEW"


@pytest.mark.asyncio
async def test_update_unknown_id_returns_meta_404(client):
    response = await client.post("/999999999999999", data={"name": "x"})
    assert response.status_code == 404
    assert "error" in response.json()
