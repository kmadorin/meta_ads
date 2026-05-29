# P3 Creative Crew Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Worktree:** feat/p3-creative-crew · **Parallel:** YES (group A) · **Depends on:** P0 merged; inference_proxy interface (stubbed until P5) · **Review gate:** superpowers:requesting-code-review before merge.

## Goal

Build `creative_crew/`: an async `generate_creative(brand, hook=None, derivative_of=None, fix_hint=None) -> Creative` entrypoint that runs a **Strategist → Creator → Editor** pipeline of Claude Agent SDK sub-agents, each loading a skill `.md` playbook. Creator pays per image via the pay MCP `curl` tool against inference_proxy `/v1/images/generate` (x402); STUBBED for P3 tests/dev. Editor enforces a 12-point QA gate. Deliver the three skill files as content. Conforms exactly to shared-contracts §6; consumes §2.

## Architecture

```
generate_creative(brand, hook?, derivative_of?, fix_hint?)
   └─ crew.py orchestration
        1. Strategist  (agents.run_strategist)  -> {persona, value_driver, hook,
                                                     primary_text, headline, cta,
                                                     image_prompt}   [fix_hint steers]
        2. Creator     (proxy.generate_image)   -> {image_url, cost_usdc}
                                                    via pay MCP curl -> :8001 (STUB in P3)
        3. Editor      (agents.run_editor)       -> {qa_score, approved, reject_reason}
   └─ assemble Creative(creative_id, ...all fields...)
```

- Each sub-agent = one `claude_agent_sdk.query()` call with `system_prompt` loaded from `creative_crew/skills/<role>.md` and a JSON-only output contract parsed by `crew.py`.
- `proxy.generate_image(prompt)` shells the pay MCP `curl` tool (`pay --account shopify_owner curl http://localhost:8001/v1/images/generate ...`). Tests/standalone dev inject a stub returning `{"url": "http://localhost:8001/img/stub.png", "cache_hit": False, "cost_usdc": 0.039}`.
- Determinism for tests: `agents.query()` and `proxy.generate_image()` are the two seams that get monkeypatched.

## Tech Stack

- Python 3.13, `dataclasses`, `asyncio`.
- `claude-agent-sdk` (NOT currently installed — Task 1 adds + pins it).
- `pytest` + `pytest-asyncio` (`asyncio_mode = auto`, already configured in `pytest.ini`).
- Reuse repo test conventions (see `tests/test_image_proxy_hello.py`).

---

## Task 1 — Add and pin claude-agent-sdk

**Files:** `requirements.txt`

- [ ] Resolve the latest stable `claude-agent-sdk` version in this venv:
  ```bash
  python -m pip install --upgrade claude-agent-sdk && python -c "import claude_agent_sdk, importlib.metadata as m; print(m.version('claude-agent-sdk'))"
  ```
  Expected: prints a version, e.g. `0.1.0`.
- [ ] Append the pinned line to `requirements.txt` using the exact version printed above (substitute `<VER>`):
  ```
  claude-agent-sdk==<VER>
  ```
- [ ] Verify install resolves clean:
  ```bash
  python -m pip install -r requirements.txt && python -c "import claude_agent_sdk; print('ok')"
  ```
  Expected: `ok`.
- [ ] **Commit:**
  ```
  git add requirements.txt && git commit -m "chore(p3): add and pin claude-agent-sdk

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
  ```

> NOTE: If `claude_agent_sdk` cannot be imported at runtime in CI (no network), `agents.py` (Task 4) MUST import it lazily inside the function, so tests that monkeypatch `agents.query` never touch the real import. Tests never require the real SDK.

---

## Task 2 — Creative dataclass + package skeleton

**Files:** `creative_crew/__init__.py`, `creative_crew/types.py`, `tests/test_creative_types.py`

- [ ] **Failing test** — `tests/test_creative_types.py`:
  ```python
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
  ```
- [ ] **Run-fail:** `python -m pytest tests/test_creative_types.py -q`
  Expected: `ModuleNotFoundError: No module named 'creative_crew'`.
- [ ] **Minimal impl** — `creative_crew/types.py`:
  ```python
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
  ```
  `creative_crew/__init__.py`:
  ```python
  from __future__ import annotations

  from creative_crew.types import Creative
  from creative_crew.crew import generate_creative

  __all__ = ["Creative", "generate_creative"]
  ```
  > `crew.generate_creative` lands in Task 5; until then the import in `__init__` will fail. To keep Task 2 green in isolation, temporarily set `__init__.py` to only `from creative_crew.types import Creative` and add the `crew` import in Task 5. (Adjust the `__all__` accordingly.)
- [ ] **Run-pass:** `python -m pytest tests/test_creative_types.py -q` → `2 passed`.
- [ ] **Commit:**
  ```
  git add creative_crew/__init__.py creative_crew/types.py tests/test_creative_types.py && git commit -m "feat(p3): Creative dataclass + package skeleton

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
  ```

---

## Task 3 — inference_proxy client (pay MCP curl) + stub

**Files:** `creative_crew/proxy.py`, `tests/test_creative_proxy.py`

- [ ] **Failing test** — `tests/test_creative_proxy.py`:
  ```python
  from __future__ import annotations

  import json

  import pytest

  from creative_crew import proxy


  @pytest.mark.asyncio
  async def test_stub_image_returns_contract_shape():
      result = await proxy.stub_generate_image("a warm UGC honey jar on a kitchen table")
      assert result["url"] == "http://localhost:8001/img/stub.png"
      assert result["cache_hit"] is False
      assert result["cost_usdc"] == 0.039


  @pytest.mark.asyncio
  async def test_generate_image_uses_pay_curl_argv(monkeypatch):
      captured = {}

      async def fake_run(argv: list[str]) -> str:
          captured["argv"] = argv
          # the URL is the last positional; body follows --body
          return json.dumps({"url": "http://x/img/abc.png", "cache_hit": False, "cost_usdc": 0.039})

      monkeypatch.setattr(proxy, "_run_argv", fake_run)
      out = await proxy.generate_image("hero shot", account="shopify_owner")
      assert out["cost_usdc"] == 0.039
      assert out["url"] == "http://x/img/abc.png"
      argv = captured["argv"]
      assert argv[:5] == ["pay", "--account", "shopify_owner", "curl", "http://localhost:8001/v1/images/generate"]
      # body carries the prompt + fixed size
      body_idx = argv.index("--body") + 1
      body = json.loads(argv[body_idx])
      assert body == {"prompt": "hero shot", "size": "1024x1024"}
  ```
- [ ] **Run-fail:** `python -m pytest tests/test_creative_proxy.py -q`
  Expected: `ModuleNotFoundError: No module named 'creative_crew.proxy'`.
- [ ] **Minimal impl** — `creative_crew/proxy.py`:
  ```python
  """inference_proxy client for the Creator agent.

  Production path: shell the pay MCP `curl` tool, which handles the x402
  402->sign->settle handshake against inference_proxy /v1/images/generate
  (shared-contracts §1, §2). P3 builds against `stub_generate_image`; real
  wiring is finalized in P5.
  """
  from __future__ import annotations

  import asyncio
  import json
  import os

  IMAGE_URL = os.environ.get("INFERENCE_PROXY_URL", "http://localhost:8001") + "/v1/images/generate"
  IMAGE_COST_USDC = 0.039


  async def stub_generate_image(prompt: str) -> dict:
      """Deterministic stand-in used in P3 tests / standalone dev."""
      return {"url": "http://localhost:8001/img/stub.png", "cache_hit": False, "cost_usdc": IMAGE_COST_USDC}


  async def _run_argv(argv: list[str]) -> str:
      """Run a subprocess, return stdout. Seam for tests to monkeypatch."""
      proc = await asyncio.create_subprocess_exec(
          *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
      )
      out, err = await proc.communicate()
      if proc.returncode != 0:
          raise RuntimeError(f"pay curl failed ({proc.returncode}): {err.decode()[:400]}")
      return out.decode()


  async def generate_image(prompt: str, account: str = "shopify_owner") -> dict:
      """Pay-per-image via the pay MCP curl tool. Returns {url, cache_hit, cost_usdc}."""
      body = json.dumps({"prompt": prompt, "size": "1024x1024"})
      argv = ["pay", "--account", account, "curl", IMAGE_URL, "--method", "POST", "--body", body, "--json"]
      raw = await _run_argv(argv)
      data = json.loads(raw)
      data.setdefault("cost_usdc", IMAGE_COST_USDC)
      return data
  ```
- [ ] **Run-pass:** `python -m pytest tests/test_creative_proxy.py -q` → `2 passed`.
- [ ] **Commit:**
  ```
  git add creative_crew/proxy.py tests/test_creative_proxy.py && git commit -m "feat(p3): inference_proxy client via pay MCP curl + stub

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
  ```

---

## Task 4 — Sub-agents (Strategist + Editor) over query()

**Files:** `creative_crew/agents.py`, `tests/test_creative_editor.py`

The Editor's scoring/gate is pure logic over a parsed 12-dim score dict, so it is unit-testable without the LLM. The LLM `query()` call is a single seam (`agents._query_json`) that tests monkeypatch.

- [ ] **Failing test** — `tests/test_creative_editor.py`:
  ```python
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
  ```
- [ ] **Run-fail:** `python -m pytest tests/test_creative_editor.py -q`
  Expected: `ModuleNotFoundError: No module named 'creative_crew.agents'`.
- [ ] **Minimal impl** — `creative_crew/agents.py`:
  ```python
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


  async def _query_json(role: str, prompt: str) -> dict:
      """Run one Claude Agent SDK query() with the role's skill as system prompt;
      parse the JSON object the agent returns. Single LLM seam (monkeypatched in tests)."""
      from claude_agent_sdk import ClaudeAgentOptions, query  # lazy import

      system = _load_skill(role)
      options = ClaudeAgentOptions(system_prompt=system)
      chunks: list[str] = []
      async for message in query(prompt=prompt, options=options):
          text = getattr(message, "result", None) or getattr(message, "text", None)
          if isinstance(text, str):
              chunks.append(text)
      raw = "".join(chunks).strip()
      start, end = raw.find("{"), raw.rfind("}")
      return json.loads(raw[start : end + 1])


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
  ```
- [ ] **Run-pass:** `python -m pytest tests/test_creative_editor.py -q` → `4 passed`.
- [ ] **Commit:**
  ```
  git add creative_crew/agents.py tests/test_creative_editor.py && git commit -m "feat(p3): strategist/editor sub-agents + 12-point QA gate

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
  ```

---

## Task 5 — generate_creative orchestration (approve, fix_hint, cost)

**Files:** `creative_crew/crew.py`, `creative_crew/__init__.py`, `tests/test_creative_crew.py`

- [ ] **Failing test** — `tests/test_creative_crew.py`:
  ```python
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
  ```
- [ ] **Run-fail:** `python -m pytest tests/test_creative_crew.py -q`
  Expected: `ImportError`/`ModuleNotFoundError` for `creative_crew.crew`.
- [ ] **Minimal impl** — `creative_crew/crew.py`:
  ```python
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
      if not verdict.get("compliance_ok", True):
          # compliance failure forces a reject regardless of aggregate
          qa = round(sum(scores.values()) / len(scores), 2)
          approved, reject_reason = False, "Compliance: " + verdict.get("notes", "FTC/audio/voice violation")
      else:
          qa, approved, reject_reason = agents.editor_gate(scores)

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
  ```
  Update `creative_crew/__init__.py` to its final form:
  ```python
  from __future__ import annotations

  from creative_crew.types import Creative
  from creative_crew.crew import generate_creative

  __all__ = ["Creative", "generate_creative"]
  ```
- [ ] **Run-pass:** `python -m pytest tests/test_creative_crew.py -q` → `4 passed`.
- [ ] **Commit:**
  ```
  git add creative_crew/crew.py creative_crew/__init__.py tests/test_creative_crew.py && git commit -m "feat(p3): generate_creative orchestration with fix_hint + cost accounting

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
  ```

---

## Task 6 — Skill file: ads-strategist.md

**Files:** `creative_crew/skills/ads-strategist.md`

- [ ] **Create** `creative_crew/skills/ads-strategist.md` with EXACTLY this content:

  ````markdown
  # Skill: Ads Strategist

  You are the **Strategist** in a three-agent creative crew (Strategist → Creator → Editor).
  Your job: pick the angle, the audience, and write the hook + Hook→Story→CTA copy, plus a
  distinct opening-visual prompt the Creator will render. The hook is ~90% of the work.

  ## Output contract

  Return ONE JSON object, nothing else:

  ```json
  {
    "persona": "<who this ad is for>",
    "value_driver": "Pain/Fear | Identity | Outcome | Occasion/Angle",
    "hook": "<the first-3-seconds line; curiosity gap; <=90 chars>",
    "primary_text": "<Hook -> Story -> CTA body copy>",
    "headline": "<<=40 chars>",
    "cta": "Shop Now",
    "image_prompt": "<distinct opening-visual prompt for the Creator>"
  }
  ```

  If `fix_hint` is provided in the input, the `image_prompt` (and copy where relevant) MUST
  change to address it — e.g. `text_overlay_too_high` → leave generous whitespace, minimal
  on-image text; `prohibited_claim` → drop the offending claim; `low_quality_image` → add
  specific, concrete scene detail.

  ## The hook (90% of the work)

  - The hook lives in the **first 3 seconds**. Open with a **curiosity gap** — do NOT reveal
    the product in second one. Make them need the next line.
  - Hook templates to draw from:
    - "Don't spill my secret…"
    - "I purchased [X]…"
    - "I thought I was wrong about…"
    - "Calling all [X] fans…"
  - Every ad follows **Hook → Story → CTA**. The story pays off the curiosity gap; the CTA
    is one clear action.

  ## What counts as a NEW variation (Meta)

  - Meta only counts a creative as a **new variation if the VISUAL in the first 3–5 seconds
    differs**. Never rely on text-only changes. **Specify a distinct opening visual per
    variant** in `image_prompt`.

  ## Persona × value-driver matrix

  - Map **multiple personas per product** (post-Andromeda, broad relevance wins).
  - Value-driver categories (pick exactly one as `value_driver`):
    - **Pain/Fear** — the problem they dread.
    - **Identity** — who they are / want to be seen as.
    - **Outcome** — the result they get.
    - **Occasion/Angle** — moment/gifting (lean into gifting for Q4).
  - Tap a **human desire + an emotion**: excitement, relief, aspiration, fear (gifting for Q4).

  ## AB the opener

  - **V1 broad/universal** opener vs **V2 specific** (names a functional benefit or a buyer
    persona). When asked to derive a variant (`derivative_of` set), shift the opener axis.

  ## Visual-interest devices (encode into image_prompt)

  - split screen · before/after · us-vs-them · fake poll · product-into-cart.

  ## Reminders

  - Honor the brand voice; obey any `do_not` phrases in the brand input.
  - `headline` must be ≤ 40 characters. `cta` is a short verb phrase (e.g. "Shop Now").
  ````

- [ ] **Verify (assertion step):**
  ```bash
  python -c "p='creative_crew/skills/ads-strategist.md'; t=open(p).read(); import sys; sys.exit(0 if all(s in t for s in ['# Skill: Ads Strategist','curiosity gap','Persona × value-driver','AB the opener','first 3–5 seconds','image_prompt']) else 1)" && echo OK
  ```
  Expected: `OK`.
- [ ] **Commit:**
  ```
  git add creative_crew/skills/ads-strategist.md && git commit -m "feat(p3): ads-strategist skill file

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
  ```

---

## Task 7 — Skill file: ads-creator.md

**Files:** `creative_crew/skills/ads-creator.md`

- [ ] **Create** `creative_crew/skills/ads-creator.md` with EXACTLY this content:

  ````markdown
  # Skill: Ads Creator

  You are the **Creator** in a three-agent creative crew (Strategist → Creator → Editor).
  Your job: turn the Strategist's `image_prompt` into a single, polished ad image. You pay
  per image via x402 (pay MCP `curl` → inference_proxy `POST /v1/images/generate`). Spend
  is real and on-chain — make the one image count.

  ## Aesthetic

  - **Bright, natural lighting.** Warm daylight, soft shadows.
  - **Elevated-but-authentic UGC look** — shot-on-an-iPhone feel, NOT studio/commercial.
    Real surfaces, real hands, lived-in settings.
  - The product must be **visible within the first 2 seconds and throughout** (for a static
    image: the product is the unmistakable hero of the frame).

  ## Composition

  - Compose so the eye **lands on the intended subject**. Hero the product **in-context** for
    the chosen persona, in a warm/natural setting.
  - Encode **lighting + composition + persona context** into the prompt sent to
    inference_proxy. Be concrete: time of day, surface, props, mood, framing.

  ## Building the image prompt

  Expand the Strategist's `image_prompt` into a single descriptive sentence/paragraph that
  names:

  1. The product, in-context and clearly hero.
  2. The persona's setting (kitchen, desk, bathroom shelf — match the persona).
  3. Lighting (bright, natural, warm; window light / morning light).
  4. Composition device if specified (split screen, before/after, product-into-cart).
  5. The UGC, not-studio mood.

  If a `fix_hint` was applied upstream (e.g. `text_overlay_too_high`), respect it: prefer
  clean negative space and minimal on-image text.

  ## Output

  Send the final prompt to inference_proxy and return the resulting `{url, cache_hit,
  cost_usdc}`. Fixed price is **$0.039 USDC per image**.
  ````

- [ ] **Verify (assertion step):**
  ```bash
  python -c "p='creative_crew/skills/ads-creator.md'; t=open(p).read(); import sys; sys.exit(0 if all(s in t for s in ['# Skill: Ads Creator','natural lighting','UGC','first 2 seconds','Composition','inference_proxy','0.039']) else 1)" && echo OK
  ```
  Expected: `OK`.
- [ ] **Commit:**
  ```
  git add creative_crew/skills/ads-creator.md && git commit -m "feat(p3): ads-creator skill file

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
  ```

---

## Task 8 — Skill file: ads-editor.md

**Files:** `creative_crew/skills/ads-editor.md`

- [ ] **Create** `creative_crew/skills/ads-editor.md` with EXACTLY this content:

  ````markdown
  # Skill: Ads Editor

  You are the **Editor** in a three-agent creative crew (Strategist → Creator → Editor).
  You are the QA gate. You score the creative on the 12-point "perfect ad" checklist,
  approve only what clears the bar, and reject the rest with a reason that names the
  weakest dimensions. You also enforce compliance.

  ## Output contract

  Return ONE JSON object, nothing else:

  ```json
  {
    "scores": {
      "attention-grabbing hook": 0,
      "high-quality visuals": 0,
      "authenticity/relatability": 0,
      "product visible first 2s": 0,
      "clear problem-solution": 0,
      "demonstration/proof": 0,
      "fast pacing": 0,
      "social proof": 0,
      "subtle feature highlights": 0,
      "emotional appeal": 0,
      "strong CTA": 0,
      "humor/surprise/out-of-box": 0
    },
    "compliance_ok": true,
    "notes": "<short note; on any violation, name it here>"
  }
  ```

  ## The 12-point checklist (score 0–10 each)

  1. **Attention-grabbing hook** — does it stop the scroll in the first 3s?
  2. **High-quality visuals** — clean, bright, intentional.
  3. **Authenticity / relatability** — feels real, UGC, not corporate.
  4. **Product visible in the first 2 seconds** — and throughout.
  5. **Clear problem → solution.**
  6. **Demonstration / proof** — show it working.
  7. **Fast pacing** — no dead air.
  8. **Social proof** — others vouch.
  9. **Subtle (not list-y) feature highlights** — woven in, not a spec sheet.
  10. **Emotional appeal** — excitement / relief / aspiration / fear.
  11. **Strong CTA** — one clear action.
  12. **Humor / surprise / out-of-box** — a memorable twist.

  An ad **need not score 10 on all twelve**. It must score **HIGH on at least a few**.
  Approve only if it **clears the bar**; otherwise set a reject reason that **names the
  weakest dimensions** so the Strategist can fix them.

  ## KPI literacy

  - **Trust** hook-rate, hold-rate, and ROAS.
  - **Distrust** CTR — it buys "trash traffic". Do not reward a creative just because it
    looks click-baity.

  ## Compliance (hard gate — set `compliance_ok: false` on any violation)

  - **FTC disclaimer required** on testimonial / "results" ads.
  - **No copyrighted or trending audio.**
  - **No cloned / celebrity voices.**

  ## Pride gut-check

  Before approving, ask: **"Is it better than the inspiration? Would the client be proud to
  run this?"** If not, reject.
  ````

- [ ] **Verify (assertion step):**
  ```bash
  python -c "p='creative_crew/skills/ads-editor.md'; t=open(p).read(); import sys; sys.exit(0 if all(s in t for s in ['# Skill: Ads Editor','12-point checklist','hook-rate','hold-rate','ROAS','FTC disclaimer','cloned','Pride gut-check']) else 1)" && echo OK
  ```
  Expected: `OK`.
- [ ] **Commit:**
  ```
  git add creative_crew/skills/ads-editor.md && git commit -m "feat(p3): ads-editor skill file

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
  ```

---

## Task 9 — Skill-presence test (content deliverable guard)

**Files:** `tests/test_creative_skills.py`

- [ ] **Failing test** — `tests/test_creative_skills.py`:
  ```python
  from __future__ import annotations

  from pathlib import Path

  import pytest

  SKILLS = Path("creative_crew/skills")

  REQUIRED = {
      "ads-strategist.md": ["# Skill: Ads Strategist", "curiosity gap", "Persona × value-driver", "AB the opener", "first 3–5 seconds"],
      "ads-creator.md": ["# Skill: Ads Creator", "natural lighting", "UGC", "first 2 seconds", "Composition", "inference_proxy"],
      "ads-editor.md": ["# Skill: Ads Editor", "12-point checklist", "hook-rate", "hold-rate", "ROAS", "FTC disclaimer", "Pride gut-check"],
  }


  @pytest.mark.parametrize("name,fragments", REQUIRED.items())
  def test_skill_file_exists_with_sections(name, fragments):
      path = SKILLS / name
      assert path.exists(), f"missing skill file: {path}"
      text = path.read_text(encoding="utf-8")
      for frag in fragments:
          assert frag in text, f"{name} missing fragment: {frag!r}"
  ```
- [ ] **Run-fail:** delete-then-run is not needed — run before files exist would fail; here the files exist (Tasks 6–8), so this test should pass immediately. To honor TDD, write the test before Task 6 if executing strictly in order, OR run it now and confirm green:
  ```bash
  python -m pytest tests/test_creative_skills.py -q
  ```
  Expected: `3 passed`.
- [ ] **Commit:**
  ```
  git add tests/test_creative_skills.py && git commit -m "test(p3): assert skill files exist with key sections

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
  ```

---

## Task 10 — Full green + review gate

**Files:** none (verification)

- [ ] Run the P3 suite:
  ```bash
  python -m pytest tests/test_creative_types.py tests/test_creative_proxy.py tests/test_creative_editor.py tests/test_creative_crew.py tests/test_creative_skills.py -q
  ```
  Expected: all pass (13 tests).
- [ ] Run the whole repo suite to confirm nothing regressed (shared-contracts §8):
  ```bash
  python -m pytest -q
  ```
  Expected: green (existing 111 + new P3 tests).
- [ ] Invoke **superpowers:requesting-code-review** before merge. Address findings.
- [ ] **Commit** any review fixes with the standard trailer.

---

## Self-Review — §6 + 3 skills → tasks

| Contract / deliverable | Task(s) |
|---|---|
| `generate_creative(brand, hook, derivative_of, fix_hint)` async entrypoint | Task 5 |
| `Creative` 12-field dataclass (exact §6 shape) | Task 2 |
| Strategist sub-agent (persona × value-driver, hook, Hook→Story→CTA, opening visual) | Task 4 (`run_strategist`), Task 6 (skill) |
| Creator pays per image via pay MCP `curl` → `/v1/images/generate` (stub in P3) | Task 3 (`proxy.py`), Task 7 (skill) |
| Editor 12-point scoring + `approved` gate + `reject_reason` + FTC compliance | Task 4 (`editor_gate`, `run_editor`), Task 8 (skill) |
| `fix_hint` propagation changes output (regen loop itself is P5) | Task 5 (`test_fix_hint_changes_image_prompt`) |
| `cost_usdc` reflects image call ($0.039 / $0.0) | Task 3, Task 5 (`test_cost_*`) |
| Skill files at the three exact paths, full content | Tasks 6, 7, 8; guarded by Task 9 |
| `claude-agent-sdk` added + pinned (was NOT installed) | Task 1 |
| Deterministic tests (LLM `query()` + proxy mocked) | Tasks 4, 5 (monkeypatched seams `_query_json` / `generate_image`) |
| `pytest` stays green repo-wide at merge | Task 10 |
| Non-goals: no video, regen loop = P5, real proxy wiring = P5 | Honored throughout (stub-only proxy, fix_hint accepted not looped) |
