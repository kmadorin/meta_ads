from __future__ import annotations

import json

import pytest


@pytest.mark.asyncio
async def test_get_sim_time(client):
    response = await client.get("/sim/time")
    assert response.status_code == 200
    body = response.json()
    assert "now" in body
    assert "sim_day" in body
    assert body["multiplier"] == 4800


@pytest.mark.asyncio
async def test_post_sim_clock_sets_multiplier(client):
    response = await client.post("/sim/clock", json={"multiplier": 9600})
    assert response.status_code == 200
    assert response.json() == {"multiplier": 9600}

    second_response = await client.get("/sim/time")
    assert second_response.json()["multiplier"] == 9600


@pytest.mark.asyncio
async def test_post_sim_seed_loads_empty_file(client, tmp_path):
    seed_path = tmp_path / "seed.json"
    seed_path.write_text(json.dumps([]))

    response = await client.post("/sim/seed", json={"path": str(seed_path)})
    assert response.status_code == 200
    assert response.json() == {"loaded": 0}


@pytest.mark.asyncio
async def test_post_sim_seed_counts_entries(client, tmp_path):
    seed_path = tmp_path / "seed.json"
    seed_path.write_text(json.dumps([{"id": "a"}, {"id": "b"}, {"id": "c"}]))

    response = await client.post("/sim/seed", json={"path": str(seed_path)})
    assert response.status_code == 200
    assert response.json() == {"loaded": 3}


@pytest.mark.asyncio
async def test_post_sim_tick(client):
    response = await client.post("/sim/tick", json={"sim_days": 2})
    assert response.status_code == 200
    assert response.json()["advanced_sim_days"] == 2
