# Phase P3 — Creative Crew + Skills — Spec

**Date:** 2026-05-29
**Phase:** P3 (parallel group A, after P0 merged)
**Worktree:** `feat/p3-creative-crew`
**Master design:** `2026-05-29-creative-roulette-cleaned-design.md` §3.2
**Owns contract:** `2026-05-29-shared-contracts.md` **§6** (Creative crew). Consumes **§2** (inference_proxy — STUBBED until P5).

---

## 1. Goal

Build the `creative_crew/` Python package: a three-agent creative pipeline
(**Strategist → Creator → Editor**) that produces one QA-gated ad creative per
call. Each agent is a Claude Agent SDK sub-agent (`query()`) loading a skill
markdown playbook packed from analyzed top-creator videos. The package exposes
exactly one async entrypoint that the P5 outer loop calls. This phase delivers
the crew + the three skill files; the **regenerate loop is P5** and the **real
inference_proxy wiring is P5** (P3 builds against a stub).

---

## 2. Scope (in)

- `creative_crew/` package with the exact §6 entrypoint:

  ```python
  async def generate_creative(
      brand: dict,                       # name, voice, products, audience
      hook: str | None = None,           # reuse a specific hook (rotation)
      derivative_of: str | None = None,  # creative_id this derives from
      fix_hint: str | None = None,       # Meta/Editor reject feedback to address on regen
  ) -> Creative
  ```

- `Creative` dataclass with the exact §6 shape (see §4).
- Strategist sub-agent: persona × value-driver → curiosity-gap hook →
  Hook→Story→CTA copy → distinct opening-visual image prompt.
- Creator sub-agent: calls inference_proxy `POST /v1/images/generate` via the
  pay MCP `curl` tool (x402); returns `image_url` + `cost_usdc`. STUBBED in
  tests and standalone dev.
- Editor sub-agent: scores the 12-point checklist (0–10 each); sets
  `approved` (gate) and `reject_reason` on fail; FTC compliance check.
- Three skill files (full content deliverables):
  `creative_crew/skills/ads-strategist.md`, `ads-creator.md`, `ads-editor.md`.
- `fix_hint` propagation: when set, it steers the Strategist (and through it
  the Creator prompt) to address a Meta `review_feedback` or Editor reject.
- Cost accounting: `cost_usdc` on the returned Creative reflects the image
  call cost ($0.039 per generate; $0 if Creator is short-circuited before a
  paid call).
- Deterministic tests that mock the LLM (`query()`) and the inference_proxy /
  pay `curl` call.

## 3. Inputs

| Input | Source | Shape |
|---|---|---|
| `brand` | P5 outer loop (reads store) | `{name, voice, products: [...], audience}` (subset of `agent/brief.example.json`) |
| `hook` | rotation path | optional str |
| `derivative_of` | derivative path | optional creative_id str |
| `fix_hint` | Editor reject / Meta `review_feedback` | optional str |
| Skill files | this phase | `creative_crew/skills/*.md` loaded at agent construction |
| Image endpoint | §2 inference_proxy (`:8001`) | `POST /v1/images/generate`, body `{"prompt", "size":"1024x1024"}`; STUB until P5 |

## 4. Outputs

### `Creative` dataclass (shared-contracts §6)

```python
@dataclass
class Creative:
    creative_id: str
    hook: str
    primary_text: str
    headline: str          # <= 40 chars
    cta: str               # e.g. "Shop Now"
    image_url: str
    persona: str
    value_driver: str      # Pain/Fear | Identity | Outcome | Occasion/Angle
    qa_score: float        # 0..10 aggregate Editor score
    approved: bool         # the QA gate
    reject_reason: str | None
    cost_usdc: float       # image-call cost; 0.039 on a real generate
```

### Skill files (content deliverables)

- `creative_crew/skills/ads-strategist.md` — hook + concept craft.
- `creative_crew/skills/ads-creator.md` — image/aesthetic craft.
- `creative_crew/skills/ads-editor.md` — 12-point QA gate + compliance.

Full content for each is pasted into the implementation plan tasks.

---

## 5. File structure (exact paths)

```
creative_crew/
  __init__.py            # exports generate_creative, Creative
  types.py               # Creative dataclass
  agents.py              # Strategist, Creator, Editor: query()-based sub-agents
  proxy.py               # inference_proxy client via pay MCP curl + stub
  crew.py                # generate_creative orchestration (Strategist→Creator→Editor)
  skills/
    ads-strategist.md
    ads-creator.md
    ads-editor.md
tests/
  test_creative_types.py     # Creative dataclass shape
  test_creative_crew.py      # orchestration: approve path, fix_hint propagation, cost
  test_creative_editor.py    # 12-point scoring + approve/reject gate
  test_creative_skills.py    # skill files exist + contain key sections
```

`requirements.txt` gains a pinned `claude-agent-sdk` (currently NOT installed).

---

## 6. Acceptance criteria

1. **Valid Creative.** `await generate_creative(brand)` returns a `Creative`
   with all 12 fields populated; `headline` ≤ 40 chars; `value_driver` ∈
   {Pain/Fear, Identity, Outcome, Occasion/Angle}; `image_url` non-empty;
   `approved` is a bool.
2. **Editor reject path.** When the Editor's aggregate fails the gate,
   `approved is False` and `reject_reason` is a non-empty string naming the
   weakest dimension(s).
3. **fix_hint changes output.** Calling with `fix_hint="text_overlay_too_high"`
   passes the hint into the Strategist/Creator prompts and produces a different
   image prompt than the same call without the hint (asserted on the prompt
   captured by the stubbed proxy).
4. **Cost accounting.** A Creative produced via one real image generate has
   `cost_usdc == 0.039`; a Creative whose Creator was short-circuited before a
   paid call has `cost_usdc == 0.0`.
5. **Skill files.** All three `creative_crew/skills/*.md` exist and contain
   their required section headers (Strategist: hook/persona-matrix/AB-opener;
   Creator: lighting/composition; Editor: 12-point checklist/compliance).
6. **Deterministic.** Full `pytest tests/test_creative_*.py` passes with the
   LLM `query()` and the inference_proxy `curl` mocked (no network, no spend).
7. **`pytest` stays green** repo-wide at merge (shared-contracts §8).

---

## 7. Non-goals

- **No video.** Images only (consistent with §2).
- **No regenerate loop.** The outer `if not approved: regenerate(fix_hint=...)`
  loop is P5. P3 only guarantees `generate_creative` *accepts* `fix_hint`.
- **No real inference_proxy wiring.** P3 uses a stub; P5 wires the real
  `:8001` call through the pay MCP `curl` tool.
- **No DTU / Meta ship.** Creating campaigns/ad sets/ads is P5.
- **No `emit_action` events.** Event emission (§4) is the outer loop's job.
- **No dashboard.** P6.

---

## 8. Self-review map (§6 → spec)

| §6 requirement | Covered by |
|---|---|
| `generate_creative(brand, hook, derivative_of, fix_hint)` async | §2, §3 |
| `Creative` 12-field shape | §4 |
| Strategist → Creator → Editor internal pipeline | §2, §5 (`crew.py`, `agents.py`) |
| Creator pays via pay MCP `curl` to `/v1/images/generate` (stub OK) | §2, §5 (`proxy.py`), acceptance 4 |
| Editor 12-point scoring + `approved` gate + `reject_reason` + FTC | §2, acceptance 2, §5 (`agents.py`) |
| Skill files at the three exact paths | §4, §5, acceptance 5 |
| Regenerate loop is P5 (fix_hint only accepted here) | §7, acceptance 3 |
