from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_create_adset_decodes_targeting_json(client):
    campaign = await client.post(
        "/act_X/campaigns",
        data={"name": "C", "objective": "OUTCOME_SALES"},
    )
    campaign_id = campaign.json()["id"]

    response = await client.post(
        "/act_X/adsets",
        data={
            "name": "AS1",
            "campaign_id": campaign_id,
            "daily_budget": "1000",
            "billing_event": "IMPRESSIONS",
            "optimization_goal": "OFFSITE_CONVERSIONS",
            "targeting": '{"geo_locations":{"countries":["US"]}}',
        },
    )
    assert response.status_code == 200

    listing = await client.get("/act_X/adsets")
    rows = listing.json()["data"]
    match = [row for row in rows if row["id"] == response.json()["id"]][0]
    assert match["targeting"] == {"geo_locations": {"countries": ["US"]}}
    assert match["daily_budget"] == 1000
    assert match["campaign_id"] == campaign_id


@pytest.mark.asyncio
async def test_create_adset_missing_required_returns_meta_error(client):
    response = await client.post("/act_X/adsets", data={"name": "X"})
    assert response.status_code == 400
    assert "error" in response.json()
