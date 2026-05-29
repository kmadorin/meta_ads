from __future__ import annotations

import pytest

from agent_sdk.policy import AdSnapshot, Insights, apply_policy


def _ad(state="STEADY", days=3, feedback=None):
    return AdSnapshot(
        ad_id="ad_1",
        adset_id="adset_1",
        sku="linden-500",
        lifecycle_state=state,
        review_feedback=feedback,
        sim_days_since_creation=days,
    )


def _ins(hook=0.40, hold=0.35, roas=2.5, decay=0.0):
    return Insights(hook_rate=hook, hold_rate=hold, roas=roas, hold_rate_24h_decay=decay)


@pytest.mark.parametrize(
    "ad, ins, expected",
    [
        # REGEN — rejected with feedback (highest priority, even if metrics great)
        (_ad(state="REJECTED", feedback="text_overlay_too_high"), _ins(), "REGEN"),
        # KILL — past learning window, low hook rate
        (_ad(state="LEARNING", days=2), _ins(hook=0.18), "KILL"),
        # KILL — past learning window, low hold rate
        (_ad(state="LEARNING", days=2), _ins(hold=0.10), "KILL"),
        # ROTATE — fatiguing lifecycle
        (_ad(state="FATIGUING"), _ins(), "ROTATE"),
        # ROTATE — hold-rate 24h decay
        (_ad(state="STEADY"), _ins(decay=0.12), "ROTATE"),
        # SCALE — steady, high roas, healthy hold
        (_ad(state="STEADY"), _ins(roas=2.5, hold=0.35), "SCALE"),
        # HOLD — still learning before the 2-day window
        (_ad(state="LEARNING", days=1), _ins(hook=0.10), "HOLD"),
        # HOLD — steady but roas just under threshold
        (_ad(state="STEADY"), _ins(roas=1.9, hold=0.35), "HOLD"),
    ],
)
def test_apply_policy_table(ad, ins, expected):
    decision = apply_policy(ad, ins, orders=[])
    assert decision.kind == expected
    assert decision.target_id == ad.ad_id
    assert decision.reasoning  # non-empty, cites the numbers
