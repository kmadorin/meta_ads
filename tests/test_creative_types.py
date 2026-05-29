from __future__ import annotations

import dataclasses

from creative_crew.types import Creative


def test_creative_has_exact_contract_fields():
    names = {f.name for f in dataclasses.fields(Creative)}
    assert names == {
        "creative_id", "hook", "primary_text", "headline", "cta",
        "image_url", "persona", "value_driver", "qa_score",
        "approved", "reject_reason", "cost_usdc",
    }


def test_creative_constructs_and_defaults():
    c = Creative(
        creative_id="cr_1", hook="Don't spill my secret…",
        primary_text="Story body.", headline="Glow up your evenings",
        cta="Shop Now", image_url="http://localhost:8001/img/stub.png",
        persona="busy professional", value_driver="Outcome",
        qa_score=8.5, approved=True, reject_reason=None, cost_usdc=0.039,
    )
    assert c.approved is True
    assert c.reject_reason is None
    assert len(c.headline) <= 40
