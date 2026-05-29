from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

DecisionKind = Literal["KILL", "SCALE", "ROTATE", "REGEN", "HOLD"]

# Thresholds (master §3.3)
LEARNING_WINDOW_DAYS = 2
KILL_HOOK_RATE = 0.25
KILL_HOLD_RATE = 0.15
ROTATE_HOLD_DECAY = 0.10
SCALE_ROAS = 2.0
SCALE_HOLD_RATE = 0.30


@dataclass(frozen=True)
class AdSnapshot:
    ad_id: str
    adset_id: str
    sku: str
    lifecycle_state: str
    review_feedback: str | None
    sim_days_since_creation: int


@dataclass(frozen=True)
class Insights:
    hook_rate: float
    hold_rate: float
    roas: float
    hold_rate_24h_decay: float = 0.0


@dataclass(frozen=True)
class Order:
    order_id: str
    ad_id: str
    tx_sig: str
    amount_usdc: float


@dataclass(frozen=True)
class Decision:
    kind: DecisionKind
    target_id: str
    reasoning: str
    fix_hint: str | None = None
    extra: dict = field(default_factory=dict)


def apply_policy(ad: AdSnapshot, insights: Insights, orders: list[Order]) -> Decision:
    """Pure decision function. No I/O. Priority: REGEN→KILL→ROTATE→SCALE→HOLD."""
    if ad.lifecycle_state == "REJECTED" and ad.review_feedback:
        return Decision(
            "REGEN", ad.ad_id,
            f"rejected ({ad.review_feedback}); regenerate with fix hint",
            fix_hint=ad.review_feedback,
        )

    past_window = ad.sim_days_since_creation >= LEARNING_WINDOW_DAYS
    if past_window and (
        insights.hook_rate < KILL_HOOK_RATE or insights.hold_rate < KILL_HOLD_RATE
    ):
        return Decision(
            "KILL", ad.ad_id,
            f"hook_rate {insights.hook_rate:.2f} / hold_rate {insights.hold_rate:.2f} "
            f"below kill thresholds after {ad.sim_days_since_creation} sim-days LEARNING",
        )

    if ad.lifecycle_state == "FATIGUING" or insights.hold_rate_24h_decay >= ROTATE_HOLD_DECAY:
        return Decision(
            "ROTATE", ad.ad_id,
            f"FATIGUING / hold_rate 24h decay {insights.hold_rate_24h_decay:.2f}; rotate derivative",
        )

    if (
        ad.lifecycle_state == "STEADY"
        and insights.roas > SCALE_ROAS
        and insights.hold_rate >= SCALE_HOLD_RATE
    ):
        return Decision(
            "SCALE", ad.ad_id,
            f"ROAS {insights.roas:.2f} > {SCALE_ROAS} and hold_rate {insights.hold_rate:.2f} "
            f">= {SCALE_HOLD_RATE} on STEADY ad; x2 budget",
        )

    return Decision("HOLD", ad.ad_id, "metrics within bands; hold")
