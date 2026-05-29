# Phase P5 — Outer Agent Loop (Claude Agent SDK)

**Date:** 2026-05-29
**Status:** Spec for implementation. Sequential phase; depends on P1 + P2 + P3 merged.
**Repo root:** `/Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/meta_ads`
**Master design:** `docs/superpowers/specs/2026-05-29-creative-roulette-cleaned-design.md` (§3.1 outer loop, §3.3 KPI signals, §6 demo)
**Shared contracts:** `docs/superpowers/specs/2026-05-29-shared-contracts.md` (this phase **OWNS §4 events**; **consumes** §2 inference_proxy, §3 DTU, §5 shopify, §6 creative_crew)

---

## 1. Goal

Build the visible, plain-English **outer agent loop** that ties the whole system together: it reads a Shopify store, infers an audience, plans a campaign, drives the creative crew to make N ad variants, ships approved ads to Meta DTU, assigns sim-destinies, then runs a sim-clock-driven monitor loop that KILLs / SCALEs / ROTATEs / REGENs ads on Motion KPI signals, watches revenue land, terminates after 5 sim-days (or wallet < $1), reports profit, and returns surplus to the owner-pocket — emitting one structured event per action to **all three sinks** (dashboard SSE, DTU `/decision`, stdout).

This is the phase that makes the demo (§6) read as "an autonomous agent" rather than a chat REPL. The loop must be legible Python a non-technical judge can follow when printed to a terminal.

This spec maps directly to master §3.1:

```
read store          → list products (shopify MCP list_products), infer audience
plan campaign       → objective, budget, angles
generate N variants → creative_crew.generate_creative (§6)
ship to Meta        → create campaign / ad sets / ads (meta-ads MCP), link=storefront?click_id=&ad_id=
assign destinies    → DTU POST /sim/destiny_schedule
watch (each sim-day)→ read insights (hook_rate / hold_rate / ROAS), read orders (shopify)
decide              → KILL · SCALE · ROTATE · REGEN · HOLD (apply_policy, PURE)
see revenue land    → attribute orders to ads, scale attributed ad
report profit       → spent vs earned
return surplus      → pay send to owner-pocket
```

---

## 2. Scope

In scope:
- A new Python package `agent_sdk/` containing the outer loop, the `emit_action` event sink, the **pure** decision function `apply_policy`, the SDK/CLI model-client adapter, and thin async wrappers around each external dependency (shopify MCP, meta-ads MCP, creative_crew, inference_proxy via pay, DTU sim/insights routes, pay `send`).
- A **SDK-OAuth probe** (Task 1) that decides whether to use the native `claude_agent_sdk` (Claude Code OAuth, no API key) or wrap `claude -p` as a subprocess model client. The chosen branch is documented in the plan and reflected in `agent_sdk/model_client.py`.
- A dry-run / integration test that runs a full 5-sim-day loop against **mocked** MCPs + creative_crew and asserts emission of each decision event type plus `surplus_returned`.

Out of scope (non-goals):
- **No new UI.** The dashboard `GET /api/timeline` SSE endpoint is owned by P6. P5 only **POSTs / pushes** events to it (HTTP). If P6 has not merged yet, the SSE sink degrades gracefully (logs a warning, keeps running) so P5 is independently testable.
- **No real Meta / Shopify.** Everything goes through the DTU mocks and the shopify_mcp on `:8002`. No real ad accounts, no real OAuth to Meta/Shopify.
- **No changes to DTU, inference_proxy, shopify_mcp, or creative_crew internals.** Those are consumed as-is per contracts §2/§3/§5/§6. If a contract is wrong, that is a coordination event — flag it, do not silently patch.
- **No new on-chain primitives.** All paid HTTP reuses the pay MCP `curl` tool and the existing x402 wire (contracts §1). Surplus return is one `pay send`.

---

## 3. Inputs (dependencies consumed)

### 3.1 Shopify DTU + MCP (contracts §5) — service on `:8002`
- `shopify_mcp` tools: `list_products()`, `get_product(sku)`, `list_orders(since?, ad_id?)`, `get_order(id)`, `get_revenue_summary(window?)`, `get_attribution(ad_id)`.
- Storefront product link shape the loop must build for each ad's creative `link`:
  `http://localhost:8002/storefront/products/<sku>?click_id=<UUID>&ad_id=<AD_ID>`.
- Order rows carry `tx_sig` (`sim_` prefix for sim orders, real devnet sig for live), and join to ads via `ad_id`.

### 3.2 Meta DTU + meta-ads MCP (master §5 reuse) — service on `:8000`
- meta-ads MCP (server name `meta-ads` in `.mcp.json`): `create_campaign`, `create_adset`, `create_ad_creative`, `create_ad`, `update_ad`, `get_insights`.
- DTU sim routes: `GET /sim/time` → `{now, sim_day, multiplier}`; `POST /sim/destiny_schedule` (contracts §3) → body `[{"ad_id", "destiny"}, ...]`.
- DTU insights: `GET /{ad_id}/insights` returns `ctr`, `roas`, `impressions`, `conversions`, `spend_cents`, **`hook_rate`**, **`hold_rate`** (contracts §3) and inserts a snapshot on every poll.
- DTU lifecycle states (read via `get_insights` / ad rows): `PENDING_REVIEW → ACTIVE → LEARNING → STEADY → FATIGUING`, or `REJECTED` with `review_feedback` ∈ {`text_overlay_too_high`, `low_quality_image`, `prohibited_claim`} (see `dtu/lifecycle.py`, `dtu/review_feedback.py`).
- DTU decision sink: `POST /decision` requires `{action, reasoning}` (`target_id` optional) — see `dtu/routes/decision_log.py`.

### 3.3 inference_proxy (contracts §2) — service on `:8001`
- Consumed **indirectly** via creative_crew's Creator. The outer loop does not call `/v1/images/generate` directly; it calls `generate_creative`. (Direct image gen only appears if the loop needs a manual regen image, which it delegates to creative_crew via `fix_hint`.)

### 3.4 creative_crew (contracts §6) — Python package `creative_crew/`
- `async def generate_creative(brand, hook=None, derivative_of=None, fix_hint=None) -> Creative`.
- `Creative = {creative_id, hook, primary_text, headline, cta, image_url, persona, value_driver, qa_score, approved, reject_reason, cost_usdc}`.
- The outer loop owns the **regenerate loop**: if `approved == False`, re-call `generate_creative(..., fix_hint=reject_reason)`.

### 3.5 pay MCP (contracts §1, §7)
- All paid HTTP via pay MCP `curl` (`pay --account shopify_owner curl <url>`), never a hand-rolled httpx 402 client.
- Surplus return: one `pay send` from `shopify_owner` → `owner-pocket`.
- Wallet balance read for termination + topup decisions.
- Wallets (contracts §7): `shopify_owner` (signer + revenue receiver), `dtu-treasury` (ad topup settle), `inference-treasury` (image settle), `owner-pocket` (surplus destination). Addresses/mint/feePayer/network read from `.env` + `~/.config/pay/accounts.yml`; never invented.

### 3.6 Claude Agent SDK
- `claude_agent_sdk` (pip `claude-agent-sdk`, Python 3.10+, CLI bundled). NOT yet in `requirements.txt` — P5 adds it.
- Native pattern: `from claude_agent_sdk import query, ClaudeAgentOptions`; `async for message in query(prompt=..., options=ClaudeAgentOptions(system_prompt=..., max_turns=..., mcp_servers={...}, allowed_tools=[...]))`. In-process MCP via `create_sdk_mcp_server` + `@tool`. Tool naming `mcp__<alias>__<tool>`.
- Auth is the open question (master §8, contracts probe): does the SDK honor Claude Code OAuth with no `ANTHROPIC_API_KEY`? Resolved by Task 1.

---

## 4. Outputs (deliverables)

### 4.1 `agent_sdk/` package
The outer loop, runnable as `python -m agent_sdk.run` (live) and importable for tests. Exact file structure in §5.

### 4.2 `emit_action` — the event emitter (this phase OWNS contracts §4)
One function, called on **every** outer-loop action, writes the §4 event to **all three sinks**:

```json
{
  "ts": "<iso8601>",
  "agent": "ads-manager | strategist | creator | editor",
  "action": "<action enum>",
  "thought": "<plain-english reasoning, may be empty>",
  "tool_call": "<tool name or null>",
  "args": { },
  "result": { },
  "cost_usdc": 0.0,
  "tx_sig": "<sig or null>",
  "asset_preview": "<image url or null>"
}
```

`action` ∈ `read_brand, plan, creative_generated, creative_rejected, shipped, sim_advanced, killed, scaled, rotated, regenerated, order_seen, topup, run_complete, surplus_returned`.

Three sinks (contracts §4):
1. **Dashboard SSE** — `POST` the event JSON to the dashboard timeline ingress (`http://localhost:8501/api/timeline`, owned by P6). On connection failure: log warning, continue (P5 must run without P6).
2. **DTU `/decision`** — `POST http://localhost:8000/decision` with `{action, target_id, reasoning}` mapped from the event (`reasoning = thought` or a synthesized line; `action`/`target_id` from the event). `reasoning` is required by the route, so `emit_action` must always supply a non-empty reasoning string.
3. **stdout** — one plain-English line (the legible terminal view), e.g. `[sim_day 2] KILL ad_120... — hook_rate 0.18 < 0.25 after LEARNING window`.

### 4.3 `apply_policy` — the PURE decision function (the most important testable unit)
```python
def apply_policy(ad: AdSnapshot, insights: Insights, orders: list[Order]) -> Decision
```
No I/O. Deterministic. Returns a `Decision` (one of KILL / SCALE / ROTATE / REGEN / HOLD + target + reasoning). Unit-tested table-driven against the §3.3 thresholds (concrete values in the plan).

### 4.4 The event stream
The ordered sequence of §4 events a full run emits — at minimum one of each: `read_brand`, `plan`, `creative_generated`, `creative_rejected`, `shipped`, `sim_advanced` (×N), `killed`, `scaled`, `rotated`, `regenerated`, `order_seen`, `topup` (when balance low), `run_complete`, `surplus_returned`.

---

## 5. File structure (exact paths)

```
agent_sdk/
  __init__.py
  run.py              # entrypoint: python -m agent_sdk.run; builds brand, runs outer_loop()
  loop.py             # outer_loop(deps): the §3.1 while-loop, sim-clock driven
  policy.py           # apply_policy(ad, insights, orders) -> Decision  (PURE; AdSnapshot/Insights/Order/Decision dataclasses + thresholds)
  events.py           # emit_action(event) -> writes 3 sinks; Event dataclass + action enum
  model_client.py     # SDK-OAuth adapter chosen in Task 1 (native query() OR claude -p subprocess); reason() helper for brand inference / plan text
  deps.py             # Deps dataclass: thin async wrappers (shopify, meta, creative, pay, dtu) — the seam the test mocks
  config.py           # ports, wallet account names, thresholds import, URLs from .env
docs/superpowers/specs/2026-05-29-phase-p5-outer-loop-spec.md   # this file
docs/superpowers/plans/2026-05-29-phase-p5-outer-loop-plan.md   # the plan
tests/agent_sdk/
  __init__.py
  test_policy.py          # table-driven KILL/SCALE/ROTATE/REGEN/HOLD
  test_emit_action.py     # asserts all 3 sinks written (HTTP mocked)
  test_outer_loop.py      # full mocked 5-sim-day run: each decision event + surplus_returned fires
```

`requirements.txt` gains `claude-agent-sdk` (version pinned in plan after probe).
`.mcp.json` gains the `shopify` and `pay` MCP server blocks the loop drives (alongside existing `meta-ads`).

---

## 6. Acceptance criteria

A reviewer runs `pytest tests/agent_sdk/ -q` and `python -m agent_sdk.run --dry-run` (mocked deps) and observes:

1. **Full 5-sim-day loop completes** end to end against mocked MCPs + creative_crew with no exceptions, terminating on the 5-sim-day condition.
2. **At least one of each decision event** is emitted in a single run: `killed`, `scaled`, `rotated`, `regenerated` — driven by the destiny schedule (master §3.3: a light destiny schedule guarantees one of each fires). Plus `read_brand`, `plan`, `creative_generated`, `creative_rejected`, `shipped`, `sim_advanced`, `order_seen`.
3. **`emit_action` writes all three sinks** — the test asserts the SSE POST, the DTU `/decision` POST, and the stdout line all occur for a given event (HTTP mocked, stdout captured).
4. **`surplus_returned` fires** at run end with a `pay send` to `owner-pocket` and a `tx_sig` in the event; `run_complete` reports `spent`, `earned`, `surplus`.
5. **`apply_policy` is pure and table-driven-tested**: KILL / SCALE / ROTATE / REGEN / HOLD each have passing cases at their thresholds (and just outside them).
6. **Graceful degradation**: with the SSE sink unreachable (P6 not running), the loop still completes and the other two sinks still receive events.
7. `pytest` (whole suite) stays green.

A reviewer also confirms the **SDK-OAuth probe** (Task 1) is documented: which branch (native SDK vs `claude -p` subprocess) was chosen and why, reflected in `agent_sdk/model_client.py`.

---

## 7. Non-goals (explicit)

- No new UI, no dashboard rendering work (P6).
- No real Meta or Shopify integration; DTU + shopify_mcp mocks only.
- No edits to DTU / inference_proxy / shopify_mcp / creative_crew internals.
- No new x402 endpoints or wallet topology changes.
- No video; images only (via creative_crew → inference_proxy).

---

## 8. References

- Master §3.1 (outer loop pseudocode), §3.3 (KPI decision table), §6 (demo arc & autonomy proofs).
- Contracts §1 (x402 wire / pay MCP curl), §2 (inference_proxy), §3 (DTU insights/destiny/top_ad), §4 (emit_action schema — owned here), §5 (shopify), §6 (creative_crew), §7 (wallets).
- Existing port-over source: `agent/system_prompt.md` (decision rules), `agent/run.sh` (launch pattern).
- `dtu/lifecycle.py`, `dtu/review_feedback.py`, `dtu/routes/decision_log.py`, `dtu/routes/sim.py` (state machine + sinks the loop reads/writes).

---

## SDK-OAuth probe result (Task 1)

**Date:** 2026-05-29 · **Decision: Branch A — native `claude_agent_sdk.query()`.**

`claude_agent_sdk` (v0.2.87) honors Claude Code OAuth with **no `ANTHROPIC_API_KEY`** on this
machine. The bundled CLI authenticates via Claude Code's own OAuth credentials, so the outer
loop uses the native `query()` path. `model_client.reason(...)` dispatches to `_reason_native`
by default (`MODEL_CLIENT_MODE="native"`); the `claude -p` subprocess branch (`_reason_subprocess`)
is retained as a documented fallback selectable via `AGENT_MODEL_MODE=subprocess`.

Probe A (native SDK, key unset) — **PASS**:

```
$ env -u ANTHROPIC_API_KEY .venv/bin/python - <<'PY'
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
NATIVE_OK: pong
```

Probe B (`claude -p` subprocess) — not needed; Branch A passed. The subprocess client stays in
`model_client.py` as the fallback.
