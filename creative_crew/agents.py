"""Strategist + Editor sub-agents.

Each role is a Claude Agent SDK query() call whose system prompt is its skill
file (creative_crew/skills/<role>.md) and whose output is JSON parsed here.
`_query_json` is the single LLM seam; tests monkeypatch it for determinism.
"""
from __future__ import annotations

import json
from pathlib import Path

SKILLS_DIR = Path(__file__).parent / "skills"

CHECKLIST_DIMS = (
    "attention-grabbing hook",
    "high-quality visuals",
    "authenticity/relatability",
    "product visible first 2s",
    "clear problem-solution",
    "demonstration/proof",
    "fast pacing",
    "social proof",
    "subtle feature highlights",
    "emotional appeal",
    "strong CTA",
    "humor/surprise/out-of-box",
)

# Approve iff aggregate clears the bar AND no single dimension is critically weak.
GATE_AGGREGATE = 6.0
GATE_MIN_DIM = 4.0


def _load_skill(role: str) -> str:
    return (SKILLS_DIR / f"ads-{role}.md").read_text(encoding="utf-8")


def weakest_dimensions(scores: dict, n: int = 2) -> list[str]:
    ranked = sorted(scores.items(), key=lambda kv: kv[1])
    return [dim for dim, _ in ranked[:n]]


def editor_gate(scores: dict) -> tuple[float, bool, str | None]:
    """Return (aggregate_qa_score, approved, reject_reason)."""
    vals = [scores[d] for d in CHECKLIST_DIMS]
    qa = round(sum(vals) / len(vals), 2)
    weak = [d for d in CHECKLIST_DIMS if scores[d] < GATE_MIN_DIM]
    approved = qa >= GATE_AGGREGATE and not weak
    if approved:
        return qa, True, None
    named = weak or weakest_dimensions(scores, n=2)
    reason = "Weak on: " + ", ".join(named)
    return qa, False, reason


async def _query_once(role: str, prompt: str) -> str:
    """One Claude Agent SDK query() returning concatenated assistant text.
    Tools are disabled so the role stays a pure JSON generator (no scraping /
    permission detours that burn turns and never emit the object)."""
    from claude_agent_sdk import AssistantMessage, ClaudeAgentOptions, TextBlock, query  # lazy import

    system = _load_skill(role)
    options = ClaudeAgentOptions(system_prompt=system, max_turns=5, allowed_tools=[])
    chunks: list[str] = []
    async for message in query(prompt=prompt, options=options):
        if isinstance(message, AssistantMessage):
            for block in message.content:
                if isinstance(block, TextBlock):
                    chunks.append(block.text)
    return "".join(chunks).strip()


async def _query_json(role: str, prompt: str) -> dict:
    """Run the role query and parse the JSON object it returns. Strips markdown
    fences, tolerates literal control chars (strict=False), and retries once on
    a parse failure (the model usually emits valid JSON on the second pass).
    Single LLM seam (monkeypatched in tests)."""
    strict_hint = "\n\nOutput ONLY the raw JSON object. No markdown fences, no prose."
    last_err: Exception | None = None
    for attempt in range(2):
        raw = await _query_once(role, prompt if attempt == 0 else prompt + strict_hint)
        start, end = raw.find("{"), raw.rfind("}")
        if start == -1 or end == -1:
            last_err = ValueError(f"no JSON object in {role} output: {raw[:200]!r}")
            continue
        try:
            return json.loads(raw[start : end + 1], strict=False)
        except json.JSONDecodeError as exc:
            last_err = exc
    raise last_err  # type: ignore[misc]


async def run_strategist(brand: dict, hook: str | None, derivative_of: str | None, fix_hint: str | None) -> dict:
    """Return {persona, value_driver, hook, primary_text, headline, cta, image_prompt}."""
    payload = {
        "brand": brand,
        "reuse_hook": hook,
        "derivative_of": derivative_of,
        "fix_hint": fix_hint,
        "value_driver_options": ["Pain/Fear", "Identity", "Outcome", "Occasion/Angle"],
    }
    prompt = (
        "Produce ONE ad concept as a JSON object with keys: persona, value_driver, "
        "hook, primary_text, headline, cta, image_prompt. headline<=40 chars. "
        "If fix_hint is set, the image_prompt MUST change to address it.\n"
        + json.dumps(payload)
    )
    return await _query_json("strategist", prompt)


async def run_editor(concept: dict, image_url: str) -> dict:
    """Return {scores: {dim: 0..10}, compliance_ok: bool, notes: str}."""
    prompt = (
        "Score this creative on the 12 hallmarks (0-10 each) and check FTC/audio/voice "
        "compliance. Return JSON {scores:{<dim>:n,...}, compliance_ok:bool, notes:str}. "
        "Dimensions: " + ", ".join(CHECKLIST_DIMS) + "\n"
        + json.dumps({"concept": concept, "image_url": image_url})
    )
    return await _query_json("editor", prompt)
