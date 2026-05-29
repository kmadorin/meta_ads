from __future__ import annotations

import random

REASONS = (
    "text_overlay_too_high",
    "low_quality_image",
    "prohibited_claim",
)


def maybe_reject(
    ad_id: str,
    rng: random.Random | None = None,
    destiny: str | None = None,
) -> str | None:
    if destiny == "REJECT":
        return "prohibited_claim"
    chooser = rng or random.Random(ad_id)
    if chooser.random() < 0.2:
        return chooser.choice(REASONS)
    return None
