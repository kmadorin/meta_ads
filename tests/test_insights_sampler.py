from __future__ import annotations

from dtu.insights_sampler import fingerprint, nearest_seed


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
