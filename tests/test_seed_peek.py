from __future__ import annotations

import json

import pytest

from dtu.routes import seed_peek as seed_peek_module


@pytest.fixture
def seed_file(tmp_path, monkeypatch):
    path = tmp_path / "seed_ads.json"
    path.write_text(
        json.dumps(
            [
                {
                    "page_name": "A",
                    "body_text": "x",
                    "hook_category": "transformation",
                    "image_path": "i1.jpg",
                    "approx_ctr": 2.4,
                    "approx_roas": 3.1,
                },
                {
                    "page_name": "B",
                    "body_text": "y",
                    "hook_category": "FOMO",
                    "image_path": "i2.jpg",
                    "approx_ctr": 1.5,
                    "approx_roas": 2.0,
                },
                {
                    "page_name": "C",
                    "body_text": "z",
                    "hook_category": "transformation",
                    "image_path": "i3.jpg",
                    "approx_ctr": 2.0,
                    "approx_roas": 2.5,
                },
            ]
        )
    )
    monkeypatch.setattr(seed_peek_module, "DEFAULT_SEED_PATH", str(path))
    yield


@pytest.mark.asyncio
async def test_seed_peek_returns_count(client, seed_file):
    response = await client.get("/seed/peek?n=2")
    assert response.status_code == 200
    body = response.json()
    assert "data" in body
    assert len(body["data"]) == 2
    keys = set(body["data"][0].keys())
    assert {
        "page_name",
        "body_text",
        "hook_category",
        "image_path",
        "approx_ctr",
        "approx_roas",
    }.issubset(keys)


@pytest.mark.asyncio
async def test_seed_peek_filters_by_hook(client, seed_file):
    response = await client.get("/seed/peek?n=5&hook=transformation")
    rows = response.json()["data"]
    assert all(row["hook_category"] == "transformation" for row in rows)


@pytest.mark.asyncio
async def test_seed_peek_missing_file_returns_empty(client, tmp_path, monkeypatch):
    monkeypatch.setattr(seed_peek_module, "DEFAULT_SEED_PATH", str(tmp_path / "missing.json"))
    response = await client.get("/seed/peek")
    assert response.status_code == 200
    assert response.json() == {"data": []}
