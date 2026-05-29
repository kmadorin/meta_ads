from __future__ import annotations

from creative_crew.agents import CHECKLIST_DIMS, editor_gate, weakest_dimensions


def _scores(value: float) -> dict:
    return {dim: value for dim in CHECKLIST_DIMS}


def test_checklist_has_twelve_dims():
    assert len(CHECKLIST_DIMS) == 12


def test_high_scores_pass_gate():
    qa, approved, reason = editor_gate(_scores(9.0))
    assert approved is True
    assert reason is None
    assert qa == 9.0


def test_low_scores_fail_with_reason_naming_weakest():
    scores = _scores(8.0)
    scores["attention-grabbing hook"] = 2.0
    scores["strong CTA"] = 3.0
    qa, approved, reason = editor_gate(scores)
    assert approved is False
    assert reason is not None
    assert "attention-grabbing hook" in reason
    assert "strong CTA" in reason


def test_weakest_dimensions_orders_by_score():
    scores = _scores(7.0)
    scores["humor/surprise/out-of-box"] = 1.0
    scores["social proof"] = 2.0
    assert weakest_dimensions(scores, n=2) == ["humor/surprise/out-of-box", "social proof"]
