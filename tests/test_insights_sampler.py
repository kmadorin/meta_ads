from __future__ import annotations

import statistics

from dtu.insights_sampler import fingerprint, nearest_seed, sample_insights


def test_fingerprint_is_stable_and_distinct() -> None:
    a = fingerprint("Stop apologizing for your living room.", "img1.jpg")
    b = fingerprint("Stop apologizing for your living room.", "img1.jpg")
    c = fingerprint("Totally different copy here.", "img1.jpg")

    assert a == b
    assert a != c


def test_nearest_seed_returns_closest_by_token_overlap() -> None:
    seeds = [
        {
            "id": "seed_001",
            "body_text": "Stop apologizing for your living room.",
            "approx_ctr": 2.4,
            "approx_roas": 3.1,
        },
        {
            "id": "seed_002",
            "body_text": "Burn brighter with our candles.",
            "approx_ctr": 1.8,
            "approx_roas": 2.2,
        },
    ]

    hit = nearest_seed("Stop apologizing for your living room. now", seeds)
    assert hit["id"] == "seed_001"


def test_sample_insights_shape_and_ctr_band() -> None:
    seeds = [{"id": "s", "body_text": "candle warm cozy", "approx_ctr": 2.0, "approx_roas": 3.0}]
    ad_row = {
        "id": "120200000000010",
        "body_text": "candle warm cozy evening",
        "image_url": "img.jpg",
        "lifecycle_state": "STEADY",
    }

    samples = [sample_insights(ad_row, sim_day=2, seeds=seeds) for _ in range(50)]
    ctrs = [float(sample["ctr"]) for sample in samples]
    mean_ctr = statistics.mean(ctrs)

    assert 1.0 <= mean_ctr <= 3.0
    assert samples[0]["ad_id"] == "120200000000010"
    assert isinstance(samples[0]["impressions"], str)
    assert isinstance(samples[0]["clicks"], str)
    assert isinstance(samples[0]["conversions"], list)
    assert isinstance(samples[0]["purchase_roas"], list)


def test_sample_insights_emits_hook_and_hold_rate() -> None:
    seeds = [{"id": "s", "body_text": "candle warm cozy", "approx_ctr": 2.0, "approx_roas": 3.0}]
    ad_row = {
        "id": "120200000000010",
        "body_text": "candle warm cozy evening",
        "image_url": "img.jpg",
        "lifecycle_state": "STEADY",
    }

    sample = sample_insights(ad_row, sim_day=2, seeds=seeds)

    assert 0.0 <= sample["hook_rate"] <= 1.0
    assert 0.0 <= sample["hold_rate"] <= 1.0


def test_destiny_biases_winner_above_loser() -> None:
    seeds = [{"id": "s", "body_text": "candle warm cozy", "approx_ctr": 2.0, "approx_roas": 3.0}]
    base = {"body_text": "candle warm cozy evening", "image_url": "img.jpg", "lifecycle_state": "STEADY"}

    winner = {**base, "id": "win", "destiny": "WINNER"}
    loser = {**base, "id": "lose", "destiny": "LOSER"}

    win_hook = [sample_insights(winner, sim_day=2, seeds=seeds)["hook_rate"] for _ in range(40)]
    lose_hook = [sample_insights(loser, sim_day=2, seeds=seeds)["hook_rate"] for _ in range(40)]
    win_roas = [float(sample_insights(winner, sim_day=2, seeds=seeds)["purchase_roas"][0]["value"]) for _ in range(40)]
    lose_roas = [float(sample_insights(loser, sim_day=2, seeds=seeds)["purchase_roas"][0]["value"]) for _ in range(40)]

    assert statistics.mean(win_hook) > statistics.mean(lose_hook) + 0.3
    assert statistics.mean(win_roas) > statistics.mean(lose_roas)
