from __future__ import annotations

from dtu.db import db


def _snap(ad_id: str, roas: float) -> None:
    with db() as conn:
        conn.execute(
            "INSERT INTO insights_snapshots(ad_id, sim_day, impressions, clicks, ctr, cpm, "
            "spend_cents, conversions, purchase_roas, hook_rate, hold_rate, captured_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (ad_id, 1, 100, 5, 5.0, 8.0, 50, 1, roas, 0.5, 0.5, "2026-05-15T00:00:00+00:00"),
        )


async def test_top_ad_returns_highest_roas(client) -> None:
    _snap("ad_low", 1.2)
    _snap("ad_high", 4.5)
    _snap("ad_mid", 2.0)

    resp = await client.get("/top_ad")
    assert resp.status_code == 200
    assert resp.json() == {"ad_id": "ad_high"}


async def test_top_ad_null_when_empty(client) -> None:
    resp = await client.get("/top_ad")
    assert resp.status_code == 200
    assert resp.json() == {"ad_id": None}
