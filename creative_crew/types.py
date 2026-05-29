from __future__ import annotations

from dataclasses import dataclass

VALUE_DRIVERS = ("Pain/Fear", "Identity", "Outcome", "Occasion/Angle")


@dataclass
class Creative:
    creative_id: str
    hook: str
    primary_text: str
    headline: str
    cta: str
    image_url: str
    persona: str
    value_driver: str
    qa_score: float
    approved: bool
    reject_reason: str | None
    cost_usdc: float
