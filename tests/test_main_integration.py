from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_root_returns_ok(client):
    response = await client.get("/")
    assert response.status_code == 200
    assert response.json() == {"service": "dtu", "status": "ok"}


@pytest.mark.asyncio
async def test_unknown_path_returns_meta_404(client):
    response = await client.get("/no-such-thing")
    assert response.status_code == 404
    assert "error" in response.json()


@pytest.mark.asyncio
async def test_full_round_trip_campaign_adset_creative_ad(client):
    campaign = await client.post(
        "/act_Z/campaigns",
        data={"name": "Cmp", "objective": "OUTCOME_SALES"},
    )
    campaign_id = campaign.json()["id"]

    adset = await client.post(
        "/act_Z/adsets",
        data={
            "name": "AS1",
            "campaign_id": campaign_id,
            "daily_budget": "1500",
            "billing_event": "IMPRESSIONS",
            "optimization_goal": "OFFSITE_CONVERSIONS",
            "targeting": '{"geo_locations":{"countries":["US"]}}',
        },
    )
    adset_id = adset.json()["id"]

    creative = await client.post(
        "/act_Z/adcreatives",
        data={
            "name": "CR1",
            "object_story_spec": '{"page_id":"P1","link_data":{"link":"https://x.test","message":"hello"}}',
        },
    )
    creative_id = creative.json()["id"]

    ad = await client.post(
        "/act_Z/ads",
        data={"name": "Ad1", "adset_id": adset_id, "creative": f'{{"creative_id":"{creative_id}"}}'},
    )
    ad_id = ad.json()["id"]
    assert ad.json()["review_status"] == "PENDING_REVIEW"

    for listing_path, object_id in (
        ("/act_Z/campaigns", campaign_id),
        ("/act_Z/adsets", adset_id),
        ("/act_Z/adcreatives", creative_id),
        ("/act_Z/ads", ad_id),
    ):
        response = await client.get(listing_path)
        assert any(row["id"] == object_id for row in response.json()["data"])

    response = await client.post(f"/{campaign_id}", data={"status": "ACTIVE"})
    assert response.json() == {"success": True}
    response = await client.post(f"/{adset_id}", data={"daily_budget": "3000"})
    assert response.json() == {"success": True}
    response = await client.post(f"/{ad_id}", data={"status": "PAUSED"})
    assert response.json() == {"success": True}

    final_adsets = (await client.get("/act_Z/adsets")).json()["data"]
    assert [row for row in final_adsets if row["id"] == adset_id][0]["daily_budget"] == 3000
