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


import statistics


async def test_destinies_yield_distinct_decision_signals(client) -> None:
    # WINNER -> SCALE signal (high ROAS), LOSER -> KILL signal (low hook/hold).
    await _insert_ad("ad_winner")
    await _insert_ad("ad_loser")
    await client.post(
        "/sim/destiny_schedule",
        json=[{"ad_id": "ad_winner", "destiny": "WINNER"},
              {"ad_id": "ad_loser", "destiny": "LOSER"}],
    )

    from dtu.insights_sampler import sample_insights

    seeds = [{"id": "s", "body_text": "candle cozy", "approx_ctr": 2.0, "approx_roas": 3.0}]
    with db() as conn:
        rows = {
            r["id"]: dict(r)
            for r in conn.execute(
                "SELECT id, lifecycle_state, destiny FROM ads WHERE id IN ('ad_winner','ad_loser')"
            ).fetchall()
        }
        for r in rows.values():
            r["body_text"] = "candle cozy"
            r["image_url"] = "img.jpg"

    win_roas = statistics.mean(
        float(sample_insights(rows["ad_winner"], sim_day=2, seeds=seeds)["purchase_roas"][0]["value"])
        for _ in range(40)
    )
    lose_hook = statistics.mean(
        sample_insights(rows["ad_loser"], sim_day=2, seeds=seeds)["hook_rate"] for _ in range(40)
    )
    win_hook = statistics.mean(
        sample_insights(rows["ad_winner"], sim_day=2, seeds=seeds)["hook_rate"] for _ in range(40)
    )

    assert win_roas > 1.5            # SCALE-worthy
    assert lose_hook < 0.3           # KILL-worthy
    assert win_hook > lose_hook
