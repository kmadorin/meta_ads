from __future__ import annotations

from dtu.db import db


async def test_get_ad_insights_returns_meta_shape(client) -> None:
    with db() as conn:
        conn.execute(
            "INSERT INTO adcreatives("
            "id, account_id, name, object_story_spec_json, body_text, image_url, created_at"
            ") VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("cr1", "act_X", "c", "{}", "candle cozy", "img.jpg", "2026-05-15T00:00:00+00:00"),
        )
        conn.execute(
            "INSERT INTO ads("
            "id, account_id, name, adset_id, creative_id, status, review_status, "
            "lifecycle_state, state_entered_at, fingerprint, created_at"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "120200000000020",
                "act_X",
                "a",
                "as1",
                "cr1",
                "ACTIVE",
                "APPROVED",
                "STEADY",
                "2026-05-15T00:00:00+00:00",
                "fp",
                "2026-05-15T00:00:00+00:00",
            ),
        )

    response = await client.get("/120200000000020/insights?date_preset=last_7d")

    assert response.status_code == 200
    body = response.json()
    assert "data" in body and len(body["data"]) == 1
    row = body["data"][0]
    assert row["ad_id"] == "120200000000020"
    assert isinstance(row["impressions"], str)
    assert isinstance(row["conversions"], list)
    assert "paging" in body


async def test_account_insights_lists_all_ads(client) -> None:
    with db() as conn:
        conn.execute(
            "INSERT INTO adcreatives("
            "id, account_id, name, object_story_spec_json, body_text, image_url, created_at"
            ") VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("cr1", "act_X", "c", "{}", "candle cozy", "img.jpg", "2026-05-15T00:00:00+00:00"),
        )
        for suffix in ("21", "22"):
            conn.execute(
                "INSERT INTO ads("
                "id, account_id, name, adset_id, creative_id, status, review_status, "
                "lifecycle_state, state_entered_at, fingerprint, created_at"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    f"1202000000000{suffix}",
                    "act_X",
                    "a",
                    "as1",
                    "cr1",
                    "ACTIVE",
                    "APPROVED",
                    "STEADY",
                    "2026-05-15T00:00:00+00:00",
                    "fp",
                    "2026-05-15T00:00:00+00:00",
                ),
            )

    response = await client.get("/act_X/insights?level=ad&date_preset=last_7d")

    assert response.status_code == 200
    ids = {row["ad_id"] for row in response.json()["data"]}
    assert ids == {"120200000000021", "120200000000022"}


async def test_insights_cached_within_60_sim_sec(client) -> None:
    with db() as conn:
        conn.execute(
            "INSERT INTO adcreatives("
            "id, account_id, name, object_story_spec_json, body_text, image_url, created_at"
            ") VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("cr1", "act_X", "c", "{}", "candle cozy", "img.jpg", "2026-05-15T00:00:00+00:00"),
        )
        conn.execute(
            "INSERT INTO ads("
            "id, account_id, name, adset_id, creative_id, status, review_status, "
            "lifecycle_state, state_entered_at, fingerprint, created_at"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "120200000000030",
                "act_X",
                "a",
                "as1",
                "cr1",
                "ACTIVE",
                "APPROVED",
                "STEADY",
                "2026-05-15T00:00:00+00:00",
                "fp",
                "2026-05-15T00:00:00+00:00",
            ),
        )

    first = (await client.get("/120200000000030/insights")).json()["data"][0]
    second = (await client.get("/120200000000030/insights")).json()["data"][0]
    assert first == second
