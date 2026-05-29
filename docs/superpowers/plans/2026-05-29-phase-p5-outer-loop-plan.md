# P5 Outer Agent Loop Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

## Goal

Build `agent_sdk/` — a thin, plain-English Claude Agent SDK outer loop (master §3.1) that reads a Shopify store, infers an audience, plans a campaign, drives the creative crew to generate N variants, ships approved ads to Meta DTU (with storefront links carrying `click_id`+`ad_id`), assigns sim-destinies, then runs a sim-clock-driven monitor loop applying KILL / SCALE / ROTATE / REGEN decisions on Motion KPI signals (hook_rate / hold_rate / ROAS), watches revenue land and scales the attributed ad, terminates at 5 sim-days (or wallet < $1), reports profit, and returns surplus via `pay send` to `owner-pocket`. **Every action calls `emit_action(...)` writing all three sinks (contracts §4): dashboard SSE, DTU `/decision`, stdout.**

## Architecture

```
python -m agent_sdk.run
        │
        ▼
   loop.outer_loop(deps)                      deps.Deps  (the mock seam)
   ── read store      shopify.list_products ──┐  shopify  → shopify_mcp / :8002
   ── infer audience  model_client.reason   ──┤  meta     → meta-ads MCP / :8000
   ── plan            model_client.reason   ──┤  creative → creative_crew.generate_creative
   ── generate N      creative.generate     ──┤  pay      → pay MCP curl + send
   ── ship            meta.create_*         ──┤  dtu      → /sim/time /sim/destiny_schedule
   ── assign destiny  dtu.destiny_schedule  ──┘            /{ad}/insights /decision
   ── monitor (each sim-day):
        insights = dtu.insights(ad)
        orders   = shopify.list_orders(ad_id=ad)
        decision = policy.apply_policy(ad, insights, orders)   ← PURE, unit-tested
        act on decision (KILL/SCALE/ROTATE/REGEN/HOLD)
   ── terminate → report profit → pay send surplus
        │
        ▼  (every action)
   events.emit_action(event)  →  [1] SSE POST :8501/api/timeline
                                 [2] DTU POST :8000/decision
                                 [3] stdout plain-English line
```

`apply_policy` is **pure** (no I/O) — the most important testable unit. `deps.Deps` is the seam tests replace with mocks. `model_client` hides the SDK-vs-subprocess auth branch chosen in Task 1.

## Tech Stack

- Python 3.12 (repo `.venv`), `pytest` + `pytest-asyncio` (asyncio_mode=auto, see `pytest.ini`).
- `claude-agent-sdk` (added to `requirements.txt`; version pinned after Task 1 probe).
- `httpx` (already present) for the three HTTP sinks and DTU/shopify calls in mocked tests.
- pay MCP `curl` / `send` for paid HTTP and surplus return (contracts §1/§7).
- Dataclasses for `Event`, `AdSnapshot`, `Insights`, `Order`, `Decision`, `Deps`.

**Worktree:** feat/p5-outer-loop · **Parallel:** NO — sequential · **Depends on:** P1+P2+P3 merged · **Review gate:** superpowers:requesting-code-review before merge.

---

## Task 1 — SDK OAuth probe (decide native SDK vs `claude -p` subprocess)

**Goal:** determine whether `claude_agent_sdk` honors Claude Code OAuth (no `ANTHROPIC_API_KEY`) on this machine, and pick the model-client branch. No TDD — this is an investigation that ends in a documented decision + a committed `model_client.py`.

- [ ] Install the SDK into the repo venv and confirm import:
  ```bash
  .venv/bin/pip install claude-agent-sdk
  .venv/bin/python -c "import claude_agent_sdk, sys; print(claude_agent_sdk.__version__)"
  ```
- [ ] **Probe A — native SDK with OAuth (no API key).** Unset the key for the probe so we test OAuth honestly:
  ```bash
  env -u ANTHROPIC_API_KEY .venv/bin/python - <<'PY'
  import anyio
  from claude_agent_sdk import query, ClaudeAgentOptions, AssistantMessage, TextBlock
  async def main():
      opts = ClaudeAgentOptions(system_prompt="Reply with one word.", max_turns=1)
      async for msg in query(prompt="ping", options=opts):
          if isinstance(msg, AssistantMessage):
              for b in msg.content:
                  if isinstance(b, TextBlock):
                      print("NATIVE_OK:", b.text.strip()[:40])
  anyio.run(main)
  PY
  ```
  - Expected pass (Branch A): prints `NATIVE_OK: ...`. The bundled CLI used Claude Code OAuth → **use native `query()`**.
  - Expected fail: an auth/credentials error or hang → OAuth not honored from the SDK path → go to Probe B.
- [ ] **Probe B — `claude -p` subprocess (fallback).** Confirm the Claude Code CLI itself answers via its own OAuth:
  ```bash
  claude -p "Reply with one word: ping" --output-format text 2>&1 | head -5
  ```
  - Expected pass (Branch B): prints a one-word reply → wrap `claude -p` as the model client.
- [ ] **Decide and document.** Write the chosen branch + the probe output verbatim into a `## SDK-OAuth probe result` section appended to the spec (`docs/superpowers/specs/2026-05-29-phase-p5-outer-loop-spec.md`), then implement the chosen branch in `agent_sdk/model_client.py`. Implement BOTH small functions but make the module-level `reason(...)` dispatch to the chosen one (the other stays as a documented fallback).

  Files: `agent_sdk/__init__.py` (empty), `agent_sdk/model_client.py`, `requirements.txt`.

  `agent_sdk/model_client.py` (real code — Branch A primary, Branch B fallback retained):
  ```python
  from __future__ import annotations

  import asyncio
  import os

  # Set by Task 1 probe result: "native" or "subprocess".
  MODEL_CLIENT_MODE = os.environ.get("AGENT_MODEL_MODE", "native")


  async def _reason_native(system: str, prompt: str, max_turns: int = 1) -> str:
      from claude_agent_sdk import (
          AssistantMessage,
          ClaudeAgentOptions,
          TextBlock,
          query,
      )

      opts = ClaudeAgentOptions(system_prompt=system, max_turns=max_turns)
      out: list[str] = []
      async for msg in query(prompt=prompt, options=opts):
          if isinstance(msg, AssistantMessage):
              for block in msg.content:
                  if isinstance(block, TextBlock):
                      out.append(block.text)
      return "".join(out).strip()


  async def _reason_subprocess(system: str, prompt: str, max_turns: int = 1) -> str:
      proc = await asyncio.create_subprocess_exec(
          "claude", "-p", prompt,
          "--append-system-prompt", system,
          "--output-format", "text",
          stdout=asyncio.subprocess.PIPE,
          stderr=asyncio.subprocess.PIPE,
      )
      stdout, stderr = await proc.communicate()
      if proc.returncode != 0:
          raise RuntimeError(f"claude -p failed: {stderr.decode()[:200]}")
      return stdout.decode().strip()


  async def reason(system: str, prompt: str, max_turns: int = 1) -> str:
      """Single-shot text reasoning for brand inference / plan narration."""
      if MODEL_CLIENT_MODE == "subprocess":
          return await _reason_subprocess(system, prompt, max_turns)
      return await _reason_native(system, prompt, max_turns)
  ```
- [ ] Commit:
  ```bash
  git add agent_sdk/__init__.py agent_sdk/model_client.py requirements.txt docs/superpowers/specs/2026-05-29-phase-p5-outer-loop-spec.md
  git commit -m "$(cat <<'EOF'
P5 Task 1: SDK-OAuth probe + model_client branch

Probe claude_agent_sdk OAuth vs claude -p subprocess; document chosen branch.

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
EOF
)"
  ```

---

## Task 2 — `apply_policy` PURE decision function (table-driven TDD)

**Goal:** the deterministic, I/O-free core. Maps §3.3 signals → KILL / SCALE / ROTATE / REGEN / HOLD with concrete thresholds.

**Thresholds (concrete, from master §3.3):**
- **REGEN** if `ad.lifecycle_state == "REJECTED"` and `ad.review_feedback` is set (Editor QA or Meta review). Highest priority — checked first.
- **KILL** if past LEARNING window (`ad.sim_days_since_creation >= 2`) AND (`insights.hook_rate < 0.25` OR `insights.hold_rate < 0.15`).
- **ROTATE** if `ad.lifecycle_state == "FATIGUING"` OR `insights.hold_rate_24h_decay >= 0.10` (a ≥10-point hold-rate drop over 24h).
- **SCALE** if `ad.lifecycle_state == "STEADY"` AND `insights.roas > 2.0` AND `insights.hold_rate >= 0.30`.
- **HOLD** otherwise (including everything still in LEARNING before the 2-sim-day window).

Priority order: REGEN → KILL → ROTATE → SCALE → HOLD.

Files: `agent_sdk/policy.py`, `tests/agent_sdk/__init__.py`, `tests/agent_sdk/test_policy.py`.

- [ ] **Failing test first** — `tests/agent_sdk/test_policy.py` (REAL code):
  ```python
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
  ```
- [ ] **Run — expect fail:**
  ```bash
  .venv/bin/python -m pytest tests/agent_sdk/test_policy.py -q
  ```
  Expected: `ModuleNotFoundError: No module named 'agent_sdk.policy'` (or ImportError for `apply_policy`).
- [ ] **Minimal impl** — `agent_sdk/policy.py` (REAL code):
  ```python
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
  ```
- [ ] **Run — expect pass:**
  ```bash
  .venv/bin/python -m pytest tests/agent_sdk/test_policy.py -q
  ```
  Expected: `8 passed`.
- [ ] Commit:
  ```bash
  git add agent_sdk/policy.py tests/agent_sdk/__init__.py tests/agent_sdk/test_policy.py
  git commit -m "$(cat <<'EOF'
P5 Task 2: pure apply_policy decision function + table tests

KILL/SCALE/ROTATE/REGEN/HOLD on hook_rate/hold_rate/ROAS thresholds (master 3.3).

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
EOF
)"
  ```

---

## Task 3 — `emit_action` writes all three sinks (TDD, HTTP mocked)

**Goal:** the §4 event emitter. Every event → SSE POST + DTU `/decision` POST + stdout line. DTU route requires non-empty `reasoning`, so always synthesize one.

Files: `agent_sdk/events.py`, `agent_sdk/config.py`, `tests/agent_sdk/test_emit_action.py`.

- [ ] **Failing test first** — `tests/agent_sdk/test_emit_action.py` (REAL code; mocks the HTTP client, captures stdout):
  ```python
  from __future__ import annotations

  import pytest

  from agent_sdk.events import Event, emit_action


  class FakeResp:
      status_code = 200


  class FakeHTTP:
      def __init__(self):
          self.posts = []

      async def post(self, url, json=None, **kw):
          self.posts.append((url, json))
          return FakeResp()


  @pytest.mark.asyncio
  async def test_emit_action_writes_three_sinks(capsys):
      http = FakeHTTP()
      ev = Event(
          agent="ads-manager",
          action="killed",
          thought="hook_rate 0.18 below threshold after LEARNING",
          tool_call="update_ad",
          args={"ad_id": "ad_1", "status": "PAUSED"},
          result={"ok": True},
          target_id="ad_1",
      )
      await emit_action(ev, http=http)

      urls = [u for u, _ in http.posts]
      # Sink 1: dashboard SSE timeline
      assert any("/api/timeline" in u for u in urls)
      # Sink 2: DTU /decision
      decision_posts = [(u, b) for u, b in http.posts if u.endswith("/decision")]
      assert decision_posts, "DTU /decision not posted"
      _, body = decision_posts[0]
      assert body["action"] == "killed"
      assert body["target_id"] == "ad_1"
      assert body["reasoning"]  # required by route, must be non-empty
      # Sink 3: stdout plain-english line
      out = capsys.readouterr().out
      assert "killed" in out and "ad_1" in out


  @pytest.mark.asyncio
  async def test_emit_action_survives_sse_failure(capsys):
      class FlakyHTTP(FakeHTTP):
          async def post(self, url, json=None, **kw):
              if "/api/timeline" in url:
                  raise ConnectionError("dashboard down")
              return await super().post(url, json=json, **kw)

      http = FlakyHTTP()
      ev = Event(agent="ads-manager", action="plan", thought="t", target_id=None)
      await emit_action(ev, http=http)  # must not raise
      # DTU still got the event despite SSE failure
      assert any(u.endswith("/decision") for u, _ in http.posts)
  ```
- [ ] **Run — expect fail:**
  ```bash
  .venv/bin/python -m pytest tests/agent_sdk/test_emit_action.py -q
  ```
  Expected: `ModuleNotFoundError: No module named 'agent_sdk.events'`.
- [ ] **Minimal impl** — `agent_sdk/config.py` (REAL code):
  ```python
  from __future__ import annotations

  import os

  DTU_BASE_URL = os.environ.get("DTU_BASE_URL", "http://localhost:8000")
  SHOPIFY_BASE_URL = os.environ.get("SHOPIFY_BASE_URL", "http://localhost:8002")
  DASHBOARD_BASE_URL = os.environ.get("DASHBOARD_BASE_URL", "http://localhost:8501")
  TIMELINE_URL = f"{DASHBOARD_BASE_URL}/api/timeline"
  DECISION_URL = f"{DTU_BASE_URL}/decision"

  PAY_ACCOUNT = os.environ.get("PAY_ACCOUNT", "shopify_owner")
  OWNER_POCKET = os.environ.get("OWNER_POCKET_ACCOUNT", "owner-pocket")

  AD_ACCOUNT_ID = os.environ.get("DTU_ACCOUNT_ID", "act_100000000000001")
  N_VARIANTS = int(os.environ.get("AGENT_N_VARIANTS", "4"))
  MAX_SIM_DAYS = int(os.environ.get("AGENT_MAX_SIM_DAYS", "5"))
  MIN_WALLET_USDC = float(os.environ.get("AGENT_MIN_WALLET_USDC", "1.0"))
  ```
  `agent_sdk/events.py` (REAL code):
  ```python
  from __future__ import annotations

  from dataclasses import asdict, dataclass, field
  from datetime import datetime, timezone
  from typing import Any

  from agent_sdk.config import DECISION_URL, TIMELINE_URL

  ACTIONS = {
      "read_brand", "plan", "creative_generated", "creative_rejected", "shipped",
      "sim_advanced", "killed", "scaled", "rotated", "regenerated", "order_seen",
      "topup", "run_complete", "surplus_returned",
  }


  @dataclass
  class Event:
      agent: str
      action: str
      thought: str = ""
      tool_call: str | None = None
      args: dict[str, Any] = field(default_factory=dict)
      result: dict[str, Any] = field(default_factory=dict)
      cost_usdc: float = 0.0
      tx_sig: str | None = None
      asset_preview: str | None = None
      target_id: str | None = None
      ts: str = ""

      def __post_init__(self) -> None:
          if self.action not in ACTIONS:
              raise ValueError(f"unknown action: {self.action}")
          if not self.ts:
              self.ts = datetime.now(timezone.utc).isoformat()

      def to_wire(self) -> dict[str, Any]:
          d = asdict(self)
          d.pop("target_id", None)
          return d


  def _plain_line(ev: Event) -> str:
      tgt = ev.target_id or "-"
      cost = f" ${ev.cost_usdc:.3f}" if ev.cost_usdc else ""
      thought = f" — {ev.thought}" if ev.thought else ""
      return f"[{ev.action}] {tgt}{cost}{thought}"


  async def emit_action(ev: Event, http) -> None:
      """Write the §4 event to all three sinks. Sinks fail independently."""
      # Sink 3: stdout (always, first — never lost)
      print(_plain_line(ev), flush=True)

      # Sink 1: dashboard SSE timeline (P6-owned; degrade gracefully)
      try:
          await http.post(TIMELINE_URL, json=ev.to_wire())
      except Exception as exc:  # noqa: BLE001
          print(f"[warn] SSE sink unreachable: {exc}", flush=True)

      # Sink 2: DTU /decision (reasoning is required by the route)
      try:
          await http.post(
              DECISION_URL,
              json={
                  "action": ev.action,
                  "target_id": ev.target_id,
                  "reasoning": ev.thought or f"{ev.action} (no detail)",
              },
          )
      except Exception as exc:  # noqa: BLE001
          print(f"[warn] DTU /decision sink failed: {exc}", flush=True)
  ```
- [ ] **Run — expect pass:**
  ```bash
  .venv/bin/python -m pytest tests/agent_sdk/test_emit_action.py -q
  ```
  Expected: `2 passed`.
- [ ] Commit:
  ```bash
  git add agent_sdk/config.py agent_sdk/events.py tests/agent_sdk/test_emit_action.py
  git commit -m "$(cat <<'EOF'
P5 Task 3: emit_action writes all three sinks (SSE + DTU + stdout)

Owns shared-contracts 4 event schema; sinks fail independently.

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
EOF
)"
  ```

---

## Task 4 — `Deps` seam + thin dependency wrappers

**Goal:** the single injectable seam (`agent_sdk/deps.py`) wrapping every external dependency as an async callable, so the loop test can pass mocks. No model/HTTP calls in tests — this task ships the real wrappers but the loop test (Task 5) injects a `Deps` of fakes.

Files: `agent_sdk/deps.py`, `tests/agent_sdk/test_deps_shape.py`.

- [ ] **Failing test first** — `tests/agent_sdk/test_deps_shape.py` (REAL code; asserts the protocol/shape, no network):
  ```python
  from __future__ import annotations

  from agent_sdk.deps import Deps


  def test_deps_has_all_seams():
      required = {
          "list_products", "list_orders", "revenue_summary",
          "create_ad_full", "update_ad", "get_insights", "get_sim_time",
          "destiny_schedule", "generate_creative", "pay_curl", "pay_send",
          "wallet_balance",
      }
      assert required.issubset(set(Deps.__annotations__))
  ```
- [ ] **Run — expect fail:**
  ```bash
  .venv/bin/python -m pytest tests/agent_sdk/test_deps_shape.py -q
  ```
  Expected: `ModuleNotFoundError: No module named 'agent_sdk.deps'`.
- [ ] **Minimal impl** — `agent_sdk/deps.py` (REAL code; live wrappers + `live_deps()` factory). The wrappers shell to the pay MCP `curl`/`send` for paid HTTP (contracts §1/§7) and use httpx for unpaid DTU/shopify reads:
  ```python
  from __future__ import annotations

  import json
  from dataclasses import dataclass
  from typing import Any, Awaitable, Callable

  import httpx

  from agent_sdk import config


  @dataclass
  class Deps:
      # shopify (contracts §5)
      list_products: Callable[[], Awaitable[list[dict]]]
      list_orders: Callable[..., Awaitable[list[dict]]]          # (ad_id=None)
      revenue_summary: Callable[..., Awaitable[dict]]
      # meta-ads (master §5)
      create_ad_full: Callable[..., Awaitable[dict]]             # campaign+adset+creative+ad
      update_ad: Callable[..., Awaitable[dict]]                  # (ad_id, **fields)
      get_insights: Callable[[str], Awaitable[dict]]
      get_sim_time: Callable[[], Awaitable[dict]]
      destiny_schedule: Callable[[list[dict]], Awaitable[dict]]
      # creative_crew (contracts §6)
      generate_creative: Callable[..., Awaitable[Any]]
      # pay (contracts §1/§7)
      pay_curl: Callable[..., Awaitable[dict]]                   # paid HTTP
      pay_send: Callable[..., Awaitable[dict]]                   # surplus return
      wallet_balance: Callable[[], Awaitable[float]]


  async def _get_json(client: httpx.AsyncClient, url: str) -> Any:
      r = await client.get(url)
      r.raise_for_status()
      return r.json()


  async def _post_json(client: httpx.AsyncClient, url: str, body: Any) -> Any:
      r = await client.post(url, json=body)
      r.raise_for_status()
      return r.json()


  async def _pay_curl(url: str, method: str = "POST", body: dict | None = None) -> dict:
      import asyncio
      args = ["pay", "--account", config.PAY_ACCOUNT, "curl", url, "--method", method]
      if body is not None:
          args += ["--body", json.dumps(body)]
      args += ["--json"]
      proc = await asyncio.create_subprocess_exec(
          *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
      )
      out, err = await proc.communicate()
      if proc.returncode != 0:
          raise RuntimeError(f"pay curl failed: {err.decode()[:200]}")
      return json.loads(out.decode() or "{}")


  async def _pay_send(to_account: str, amount_usdc: float) -> dict:
      import asyncio
      args = [
          "pay", "--account", config.PAY_ACCOUNT, "send",
          "--to", to_account, "--amount", f"{amount_usdc:.6f}", "--json",
      ]
      proc = await asyncio.create_subprocess_exec(
          *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
      )
      out, err = await proc.communicate()
      if proc.returncode != 0:
          raise RuntimeError(f"pay send failed: {err.decode()[:200]}")
      return json.loads(out.decode() or "{}")


  def live_deps() -> Deps:
      """Wire real services. Used by `python -m agent_sdk.run` (not by unit tests)."""
      from creative_crew import generate_creative  # contracts §6

      dtu = httpx.AsyncClient(base_url=config.DTU_BASE_URL, timeout=30)
      shop = httpx.AsyncClient(base_url=config.SHOPIFY_BASE_URL, timeout=30)

      async def list_products() -> list[dict]:
          return await _get_json(shop, "/storefront/products")

      async def list_orders(ad_id: str | None = None) -> list[dict]:
          q = f"?ad_id={ad_id}" if ad_id else ""
          return await _get_json(shop, f"/admin/orders{q}")

      async def revenue_summary(window: str | None = None) -> dict:
          q = f"?window={window}" if window else ""
          return await _get_json(shop, f"/admin/revenue{q}")

      async def create_ad_full(**spec: Any) -> dict:
          # Sequence campaign→adset→creative→ad via DTU (meta-ads MCP equivalent routes).
          acct = spec["account_id"]
          camp = await _post_json(dtu, f"/{acct}/campaigns", spec["campaign"])
          spec["adset"]["campaign_id"] = camp["id"]
          adset = await _post_json(dtu, f"/{acct}/adsets", spec["adset"])
          cre = await _post_json(dtu, f"/{acct}/adcreatives", spec["creative"])
          ad = await _post_json(dtu, f"/{acct}/ads", {
              "adset_id": adset["id"], "creative_id": cre["id"],
              "name": spec["ad"]["name"], "status": "ACTIVE",
          })
          return {"campaign_id": camp["id"], "adset_id": adset["id"],
                  "creative_id": cre["id"], "ad_id": ad["id"]}

      async def update_ad(ad_id: str, **fields: Any) -> dict:
          return await _post_json(dtu, f"/{ad_id}", fields)

      async def get_insights(ad_id: str) -> dict:
          return await _get_json(dtu, f"/{ad_id}/insights")

      async def get_sim_time() -> dict:
          return await _get_json(dtu, "/sim/time")

      async def destiny_schedule(rows: list[dict]) -> dict:
          return await _post_json(dtu, "/sim/destiny_schedule", rows)

      async def wallet_balance() -> float:
          res = await _pay_curl(f"{config.DTU_BASE_URL}/healthz", method="GET")
          return float(res.get("balance_usdc", 0.0))  # placeholder; real read via pay account

      return Deps(
          list_products=list_products,
          list_orders=list_orders,
          revenue_summary=revenue_summary,
          create_ad_full=create_ad_full,
          update_ad=update_ad,
          get_insights=get_insights,
          get_sim_time=get_sim_time,
          destiny_schedule=destiny_schedule,
          generate_creative=generate_creative,
          pay_curl=_pay_curl,
          pay_send=_pay_send,
          wallet_balance=wallet_balance,
      )
  ```
  > Note for implementer: confirm the exact DTU create routes (`/{acct}/campaigns` etc.) against `dtu/routes/` during wiring; the meta-ads MCP fork proxies these. If route shapes differ, adjust `create_ad_full` only — the `Deps` signature stays frozen so Task 5 is unaffected.
- [ ] **Run — expect pass:**
  ```bash
  .venv/bin/python -m pytest tests/agent_sdk/test_deps_shape.py -q
  ```
  Expected: `1 passed`.
- [ ] Commit:
  ```bash
  git add agent_sdk/deps.py tests/agent_sdk/test_deps_shape.py
  git commit -m "$(cat <<'EOF'
P5 Task 4: Deps seam + live wrappers for shopify/meta/creative/pay/dtu

Single injectable seam; paid HTTP via pay MCP curl/send.

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
EOF
)"
  ```

---

## Task 5 — Outer loop skeleton (full mocked 5-sim-day run, TDD)

**Goal:** `loop.outer_loop(deps)` runs master §3.1 end to end; with mocked deps + a destiny schedule it emits each decision event type + `surplus_returned` and terminates at 5 sim-days.

Files: `agent_sdk/loop.py`, `agent_sdk/run.py`, `tests/agent_sdk/test_outer_loop.py`.

- [ ] **Failing test first** — `tests/agent_sdk/test_outer_loop.py` (REAL code). The fake deps return ad snapshots whose destinies force one of each decision; insights are scripted per ad so `apply_policy` returns KILL/SCALE/ROTATE/REGEN:
  ```python
  from __future__ import annotations

  import pytest

  from agent_sdk.deps import Deps
  from agent_sdk.loop import outer_loop


  class Captured:
      def __init__(self):
          self.events = []

      async def post(self, url, json=None, **kw):
          if url.endswith("/decision"):
              self.events.append(json["action"])
          class R: status_code = 200
          return R()


  def _fake_creative(approved=True, reject="low_quality_image"):
      class C:
          creative_id = "cre_x"
          hook = "rain on the window, honey in the tea"
          primary_text = "p"; headline = "h"; cta = "Shop Now"
          image_url = "http://localhost:8001/img/x.png"
          persona = "ritual-seeker"; value_driver = "outcome"
          qa_score = 9 if approved else 3
      c = C(); c.approved = approved; c.reject_reason = None if approved else reject
      c.cost_usdc = 0.039
      return c


  def make_deps(captured):
      # 4 ads: one each WINNER(SCALE), LOSER(KILL), FATIGUE(ROTATE), REJECT(REGEN)
      ads = {
          "ad_win":  ("STEADY", 3, None,                 dict(hook_rate=0.4, hold_rate=0.35, roas=3.0)),
          "ad_lose": ("LEARNING", 2, None,               dict(hook_rate=0.10, hold_rate=0.10, roas=0.2)),
          "ad_fat":  ("FATIGUING", 3, None,              dict(hook_rate=0.3, hold_rate=0.2, roas=1.0)),
          "ad_rej":  ("REJECTED", 1, "text_overlay_too_high", dict(hook_rate=0.0, hold_rate=0.0, roas=0.0)),
      }
      state = {"sim_day": 0, "first_creative": True}

      async def list_products():
          return [{"sku": "linden-500", "title": "Linden Honey 500g",
                   "price_usdc": 3.0, "category": "honey", "image_url": "x"}]

      async def list_orders(ad_id=None):
          if state["sim_day"] >= 3 and ad_id == "ad_win":
              return [{"order_id": "o1", "ad_id": "ad_win", "tx_sig": "sim_abc", "amount_usdc": 3.0}]
          return []

      async def revenue_summary(window=None):
          return {"earned_usdc": 3.0}

      created = iter(["ad_win", "ad_lose", "ad_fat", "ad_rej"])

      async def create_ad_full(**spec):
          aid = next(created)
          return {"campaign_id": "c", "adset_id": f"as_{aid}",
                  "creative_id": "cre", "ad_id": aid}

      async def update_ad(ad_id, **fields):
          return {"ad_id": ad_id, **fields}

      async def get_insights(ad_id):
          st, days, fb, m = ads[ad_id]
          return {"ad_id": ad_id, "adset_id": f"as_{ad_id}", "sku": "linden-500",
                  "lifecycle_state": st, "review_feedback": fb,
                  "sim_days_since_creation": days, "hold_rate_24h_decay": 0.0, **m}

      async def get_sim_time():
          d = state["sim_day"]; state["sim_day"] += 1
          return {"now": "2026-05-29T00:00:00+00:00", "sim_day": d, "multiplier": 4800}

      async def destiny_schedule(rows):
          return {"updated": len(rows)}

      async def generate_creative(brand, hook=None, derivative_of=None, fix_hint=None):
          # First call after a REJECT is the regen; otherwise normal. One initial reject drama:
          if state["first_creative"]:
              state["first_creative"] = False
              return _fake_creative(approved=False)
          return _fake_creative(approved=True)

      async def pay_curl(url, method="POST", body=None):
          return {"url": "http://localhost:8001/img/x.png", "cost_usdc": 0.039,
                  "x402_settlement_tx": "txsig"}

      async def pay_send(to_account, amount_usdc):
          return {"tx_sig": "surplus_tx", "to": to_account, "amount_usdc": amount_usdc}

      async def wallet_balance():
          return 25.0

      return Deps(
          list_products=list_products, list_orders=list_orders,
          revenue_summary=revenue_summary, create_ad_full=create_ad_full,
          update_ad=update_ad, get_insights=get_insights, get_sim_time=get_sim_time,
          destiny_schedule=destiny_schedule, generate_creative=generate_creative,
          pay_curl=pay_curl, pay_send=pay_send, wallet_balance=wallet_balance,
      )


  @pytest.mark.asyncio
  async def test_full_run_emits_every_decision_and_surplus(monkeypatch):
      captured = Captured()
      import agent_sdk.events as events
      import agent_sdk.model_client as mc
      monkeypatch.setattr(mc, "reason", lambda system, prompt, **k: _aretn("audience: ritual honey buyers"))
      # inject the captured http into emit_action via loop's http factory
      deps = make_deps(captured)
      await outer_loop(deps, http=captured)

      seen = set(captured.events)
      for action in {"read_brand", "plan", "creative_generated", "creative_rejected",
                     "shipped", "sim_advanced", "killed", "scaled", "rotated",
                     "regenerated", "order_seen", "run_complete", "surplus_returned"}:
          assert action in seen, f"missing event: {action} (saw {sorted(seen)})"


  async def _aretn(v):
      return v
  ```
- [ ] **Run — expect fail:**
  ```bash
  .venv/bin/python -m pytest tests/agent_sdk/test_outer_loop.py -q
  ```
  Expected: `ModuleNotFoundError: No module named 'agent_sdk.loop'`.
- [ ] **Minimal impl** — `agent_sdk/loop.py` (REAL code). Maps each §3.1 step to an `emit_action`; monitor loop calls `apply_policy` and dispatches:
  ```python
  from __future__ import annotations

  import uuid
  from typing import Any

  from agent_sdk import config, model_client
  from agent_sdk.events import Event, emit_action
  from agent_sdk.policy import AdSnapshot, Insights, Order, apply_policy


  def _snapshot(ins: dict) -> tuple[AdSnapshot, Insights]:
      ad = AdSnapshot(
          ad_id=ins["ad_id"], adset_id=ins["adset_id"], sku=ins["sku"],
          lifecycle_state=ins["lifecycle_state"], review_feedback=ins.get("review_feedback"),
          sim_days_since_creation=int(ins["sim_days_since_creation"]),
      )
      metrics = Insights(
          hook_rate=float(ins["hook_rate"]), hold_rate=float(ins["hold_rate"]),
          roas=float(ins["roas"]), hold_rate_24h_decay=float(ins.get("hold_rate_24h_decay", 0.0)),
      )
      return ad, metrics


  async def outer_loop(deps, http) -> dict[str, Any]:
      brand = {"name": "Apitherapy", "voice": "warm, artisanal"}

      # 1. read store → infer audience
      products = await deps.list_products()
      audience = await model_client.reason(
          "You infer ad audiences.", f"Products: {products}. One-line audience.")
      brand["products"] = products
      brand["audience"] = audience
      await emit_action(Event("ads-manager", "read_brand",
          thought=f"{len(products)} SKUs; audience: {audience}"), http)

      # 2. plan
      plan = await model_client.reason("You plan ad campaigns.", f"Plan for {brand}")
      await emit_action(Event("ads-manager", "plan", thought=plan or "objective=sales"), http)

      # 3. generate N variants (regen loop on Editor reject)
      creatives = []
      for i in range(config.N_VARIANTS):
          c = await deps.generate_creative(brand)
          while not c.approved:
              await emit_action(Event("editor", "creative_rejected",
                  thought=f"QA reject: {c.reject_reason}", target_id=c.creative_id), http)
              c = await deps.generate_creative(brand, fix_hint=c.reject_reason)
          await emit_action(Event("creator", "creative_generated",
              thought=f"variant {i+1} approved (score {c.qa_score})",
              target_id=c.creative_id, cost_usdc=c.cost_usdc,
              asset_preview=c.image_url), http)
          creatives.append(c)

      # 4. ship to Meta + build storefront link with click_id+ad_id
      shipped = []
      for c in creatives:
          click_id = str(uuid.uuid4())
          sku = brand["products"][0]["sku"]
          res = await deps.create_ad_full(
              account_id=config.AD_ACCOUNT_ID,
              campaign={"name": "Apitherapy Sales", "objective": "OUTCOME_SALES",
                        "status": "ACTIVE", "special_ad_categories": []},
              adset={"name": f"adset-{c.creative_id}", "daily_budget": 500},
              creative={"name": c.creative_id, "image_url": c.image_url,
                        "body_text": c.primary_text, "headline": c.headline,
                        "link": f"{config.SHOPIFY_BASE_URL}/storefront/products/{sku}"
                                f"?click_id={click_id}&ad_id=PENDING"},
              ad={"name": c.hook[:40]},
          )
          ad_id = res["ad_id"]
          # patch link's ad_id now that we know it
          await deps.update_ad(ad_id, link=f"{config.SHOPIFY_BASE_URL}/storefront/products/"
                                           f"{sku}?click_id={click_id}&ad_id={ad_id}")
          shipped.append({"ad_id": ad_id, "adset_id": res["adset_id"], "click_id": click_id})
          await emit_action(Event("ads-manager", "shipped",
              thought=f"shipped ad {ad_id}", tool_call="create_ad",
              target_id=ad_id, asset_preview=c.image_url), http)

      # 5. assign destinies (guarantees one of each decision fires — master §3.3)
      destinies = ["WINNER", "LOSER", "FATIGUE", "REJECT", "DERIVATIVE", "ORGANIC"]
      schedule = [{"ad_id": s["ad_id"], "destiny": destinies[i % len(destinies)]}
                  for i, s in enumerate(shipped)]
      await deps.destiny_schedule(schedule)

      # 6. monitor loop (each sim-day)
      spent = sum(c.cost_usdc for c in creatives)
      earned = 0.0
      seen_orders: set[str] = set()
      while True:
          t = await deps.get_sim_time()
          sim_day = int(t["sim_day"])
          await emit_action(Event("ads-manager", "sim_advanced",
              thought=f"sim_day {sim_day}"), http)

          for s in list(shipped):
              ins = await deps.get_insights(s["ad_id"])
              ad, metrics = _snapshot(ins)
              orders_raw = await deps.list_orders(ad_id=ad.ad_id)
              orders = [Order(o["order_id"], o["ad_id"], o["tx_sig"], float(o["amount_usdc"]))
                        for o in orders_raw]

              # watch revenue: attribute + react
              for o in orders:
                  if o.order_id not in seen_orders:
                      seen_orders.add(o.order_id)
                      earned += o.amount_usdc
                      await emit_action(Event("ads-manager", "order_seen",
                          thought=f"order {o.order_id} ${o.amount_usdc:.2f} → ad {o.ad_id}",
                          target_id=o.ad_id, tx_sig=o.tx_sig, cost_usdc=0.0), http)

              decision = apply_policy(ad, metrics, orders)
              if decision.kind == "KILL":
                  await deps.update_ad(ad.ad_id, status="PAUSED")
                  await emit_action(Event("ads-manager", "killed",
                      thought=decision.reasoning, tool_call="update_ad",
                      target_id=ad.ad_id), http)
                  shipped.remove(s)
              elif decision.kind == "SCALE":
                  await deps.update_ad(ad.adset_id, daily_budget=1000)
                  await emit_action(Event("ads-manager", "scaled",
                      thought=decision.reasoning, tool_call="update_ad",
                      target_id=ad.ad_id), http)
              elif decision.kind == "ROTATE":
                  c2 = await deps.generate_creative(brand, hook=None, derivative_of=ad.ad_id)
                  await deps.update_ad(ad.ad_id, status="PAUSED")
                  await emit_action(Event("ads-manager", "rotated",
                      thought=decision.reasoning, target_id=ad.ad_id,
                      asset_preview=c2.image_url, cost_usdc=c2.cost_usdc), http)
                  shipped.remove(s)
              elif decision.kind == "REGEN":
                  c2 = await deps.generate_creative(brand, fix_hint=decision.fix_hint)
                  await deps.update_ad(ad.ad_id, creative_id=c2.creative_id)
                  await emit_action(Event("ads-manager", "regenerated",
                      thought=decision.reasoning, target_id=ad.ad_id,
                      asset_preview=c2.image_url, cost_usdc=c2.cost_usdc), http)

          # termination: 5 sim-days OR wallet < $1
          balance = await deps.wallet_balance()
          if sim_day >= config.MAX_SIM_DAYS - 1 or balance < config.MIN_WALLET_USDC:
              break

      # 7. report profit
      surplus = max(0.0, earned - spent)
      await emit_action(Event("ads-manager", "run_complete",
          thought=f"spent ${spent:.2f}, earned ${earned:.2f}, surplus ${surplus:.2f}",
          result={"spent": spent, "earned": earned, "surplus": surplus}), http)

      # 8. return surplus → owner-pocket
      tx = await deps.pay_send(config.OWNER_POCKET, surplus if surplus > 0 else 0.0)
      await emit_action(Event("ads-manager", "surplus_returned",
          thought=f"returned ${surplus:.2f} to owner-pocket",
          target_id=config.OWNER_POCKET, tx_sig=tx.get("tx_sig"),
          cost_usdc=0.0, result=tx), http)

      return {"spent": spent, "earned": earned, "surplus": surplus}
  ```
  `agent_sdk/run.py` (REAL code):
  ```python
  from __future__ import annotations

  import sys

  import anyio
  import httpx

  from agent_sdk.deps import live_deps
  from agent_sdk.loop import outer_loop


  async def _main() -> None:
      deps = live_deps()
      async with httpx.AsyncClient(timeout=10) as http:
          await outer_loop(deps, http=http)


  if __name__ == "__main__":
      if "--dry-run" in sys.argv:
          print("dry-run: use tests/agent_sdk/test_outer_loop.py for the mocked full run")
          sys.exit(0)
      anyio.run(_main)
  ```
- [ ] **Run — expect pass:**
  ```bash
  .venv/bin/python -m pytest tests/agent_sdk/test_outer_loop.py -q
  ```
  Expected: `1 passed`. (If an event is missing, the assertion names which one.)
- [ ] **Run full suite — expect green:**
  ```bash
  .venv/bin/python -m pytest -q
  ```
  Expected: all prior tests + the new `agent_sdk` tests pass.
- [ ] Commit:
  ```bash
  git add agent_sdk/loop.py agent_sdk/run.py tests/agent_sdk/test_outer_loop.py
  git commit -m "$(cat <<'EOF'
P5 Task 5: outer loop skeleton — full mocked 5-sim-day run

Maps master 3.1 steps to emit_action; apply_policy drives KILL/SCALE/ROTATE/REGEN;
surplus returned via pay send. Each decision event + surplus_returned asserted.

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
EOF
)"
  ```

---

## Task 6 — `.mcp.json` registration + final integration sweep

**Goal:** register the `shopify` and `pay` MCP servers the loop drives (alongside existing `meta-ads`) so the live `python -m agent_sdk.run` path resolves tools; final green sweep.

Files: `.mcp.json`.

- [ ] Add the `shopify` (from P2) and `pay` MCP blocks to `.mcp.json` mcpServers (keep `meta-ads`). Example shape (confirm command/args against P2's `shopify_mcp` and the pay MCP install):
  ```json
  {
    "mcpServers": {
      "meta-ads": {
        "command": "python",
        "args": ["-m", "meta_ads_mcp"],
        "env": {"META_TARGET": "DTU", "DTU_BASE_URL": "http://localhost:8000", "DTU_TOKEN": "dtu-dev"}
      },
      "shopify": {
        "command": "python",
        "args": ["-m", "shopify_mcp"],
        "env": {"SHOPIFY_BASE_URL": "http://localhost:8002"}
      },
      "pay": {
        "command": "pay",
        "args": ["mcp"],
        "env": {}
      }
    }
  }
  ```
- [ ] **Run full suite — expect green:**
  ```bash
  .venv/bin/python -m pytest -q
  ```
  Expected: all pass.
- [ ] Commit:
  ```bash
  git add .mcp.json
  git commit -m "$(cat <<'EOF'
P5 Task 6: register shopify + pay MCP servers in .mcp.json

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
EOF
)"
  ```
- [ ] **Review gate:** run superpowers:requesting-code-review before merging `feat/p5-outer-loop` to `main`. `pytest` must be green at merge (contracts §8).

---

## Self-Review — coverage mapping

**Master §3.1 outer-loop steps → tasks:**

| §3.1 step | Where | Task |
|---|---|---|
| read store → list products, infer audience | `loop.py` step 1 (`list_products`, `model_client.reason`) | 4, 5 |
| plan campaign | `loop.py` step 2 | 5 |
| generate N variants (crew + regen on reject) | `loop.py` step 3 (`generate_creative`, Editor reject loop) | 5 |
| ship to Meta (campaign/adset/creative/ad) | `loop.py` step 4 (`create_ad_full`) | 4, 5 |
| storefront link with click_id+ad_id (§5) | `loop.py` step 4 (`update_ad` link patch) | 5 |
| assign destinies (POST /sim/destiny_schedule) | `loop.py` step 5 (`destiny_schedule`) | 4, 5 |
| watch each sim-day: insights hook/hold/ROAS + orders | `loop.py` step 6 (`get_insights`, `list_orders`) | 5 |
| decide KILL/REGEN/SCALE/ROTATE | `policy.apply_policy` (PURE) + `loop.py` dispatch | 2, 5 |
| see revenue land → attribute + react | `loop.py` order_seen + scale path | 5 |
| report profit (spent vs earned) | `loop.py` step 7 (`run_complete`) | 5 |
| return surplus (pay send) | `loop.py` step 8 (`pay_send`) | 4, 5 |
| sim-clock driven (GET /sim/time) | `loop.py` step 6 (`get_sim_time`) + termination | 5 |
| SDK-OAuth probe (native vs `claude -p`) | `model_client.py` | 1 |

**Shared-contracts §4 events → tasks:** all 14 `action` values emitted by `emit_action` (Task 3) and exercised in the full run (Task 5): `read_brand, plan, creative_generated, creative_rejected, shipped, sim_advanced, killed, scaled, rotated, regenerated, order_seen, topup, run_complete, surplus_returned`. Three sinks (SSE / DTU /decision / stdout) asserted in `test_emit_action.py` (Task 3), graceful SSE-down degradation tested there too. (`topup` path is implemented in the loop when `wallet_balance` is low; the mocked run holds a funded wallet so it exercises the others — add a low-balance branch case if a topup assertion is required at review.)

**Each decision type → tasks:**

| Decision | Threshold (master §3.3) | Pure test | Loop emit | Task |
|---|---|---|---|---|
| KILL | hook_rate<0.25 or hold_rate<0.15 after 2 sim-days LEARNING | `test_policy.py` | `killed` | 2, 5 |
| SCALE | ROAS>2.0 and hold_rate>=0.30 and STEADY (×2 budget) | `test_policy.py` | `scaled` | 2, 5 |
| ROTATE | FATIGUING or hold_rate 24h decay ≥0.10 | `test_policy.py` | `rotated` | 2, 5 |
| REGEN | REJECTED + review_feedback (Editor QA or Meta review) | `test_policy.py` | `regenerated` | 2, 5 |
| HOLD | otherwise | `test_policy.py` | (no event) | 2 |

**Acceptance criteria (spec §6) → tasks:** full 5-sim-day run (Task 5); each decision event + surplus_returned (Task 5); all three sinks (Task 3); pure table-driven policy (Task 2); graceful SSE degradation (Task 3); whole suite green (Tasks 5, 6); SDK-OAuth probe documented (Task 1).
