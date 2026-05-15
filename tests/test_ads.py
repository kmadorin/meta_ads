from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_create_ad_returns_pending_review(client):
    campaign = await client.post(
        "/act_X/campaigns",
        data={"name": "C", "objective": "OUTCOME_SALES"},
    )
    campaign_id = campaign.json()["id"]

    adset = await client.post(
        "/act_X/adsets",
        data={
            "name": "AS1",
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
        data={"name": "CR1", "object_story_spec": '{"page_id":"P1"}'},
    )
    creative_id = creative.json()["id"]

    response = await client.post(
        "/act_X/ads",
        data={
            "name": "Ad1",
            "adset_id": adset_id,
            "creative": f'{{"creative_id":"{creative_id}"}}',
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["review_status"] == "PENDING_REVIEW"

    listing = await client.get("/act_X/ads")
    rows = listing.json()["data"]
    match = [row for row in rows if row["id"] == body["id"]][0]
    assert match["adset_id"] == adset_id
    assert match["creative_id"] == creative_id
    assert match["lifecycle_state"] == "PENDING_REVIEW"


@pytest.mark.asyncio
async def test_create_ad_missing_creative_returns_meta_error(client):
    response = await client.post("/act_X/ads", data={"name": "x", "adset_id": "y"})
    assert response.status_code == 400
    assert "error" in response.json()
