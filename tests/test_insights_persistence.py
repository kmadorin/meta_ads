from __future__ import annotations

from dtu.db import db


async def _insert_ad(ad_id: str, destiny: str | None = None) -> None:
    with db() as conn:
        conn.execute(
            "INSERT INTO adcreatives(id, account_id, name, object_story_spec_json, "
            "body_text, image_url, created_at) VALUES (?,?,?,?,?,?,?)",
            ("cr1", "act_X", "c", "{}", "candle cozy", "img.jpg", "2026-05-15T00:00:00+00:00"),
        )
        conn.execute(
            "INSERT INTO ads(id, account_id, name, adset_id, creative_id, status, "
            "review_status, lifecycle_state, state_entered_at, fingerprint, destiny, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (ad_id, "act_X", "a", "as1", "cr1", "ACTIVE", "APPROVED", "STEADY",
             "2026-05-15T00:00:00+00:00", "fp", destiny, "2026-05-15T00:00:00+00:00"),
        )


async def test_insights_poll_persists_snapshot(client) -> None:
    await _insert_ad("120200000000040")

    resp = await client.get("/120200000000040/insights")
    assert resp.status_code == 200
    row = resp.json()["data"][0]
    assert 0.0 <= row["hook_rate"] <= 1.0
    assert 0.0 <= row["hold_rate"] <= 1.0

    with db() as conn:
        snaps = conn.execute(
            "SELECT ad_id, hook_rate, hold_rate, purchase_roas FROM insights_snapshots WHERE ad_id=?",
            ("120200000000040",),
        ).fetchall()

    assert len(snaps) == 1
    assert snaps[0]["hook_rate"] is not None
    assert snaps[0]["hold_rate"] is not None


async def test_insights_poll_dedups_snapshot_per_bucket(client, monkeypatch) -> None:
    # AC2: a second poll within the same 60-sim-sec bucket reuses the cached
    # sample and writes at most one snapshot per bucket (no duplicate spam).
    # The sim clock runs at 4800x, so a real-time bucket is ~12ms wide; pin the
    # bucket so two sequential polls land in the same bucket deterministically.
    from dtu.routes import insights as insights_route

    monkeypatch.setattr(insights_route, "_bucket", lambda: 999999)
    insights_route._CACHE.clear()
    await _insert_ad("120200000000041")

    await client.get("/120200000000041/insights")
    await client.get("/120200000000041/insights")

    with db() as conn:
        count = conn.execute(
            "SELECT COUNT(*) AS n FROM insights_snapshots WHERE ad_id=?",
            ("120200000000041",),
        ).fetchone()["n"]

    assert count == 1
