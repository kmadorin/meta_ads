from __future__ import annotations

import random

from dtu.review_feedback import REASONS, maybe_reject


def test_rejection_rate_about_20_percent() -> None:
    rng = random.Random(42)
    rejects = sum(1 for _ in range(2000) if maybe_reject("id", rng=rng) is not None)
    assert 350 <= rejects <= 450


def test_rejection_returns_known_reason() -> None:
    rng = random.Random(0)
    for _ in range(500):
        result = maybe_reject("x", rng=rng)
        assert result is None or result in REASONS
