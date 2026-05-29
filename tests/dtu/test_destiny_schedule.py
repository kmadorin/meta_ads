from __future__ import annotations

from dtu.db import db


async def _insert_ad(ad_id: str) -> None:
    with db() as conn:
        conn.execute(
            "INSERT INTO ads(id, account_id, name, adset_id, creative_id, status, "
            "review_status, lifecycle_state, state_entered_at, fingerprint, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (ad_id, "act_X", "a", "as1", "cr1", "PAUSED", "PENDING_REVIEW",
             "PENDING_REVIEW", "2026-05-15T00:00:00+00:00", "fp", "2026-05-15T00:00:00+00:00"),
        )


async def test_destiny_schedule_sets_column(client) -> None:
    await _insert_ad("ad_win")
    await _insert_ad("ad_lose")

    resp = await client.post(
        "/sim/destiny_schedule",
        json=[{"ad_id": "ad_win", "destiny": "WINNER"}, {"ad_id": "ad_lose", "destiny": "LOSER"}],
    )

    assert resp.status_code == 200
    assert resp.json()["updated"] == 2
    with db() as conn:
        rows = {r["id"]: r["destiny"] for r in conn.execute("SELECT id, destiny FROM ads").fetchall()}
    assert rows["ad_win"] == "WINNER"
    assert rows["ad_lose"] == "LOSER"


async def test_destiny_schedule_rejects_unknown_destiny(client) -> None:
    await _insert_ad("ad_x")
    resp = await client.post("/sim/destiny_schedule", json=[{"ad_id": "ad_x", "destiny": "NOPE"}])
    assert resp.status_code == 400


async def test_destiny_schedule_skips_unknown_ad(client) -> None:
    resp = await client.post("/sim/destiny_schedule", json=[{"ad_id": "ghost", "destiny": "WINNER"}])
    assert resp.status_code == 200
    assert resp.json()["updated"] == 0
