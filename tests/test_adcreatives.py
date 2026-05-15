from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_create_adcreative_with_object_story_spec(client):
    spec = '{"page_id":"P1","link_data":{"link":"https://x.test","message":"hi"}}'
    response = await client.post(
        "/act_X/adcreatives",
        data={"name": "CR1", "object_story_spec": spec},
    )
    assert response.status_code == 200
    creative_id = response.json()["id"]

    listing = await client.get("/act_X/adcreatives")
    rows = listing.json()["data"]
    match = [row for row in rows if row["id"] == creative_id][0]
    assert match["object_story_spec"]["page_id"] == "P1"
    assert match["name"] == "CR1"


@pytest.mark.asyncio
async def test_create_adcreative_missing_name_returns_meta_error(client):
    response = await client.post("/act_X/adcreatives", data={"object_story_spec": "{}"})
    assert response.status_code == 400
    assert "error" in response.json()
