"""generate_creative — Strategist -> Creator -> Editor (shared-contracts §6)."""
from __future__ import annotations

import uuid

from creative_crew import agents, proxy
from creative_crew.types import Creative


async def generate_creative(
    brand: dict,
    hook: str | None = None,
    derivative_of: str | None = None,
    fix_hint: str | None = None,
) -> Creative:
    # 1. Strategist: persona x value-driver, hook, copy, opening-visual prompt.
    concept = await agents.run_strategist(brand, hook, derivative_of, fix_hint)

    # 2. Creator: pay-per-image (x402 via pay MCP curl; stubbed in P3).
    image = await proxy.generate_image(concept["image_prompt"])
    image_url = image["url"]
    cost_usdc = float(image.get("cost_usdc", 0.0))

    # 3. Editor: 12-point QA gate + compliance.
    verdict = await agents.run_editor(concept, image_url)
    scores = verdict["scores"]
    # Always aggregate qa over CHECKLIST_DIMS (single source of truth); a
    # compliance failure then forces a reject regardless of the aggregate.
    qa, approved, reject_reason = agents.editor_gate(scores)
    if not verdict.get("compliance_ok", True):
        approved = False
        reject_reason = "Compliance: " + verdict.get("notes", "FTC/audio/voice violation")

    return Creative(
        creative_id=derivative_of and f"cr_{uuid.uuid4().hex[:8]}_d" or f"cr_{uuid.uuid4().hex[:8]}",
        hook=concept["hook"],
        primary_text=concept["primary_text"],
        headline=concept["headline"][:40],
        cta=concept["cta"],
        image_url=image_url,
        persona=concept["persona"],
        value_driver=concept["value_driver"],
        qa_score=qa,
        approved=approved,
        reject_reason=reject_reason,
        cost_usdc=cost_usdc,
    )
