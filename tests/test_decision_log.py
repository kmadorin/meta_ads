from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_decision_writes_row(client):
    response = await client.post(
        "/decision",
        json={
            "action": "kill_ad",
            "target_id": "120211111111111",
            "reasoning": "low CTR",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body["id"], int)
    assert body["id"] >= 1


@pytest.mark.asyncio
async def test_decision_missing_fields_returns_meta_error(client):
    response = await client.post("/decision", json={"action": "kill_ad"})
    assert response.status_code == 400
    assert "error" in response.json()
