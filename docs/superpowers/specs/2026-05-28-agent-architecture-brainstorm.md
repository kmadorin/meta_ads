# Agent architecture brainstorm — Creative Roulette finale

> Captures the "how do we actually build the autonomous agent" deep-think from 2026-05-28 chat.
> Companion to `2026-05-29-finale-prd.md` §1.5. Not yet a final spec — open questions remain at end.
> Continue brainstorming tomorrow.

**Date:** 2026-05-28
**Author / interlocutor:** Kirill + Claude
**Status:** brainstorm, not committed plan
**Inputs:**
- `2026-05-29-finale-prd.md` (full finale PRD, see §1.5 for pay.sh swap)
- `dashboard-prototype/index.html` (current 5-screen mockup)
- `roulette_prd.md` (original Round 3 design)
- Round 4 findings (pay.sh end-to-end x402 settlement verified on Solana devnet)

---

## 1. The questions we're chewing on

1. How surface "all agents" (ad manager + sub-agents) + agent wallet in dashboard UI?
2. Are agents just LLM/image calls via pay, or something more?
3. Do we write the agentic loop ourselves, or use Claude Code / Claude Agent SDK / Google ADK?
4. Would switching to Google ADK (https://adk.dev/) better prove "real agent" to judges?
5. How do we simulate agent behavior during demo so judges believe the autonomy claim?
6. Is "$5 budget, maximize sales in Shopify via FB ads" the right goal? Long-running enough? Will Claude Code / SDK harness be enough?

---

## 2. Harness choice — recommendation: Claude Agent SDK Python

| Option | Time cost | Long-running | "Real agent" credibility | Notes |
|---|---|---|---|---|
| **Claude Code interactive** (`pay claude`) | 0h | OK | medium — feels REPL, not headless | Drop-in works today. Risk: judges see chat, not agent. |
| **Claude Agent SDK Python** ⭐ | ~3h | yes | **high — code-level orchestration visible** | Outer loop we control. Each step = SDK call w/ tools. |
| Google ADK | ~5h | yes | high — Google branding | Defaults to Gemini, no OAuth shell for it, dependency churn, 5h hackathon kills it. |

### Why NOT switch to Google ADK

- **ADK doesn't prove autonomy by itself.** Judges trust autonomy + irreversible money action + visible reasoning, not framework brand. Pay debugger showing 30 real devnet settles beats "we use Google ADK."
- **ADK default = Gemini.** We have working Claude OAuth + Codex OAuth shells (verified `claude -p` and `codex exec`). No Gemini OAuth shell. Switching = API key cost + losing our $0 inference path.
- **5h hackathon adoption = high risk.** Learning curve, new tracing stack, debugging unknowns. Claude Agent SDK is closer to mental model we already have.
- **ADK is best when:** multi-agent coordination is non-trivial (e.g. supervisor + critic + worker). Our case is one ad manager + 3 internal sub-calls inside Creative MCP. Doesn't need ADK.

### Why Claude Agent SDK Python over Claude Code interactive

- We need **outer-loop control** (sim-clock pacing, SSE emission to dashboard per step, bounded turns).
- Interactive Claude Code can't easily emit structured per-step events for the dashboard timeline.
- "Code-level orchestration" is the visual proof: judges see Python that calls SDK in a loop, not a chat session.

### Open question

- Does `claude_agent_sdk` Python package honor `ANTHROPIC_API_KEY` AND Claude Code OAuth (`CLAUDE_CODE_OAUTH_TOKEN` or similar)? If yes → $0 inference. If no → fall back to shelling `claude -p` from inside SDK tool wrappers.
- **Probe at start of Phase 1D.** Decision branch:
  - SDK respects OAuth → use SDK natively.
  - SDK only takes API key → wrap `claude -p` subprocess as a "client adapter" the SDK can use.

---

## 3. Loop architecture

```python
# agent_sdk/ads_manager.py — outer orchestration

import asyncio
from claude_agent_sdk import query, ClaudeAgentOptions

async def ads_manager_loop(brief: str, budget_usdc: float):
    state = AgentState(budget_usdc=budget_usdc)
    emit("agent_started", brief=brief, budget=budget_usdc)

    while not state.terminal():
        sim = await fetch_sim_time()
        signals = await fetch_signals(sim.sim_day)   # insights, orders, balance

        # Each "step" = one Claude reasoning pass with tools
        async for event in query(
            prompt=build_step_prompt(state, signals),
            options=ClaudeAgentOptions(
                model="claude-sonnet-4-6",
                mcp_servers={
                    "pay": {...},
                    "meta-ads": {...},
                    "shopify": {...},
                    "creative": {...},
                },
                max_turns=8,        # bounded per-step to prevent runaway
                allowed_tools=[...],
            ),
        ):
            if event.type == "assistant_text":
                emit("thought", text=event.text, agent="ads-manager")
            if event.type == "tool_call":
                emit("tool", name=event.name, args=event.args, agent="ads-manager")
            if event.type == "tool_result":
                emit("tool_result", name=event.name, result=event.result)

        state.update_from_loop(events)
        await wait_for_next_sim_day(sim)   # 18s real = 1 sim-day @ 4800x
```

### Key properties

- **Outer loop = Python code.** Sim-clock-driven (5 sim-days = 90s real). Emits SSE events to dashboard. We own pacing.
- **Inner step = Claude Agent SDK `query()`.** Claude reads signals, decides, calls tools. Bounded `max_turns=8` per step prevents runaway.
- **All paid HTTP = pay MCP `curl` tool.** Wallet x402 settles transparently. Agent code never imports anthropic/openai SDK.
- **Sub-agents = MCP tools that internally fan out.** Creative MCP's `generate_creative()` runs Strategist → Creator → Editor internally as 3 LLM calls + 1 image call, all via inference proxy via pay.

### Long-running viability check

- 90s real = 5 sim-days @ 4800x
- 1 outer step per sim-day = 5 steps min, ~10-15 with mid-day signals
- Each step: ~8 tool calls (read insights, decide, ship/kill/scale, log) ≈ 5-8s Claude wall time
- Claude Sonnet 4.6 turn latency: 3-8s
- Context per step: ~5k tokens input, 1k output

Total: 5 sim-days × 15 steps × 5s = ~75s real Claude time. Sim sleeps fill remainder. **Fits 90s demo window.**

Context budget: 5 steps × 6k tokens = 30k. Sonnet 4.6 handles 200k. Plenty of room.

### Risks

- **Outer step too slow → demo overruns.** Mitigation: parallelize within step (creative-mcp emit + meta-ads create_ad concurrent).
- **SDK retry loops on x402 402 response.** Mitigation: x402 settled via pay MCP `curl` which is non-streaming, ~3s typical. Tested in this chat.
- **Claude SDK packaging churn.** Mitigation: pin version at phase start, lock requirements.txt.

---

## 4. Goal prompt — "$5 budget, maximize sales"

User likes this framing. Stronger than original `$50 / ZenWick / US women 28-45`. Money-making + autonomous + measurable.

### Proposed system prompt skeleton

```
You are an autonomous Facebook-ads agent. You have $5 USDC in your wallet on Solana devnet.

Goal: maximize sales revenue in the connected Shopify store using Meta ads.

Tools at your disposal:
- pay.curl — paid HTTP for any endpoint. Settles USDC from your wallet automatically.
- shopify.list_products / list_orders / get_revenue_summary / get_attribution
- meta-ads.create_campaign / create_adset / create_ad / get_insights / update_ad (kill/scale/rotate)
- creative.generate_creative — internally runs strategist + image gen + editor judge
- get_sim_time — sim runs at 4800x; 5 sim-days in ~90s real

Operating rules:
- You decide when to ship, kill, scale, rotate. No human-in-the-loop within budget.
- Read insights every sim-day. Apply:
  - KILL if CTR < 0.5% after 2 sim-days in LEARNING
  - SCALE (×2 budget) if lifecycle STEADY and ROAS > 2.0 and CTR ≥ 1.5%
  - ROTATE (regenerate derivative) on FATIGUE or CTR-decay > 15%/24h
  - REGENERATE on REJECTED (read review_feedback, address the issue)
- Stop when wallet hits $0 USDC, or after 5 sim-days.
- At end: send any USDC surplus to owner-pocket via `pay.send`.

You are not asked for permission. Act.
```

### Budget viability at $5

| Spend | Amount |
|---|---|
| 5 creatives × $0.045 (strategist + creator + editor) | $0.225 |
| ad-budget topup (lowered from $25) | $2-3 |
| regen-on-reject (1) | $0.045 |
| fatigue-rotate (1) | $0.045 |
| **Total agent spend** | **~$3** |
| Customer revenue (sim + real) | $3-6 |
| Surplus return | $3-8 |

$5 budget works. Pre-fund $5 USDC + 0.05 SOL devnet. Agent never needs more during run.

---

## 5. Demo autonomy proofs

User's deep concern: "how to show agent actually decides?"

Layer these proof devices so judges can't dismiss as scripted:

| Device | What judges see | Why it proves autonomy |
|---|---|---|
| **1. Visible reasoning** | Each step Claude's `assistant_text` streams to dashboard "Current thought" panel | Text is generated live; can't be scripted |
| **2. Wallet ticker** | Balance USDC drops per decision, drops big on $5 topup, rises on customer purchase | Agent literally puts money on line |
| **3. Reject + regen surprise** | Destiny forces one ad → REJECTED with synthesized feedback text. Agent reads feedback, decides to regen, picks fix angle | Decision text is LLM-generated from feedback agent has never seen |
| **4. Guard mid-demo cap-tighten** | Owner runs `curl /guard/cap_per_hour 0.01` live. Next agent inference > $0.01 denied. Dashboard toast. | Agent adapts to external constraint change without script |
| **5. Real audience purchase** | QR scan → testnet USDC tx → balance jumps → agent's NEXT poll sees revenue, scales attributed ad | Reaction depends on tx that didn't exist when agent started |
| **6. Sim speed dropdown (bonus)** | Owner cranks 1x/100x/4800x mid-run, agent keeps deciding | Proves reactive vs scripted |

---

## 6. Dashboard UI updates (changes to `dashboard-prototype/index.html`)

Current prototype:
- 5 screens (Onboard → Plan → Review → Monitor → Done)
- Monitor screen has Activity panel + Guardrails panel + ad grid
- Wallet shown as chip in topbar only
- Shows ONE agent; sub-agents invisible

### Required additions

#### 6.1 New: "Agents" panel on Monitor screen

```html
<article class="panel agents-panel">
  <header class="panel-head"><h3>Agents</h3><p>Live status of every agent on the run.</p></header>
  <ul class="agent-list">
    <li class="agent running" data-agent="ads-manager">
      <span class="dot"></span>
      <div class="name">Ad Manager</div>
      <div class="status">Reading insights · Day 3</div>
      <div class="cost">$2.84 spent</div>
    </li>
    <li class="agent idle" data-agent="strategist">
      <span class="dot"></span>
      <div class="name">Strategist</div>
      <div class="status">Last fired 14s ago</div>
      <div class="cost">5 calls · $0.025</div>
    </li>
    <li class="agent idle" data-agent="creator">
      <span class="dot"></span>
      <div class="name">Creator</div>
      <div class="status">Last fired 14s ago</div>
      <div class="cost">5 calls · $0.195</div>
    </li>
    <li class="agent idle" data-agent="editor">
      <span class="dot"></span>
      <div class="name">Editor</div>
      <div class="status">Rejected 1, approved 5</div>
      <div class="cost">6 calls · $0.006</div>
    </li>
    <li class="agent blocked" data-agent="guard">
      <span class="dot"></span>
      <div class="name">Guard</div>
      <div class="status">Last block: hourly cap</div>
      <div class="cost">3 blocks today</div>
    </li>
  </ul>
</article>
```

#### 6.2 New: "Current thought" live ticker (above Activity panel)

```html
<section class="thought-pane">
  <span class="label">Ad Manager thinking</span>
  <p class="thought-text" id="liveThought">
    CTR on Hook B dropping 18%/24h since hour 14. Pattern matches FATIGUE not noise.
    Generating derivative.
  </p>
</section>
```

Updates every outer-loop step. Type-on / fade animation. Source: each Claude `assistant_text` event from SDK stream.

#### 6.3 Upgrade: wallet panel (topbar chip → full panel on Monitor)

- Big USDC balance (live read via pay MCP `get_balance` polling)
- Spend-by-category bars: ad-budget / inference / image
- Per-call cap (`--yolo-upto` value)
- Treasury allowlist count
- Solana address with copy + Solana explorer link
- Spent / cap progress bar

#### 6.4 New: Pay Debugger embed

Side button "Open Payment Debugger" → opens `http://127.0.0.1:1402/` (set by `pay --debugger`) in modal/iframe or new tab. Shows every x402 settle live for judges.

#### 6.5 Upgrade: Activity feed — agent attribution

- Each row gets `data-agent="ads-manager|strategist|creator|editor|guard"`
- Color-coded per agent (palette TBD)
- Click row → expand panel showing tool_call + args + tx_sig + Solana explorer link

#### 6.6 New: Sim speed dropdown + pause

Topbar control on Monitor screen:
- Options: 1x / 100x / 4800x / 14400x
- POST to `/sim/clock` on change
- Pause button → halts sim clock + agent loop

---

## 7. Spending control vs ows policy (recap from finale PRD §1.5)

OWS dropped. Replacement layers:

| Layer | Mechanism | Drama level |
|---|---|---|
| Per-call cap | `pay --yolo-upto $X` (verified) | rejection message visible |
| Session total | wallet balance hard cap (pre-fund $5) | ticker depletes; empty = stops |
| Audit trail | `pay --debugger` PDB UI on `:1402` | judges see every settle live |
| Allowlist + cap-tighten | **optional `guard` MCP** (~1h, ~80 LOC FastMCP) | mid-demo block toast |

Session-total budget flag does NOT exist in pay (source TODO confirms). Wallet balance is hard cap.

---

## 8. Concrete next-step menu

Roughly ordered by dependency:

1. **Scaffold inference_proxy** — `claude -p` (Anthropic-shape) + `codex exec` (OpenAI-shape) shell upstreams, x402-gated per `2026-05-29-finale-prd.md §1.5` wire requirements (`extra.feePayer`, dual `amount`/`maxAmountRequired`, dual-header). Image gen behind API key or placeholder. ~2h.
2. **Build Creative MCP** — wraps Strategist (claude haiku) + Creator (Gemini Flash Image) + Editor (claude haiku judge) as one `generate_creative()` tool. Internally calls inference_proxy via pay. ~1h.
3. **Build Claude Agent SDK outer loop** — sim-clock-driven, SSE-emitting per `§3` architecture. Probe SDK OAuth path at start (open question). ~2h.
4. **Wire dashboard** — agents panel, current-thought ticker, wallet panel upgrade, pay debugger embed, activity feed attribution, sim speed dropdown. ~2h.
5. **Optional guard MCP** — allowlist + cap + cap-tighten drama. ~1h.
6. **Rehearse demo** — 3 full runs minimum, record backup, narrate cues. ~2h.

Total ~10h. Tight but doable across worktrees per existing phase plan in finale PRD §7.

---

## 9. Open questions for tomorrow

### Architecture

- Does `claude_agent_sdk` Python package respect Claude Code OAuth tokens (no API key needed)? → **Probe first thing.** Determines whether SDK is drop-in or needs subprocess wrapper.
- Does SDK emit `assistant_text` events incrementally so we can stream "current thought" to dashboard? Or only at turn end?
- Does SDK handle MCP tool calls with returns >10s (x402 settle on slow facilitator) gracefully? Or does it timeout?
- Can SDK pause and resume mid-loop? (We need to `await wait_for_next_sim_day()` between outer steps.)

### Goal + economics

- Confirm $5 budget hits all demo beats. Should ad-budget topup be $2 or $3 (vs original $25)?
- If real customer purchase totals > $5 ad spend, surplus return is large enough to feel meaningful?
- Should we expose budget to agent dynamically ("you now have $X left") so it adapts?

### Sim + autonomy

- Destiny schedule — should one ad fail to settle for `pay --yolo-upto` reason mid-run, forcing agent to escalate? Adds another autonomy proof.
- Live customer override attribution: when real testnet tx lands, attribute to currently-highest-ROAS ad? Or randomize for honesty?
- Should guard MCP be on the path by default, or only enable for the cap-tighten moment?

### Dashboard

- Side-by-side Owner view + Ads-Manager view from original PRD §7.3 still in scope? Or cut to single Owner view to focus polish?
- Pay Debugger — embed iframe (always visible side panel) vs modal vs separate tab? Iframe is more theatrical but eats screen real estate.
- Sub-agent attribution colors — confirm with `claude-design-system-prompt` palette.
- Streamlit `dashboard/` directory — when to decommission? Sequenced with Phase 1C merge per existing plan.

### Real-mode flip claim

- Original PRD claims `META_TARGET=REAL` and `SHOPIFY_TARGET=REAL` env flips swap DTUs for real APIs. With pay.sh swap, does this still hold? Verify that:
  - `pay curl` against real Meta Marketing API works (Meta is not x402-gated; pay should just pass through HTTP without the 402 retry path).
  - Same for real Shopify Admin API.
- If it doesn't, weaken pitch claim from "one env var" to "agent + tool surface is unchanged; only the URLs swap."

### Tomorrow's first decisions

1. SDK probe — `pip install claude-agent-sdk` + can we authenticate with Claude OAuth? Answer dictates Phase 1D shape.
2. Confirm agents panel + current-thought ticker as Phase 1C scope additions vs cut.
3. Confirm guard MCP go/no-go for the cap-tighten drama moment.
4. Confirm $5 budget topup amount vs $2 or $3 — what feels most credible in demo narration.

---

## 10. Files referenced

- `2026-05-29-finale-prd.md` — finale PRD (read §1.5 first for pay.sh swap context)
- `dashboard-prototype/index.html` — current 5-screen mockup (Monitor screen is the demo's main stage)
- `dtu/x402_asgi.py` — x402 middleware (already wired for facilitator)
- `dtu/routes/topup.py` — credits on-chain settled amount, default $5
- `agent/system_prompt.md` — existing Round 3 system prompt (to port to SDK)

---

## End

Resume tomorrow at §9 "Open questions for tomorrow." First task: SDK OAuth probe.
