from __future__ import annotations

import re

import pytest


@pytest.mark.asyncio
async def test_create_campaign_returns_15_digit_id(client):
    response = await client.post(
        "/act_X/campaigns",
        data={"name": "Test", "objective": "OUTCOME_SALES"},
    )
    assert response.status_code == 200
    assert re.fullmatch(r"\d{15}", response.json()["id"])


@pytest.mark.asyncio
async def test_create_campaign_persists_fields(client):
    response = await client.post(
        "/act_X/campaigns",
        data={
            "name": "C1",
            "objective": "OUTCOME_SALES",
            "status": "ACTIVE",
            "special_ad_categories": '["HOUSING"]',
        },
    )
    campaign_id = response.json()["id"]

    listing = await client.get("/act_X/campaigns")
    assert listing.status_code == 200
    matches = [row for row in listing.json()["data"] if row["id"] == campaign_id]
    assert matches
    row = matches[0]
    assert row["name"] == "C1"
    assert row["objective"] == "OUTCOME_SALES"
    assert row["status"] == "ACTIVE"
    assert row["special_ad_categories"] == ["HOUSING"]


@pytest.mark.asyncio
async def test_create_campaign_missing_name_returns_meta_error(client):
    response = await client.post("/act_X/campaigns", data={"objective": "OUTCOME_SALES"})
    assert response.status_code == 400
    assert "error" in response.json()


@pytest.mark.asyncio
async def test_list_campaigns_paging_shape(client):
    await client.post("/act_X/campaigns", data={"name": "A", "objective": "OUTCOME_SALES"})
    response = await client.get("/act_X/campaigns")
    body = response.json()
    assert "data" in body
    assert "paging" in body
    assert "cursors" in body["paging"]
