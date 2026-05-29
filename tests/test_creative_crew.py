from __future__ import annotations

import pytest

from creative_crew import generate_creative
from creative_crew.types import Creative
from creative_crew import agents, proxy


BRAND = {
    "name": "Apitherapy", "voice": "warm, natural, no clichés",
    "products": ["Linden Honey 500g"], "audience": "home-cooking enthusiasts",
}


def _strategist_stub(fix_hint=None):
    async def _run(brand, hook, derivative_of, fix):
        prompt = "warm kitchen honey jar in morning light"
        if fix:
            prompt = f"{prompt} | FIX: {fix} (more whitespace, less text overlay)"
        return {
            "persona": "home cook", "value_driver": "Outcome",
            "hook": hook or "Don't spill my secret…",
            "primary_text": "She drizzles it over fresh bread every morning.",
            "headline": "Taste the linden bloom", "cta": "Shop Now",
            "image_prompt": prompt,
        }
    return _run


def _editor_stub(approve: bool):
    async def _run(concept, image_url):
        val = 9.0 if approve else 2.0
        return {"scores": {d: val for d in agents.CHECKLIST_DIMS}, "compliance_ok": True, "notes": ""}
    return _run


@pytest.fixture
def wire(monkeypatch):
    captured = {"prompts": []}

    async def fake_image(prompt, account="shopify_owner"):
        captured["prompts"].append(prompt)
        return {"url": "http://localhost:8001/img/stub.png", "cache_hit": False, "cost_usdc": 0.039}

    monkeypatch.setattr(proxy, "generate_image", fake_image)
    return captured


@pytest.mark.asyncio
async def test_returns_valid_approved_creative(wire, monkeypatch):
    monkeypatch.setattr(agents, "run_strategist", _strategist_stub())
    monkeypatch.setattr(agents, "run_editor", _editor_stub(approve=True))
    c = await generate_creative(BRAND)
    assert isinstance(c, Creative)
    assert c.approved is True
    assert c.reject_reason is None
    assert c.value_driver in ("Pain/Fear", "Identity", "Outcome", "Occasion/Angle")
    assert len(c.headline) <= 40
    assert c.image_url == "http://localhost:8001/img/stub.png"
    assert c.cost_usdc == 0.039
    assert c.qa_score >= 6.0


@pytest.mark.asyncio
async def test_editor_reject_sets_reason(wire, monkeypatch):
    monkeypatch.setattr(agents, "run_strategist", _strategist_stub())
    monkeypatch.setattr(agents, "run_editor", _editor_stub(approve=False))
    c = await generate_creative(BRAND)
    assert c.approved is False
    assert c.reject_reason and "Weak on" in c.reject_reason


@pytest.mark.asyncio
async def test_fix_hint_changes_image_prompt(wire, monkeypatch):
    monkeypatch.setattr(agents, "run_strategist", _strategist_stub())
    monkeypatch.setattr(agents, "run_editor", _editor_stub(approve=True))
    await generate_creative(BRAND)
    base_prompt = wire["prompts"][-1]
    await generate_creative(BRAND, fix_hint="text_overlay_too_high")
    fixed_prompt = wire["prompts"][-1]
    assert fixed_prompt != base_prompt
    assert "text_overlay_too_high" in fixed_prompt


@pytest.mark.asyncio
async def test_cost_zero_when_creator_short_circuited(monkeypatch):
    monkeypatch.setattr(agents, "run_strategist", _strategist_stub())
    monkeypatch.setattr(agents, "run_editor", _editor_stub(approve=True))

    async def no_image(prompt, account="shopify_owner"):
        return {"url": "http://localhost:8001/img/cached.png", "cache_hit": True, "cost_usdc": 0.0}

    monkeypatch.setattr(proxy, "generate_image", no_image)
    c = await generate_creative(BRAND)
    assert c.cost_usdc == 0.0
