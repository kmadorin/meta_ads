# Creative Roulette — Cleaned Finale Design

> **Autonomous Facebook-ads agent for Shopify store owners.** Hand it a store URL and a USDC budget. It reads the store, generates ad creatives, ships them to Meta, watches performance, kills losers, scales winners, regenerates rejected ads — and earns back more than it spent. Every cent on-chain on Solana devnet.

**Date:** 2026-05-29
**Status:** Approved design. Supersedes the overengineered `2026-05-29-finale-prd.md` and `2026-05-28-agent-architecture-brainstorm.md` for scope. Those remain as reference for already-shipped backend details.
**Repo root:** `/Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/meta_ads`

---

## 1. The pitch (the judge narrative)

Backed by Motion's analysis of 5000+ Meta ads ($1B+ spend):

- **Winners are rare.** Only **5–8% of ads win**; roughly half die on arrival.
- **The only lever is volume + a relentless test/kill/scale loop.** Shipping more ads doesn't make any single ad better — it buys more chances at the rare winner.
- **The bottleneck is human production capacity.** Humans stall: they wait for the perfect creative, refuse to ship "losers," and burn out. Top teams aren't smarter — they "built a machine that keeps producing and launching without stalling out."

> **The autonomous agent IS that machine.** It ships volume, treats losers as cheap learning, catches and scales the rare winner, 24/7, without emotion. A Shopify owner hands it a budget and a store; it earns. Quote to use: *"Creative strategy is not prediction. It's building a machine that can test consistently so that when something hits, you can scale it."*

This directly answers the three judging criteria:
- **(a) Autonomous** — owner writes no scripts; agent decides what to make, ship, kill, scale, regenerate.
- **(b) Earns money** — real USDC revenue from customer purchases lands in the owner's wallet; surplus returned at end.
- **(c) Clear business use case** — Shopify store owner hires the agent to sell their goods via Meta ads.

---

## 2. Three money flows (Solana devnet, all real on-chain)

| # | Flow | Direction | Mechanism |
|---|---|---|---|
| ① | Creative generation | SPEND | Agent pays per image, x402 via pay.sh → `inference_proxy` ("every brain cycle on-chain") |
| ② | Ad placement | SPEND | Agent tops up Meta DTU ad-account wallet, x402 |
| ③ | Revenue | EARN | Customer buys honey via **Solflare browser wallet OR Solana Pay QR** → owner wallet (real testnet USDC) |
| ④ | Surplus return | RETURN | One `pay send` → owner-pocket at end of run |

Net result demoed on stage: **revenue > spend → profit returned to owner, proven on-chain.**

---

## 3. Agent architecture

### 3.1 Outer loop (Claude Agent SDK Python)

A thin, plain-English `while` loop a non-technical judge can follow. Sim-clock driven (5 sim-days ≈ 90s real at 4800×). Emits a structured event per step to the dashboard.

```
read store          → list products, infer audience
plan campaign       → objective, budget, angles
generate N variants → hand off to the creative crew (§3.2)
ship to Meta        → create campaign / ad sets / ads (Meta DTU via MCP)
watch (each sim-day)→ read insights: hook-rate, hold-rate, ROAS
decide              → KILL losers · REGEN rejected · SCALE winners · ROTATE fatigued
see revenue land    → attribute orders to ads, react
report profit       → spent vs earned
return surplus      → pay send to owner-pocket
```

**Why Claude Agent SDK over the existing Claude Code agent:** the outer loop is visible Python, prints each step in human words, emits per-step events for the dashboard, and reads as "an autonomous agent" rather than a chat REPL. Reference: the loop examples in `claude-agent-sdk-python/examples`.

**Probe at start of P5:** does `claude_agent_sdk` honor Claude Code OAuth (no API key)? If yes, native SDK. If not, wrap `claude -p` subprocess as the model client. (Inference *payment* is separate — agent's paid HTTP for images goes through pay.sh x402 to `inference_proxy`.)

### 3.2 Creative crew — 3 specialized sub-agents, each with a skill

The crew enacts the videos' craft. Each agent loads a skill file (markdown playbook packed from the transcripts). This multi-agent split is the differentiator: a real crew, not one prompt.

| Agent | Role | Skill content (from videos) |
|---|---|---|
| **Strategist** | Picks angle → persona × value-driver → curiosity-gap hook. Enforces Hook→Story→CTA. Specifies a distinct opening visual per variant. | Hook = 90% of effort; don't reveal product in sec 1; persona/value-driver matrix (pain / identity / outcome / occasion); the "distinct visual in first 3–5s = a real variation" rule. |
| **Creator** | Generates the ad image. **Pays per image via x402** → `inference_proxy`. | Bright/natural lighting, UGC-but-elevated aesthetic, product visible in first 2s and throughout. |
| **Editor** | QA gate. Scores each creative on the 12-point checklist; **rejects weak ones before ship**; checks compliance. Reject → Strategist regenerates with a fix angle. | 12-point "perfect ad" checklist; KPI literacy; FTC disclaimer requirement. |

**Two rejection sources** drive the autonomy drama: (1) Editor's internal QA reject, (2) Meta DTU's review reject (`review_feedback`). Both make the agent read feedback it has never seen and regenerate — un-scriptable.

### 3.3 Decision signals — Motion KPI hierarchy

Trust **hook-rate + hold-rate + ROAS**; distrust CTR ("trash traffic"). The DTU `insights_sampler` is extended to emit hook-rate and hold-rate alongside existing metrics.

| Decision | Trigger (signal) |
|---|---|
| KILL | low hook-rate / hold-rate after the learning window |
| SCALE | high ROAS + healthy hold-rate on a STEADY ad (×2 budget) |
| ROTATE | FATIGUING lifecycle or hold-rate decay |
| REGEN | ad REJECTED (Editor QA or Meta review) → read feedback, regenerate |

---

## 4. The three judge-facing surfaces

Three browser tabs = three recognizable worlds = "the agent operates across real surfaces." Both new UIs are read-only / simple polling pages reading existing backends. Built with the frontend-design / design-html skills.

### 4.1 Shopify storefront (`:8002`) — where revenue happens

Dawn-theme structure, skinned for Apitherapy (amber-on-cream, serif heading + sans body):
- Announcement bar → header with cart-count bubble → hero → 4-up product grid → footer.
- PDP: image gallery, title, price, variant selector (500g/1000g), quantity stepper, **"Add to cart" (outlined) + "Buy it now" (filled)** pair, collapsible description, PDO trust badge.
- Cart drawer slides in from the right.
- One-page checkout: left-column form steps + sticky right-column order summary. **The Payment section is replaced** by the Solana path: "Pay with USDC (Solana)" → **Solflare browser connect + sign** OR **Solana Pay QR**. Order total shown in RSD with USDC conversion.

**Catalog (verified real SKUs):**

| Product | Variant | Price (RSD) | ~USDC |
|---|---|---|---|
| Propolis Tincture 30% 10ml | 10ml | 300 | ~$2.80 |
| Bee Pollen 1000g | 1000g | 2000 | ~$18.20 |
| Bee Bread (Perga) 10g | 10g | 1200 | ~$10.90 |
| Linden Honey Fruška Gora | 500g / 1000g | 600 / ~1200 | ~$5.50 / ~$10.90 |

Pad the grid with 2–4 plausible Serbian honey types (Acacia/Bagrem, Sunflower/Suncokret, Meadow/Livadski) if needed. Live demo SKU: **1 jar Linden Honey 500g for ~$3.00 USDC** (rounded for narrative).

**Backend (Shopify DTU):** products, orders, attribution_clicks, webhooks. Sim order trickle (Poisson, tied to winning ads). Real-purchase override: when an on-chain tx confirms, attribute the order to the currently-highest-ROAS ad. Ad creative `link` carries `?click_id=&ad_id=` so clicks join to orders.

**Checkout paths (both):**
- **Solflare browser:** detect `window.solflare`, `signAndSendTransaction` (devnet USDC transfer to owner wallet), post `tx_sig` back, server confirms via reference-pubkey poll.
- **Solana Pay QR:** `solana:<owner>?amount=&spl-token=<USDC_MINT>&reference=<REF>&label=Apitherapy&memo=ad_<AD_ID>`; server polls `getSignaturesForAddress(REF)`. Shared reference → both paths land in the same poll.

### 4.2 Meta Ads Manager mimic (`:8000/manager`) — proof the ads exist

Read-only, FB-styled view rendered from DTU data (campaigns / ad sets / ads / insights). Recognizably Ads Manager, not pixel-perfect.

Highest-signal trio to nail: **account selector showing `Apitherapy (act_##########)`**, the **Campaigns | Ad sets | Ads** tabs with a blue underline, and the **Delivery column with a colored status dot** (🟢 Active, 🟢 Learning, 🔴 Rejected, ⚪ Off / Paused). Plus:
- Green **Create** button; per-row **Off/On** toggle; Name cell with a creative thumbnail + status dot.
- Metrics columns: **Results · Reach · Impressions · Cost per result · Amount spent · Purchase ROAS** (right-aligned numbers, secondary descriptor under Results like "Purchases").
- **Ad preview card** (Facebook feed anatomy): page avatar + name, "Sponsored", primary text, the AI-generated image, link bar with bold headline (left) + CTA button "Shop Now" (right), Like/Comment/Share footer.
- Palette: canvas `#F0F2F5`, white cards, text `#1C1E21`, muted `#65676B`, borders `#DADDE1`, Meta blue `#0866FF`, green Create.

Polls DTU every ~1–2s so judges watch statuses flip (In review → Active → Learning → Paused/Rejected) and ROAS climb live.

### 4.3 Agent cockpit (`:8501`) — proof of autonomy

The existing HTML prototype's Monitor screen, wired to live data:
- **Wallet panel:** balance, spend-by-category (image / ad-budget), **revenue** (rises on purchase), per-call cap.
- **Crew panel:** Strategist / Creator / Editor live status (last fired, calls, cost).
- **Current-thought ticker:** the agent's plain-English reasoning per outer-loop step (type-on animation).
- **Ad grid:** variants with lifecycle state + KILL / SCALE / REGEN / ROTATE badges.
- **Profit card** at end: spent $X, earned $Y, surplus $Z returned.
- **Pay Debugger** link → `http://127.0.0.1:1402/` (from `pay --debugger`), every x402 settle live.

Event source: each `emit_action(...)` from the outer loop writes to the dashboard SSE channel + DTU `decision_log`.

---

## 5. Build map

### Reuse (already shipped, 111 tests green — do not rebuild)
DTU API + `/topup` x402 (verified on devnet), image-gen path, pay.sh MCP (wallet / signing / x402 client / `pay send`), meta-ads MCP fork (37 tools, DTU-patched), lifecycle FSM, `insights_sampler`, `review_feedback`, the HTML prototype.

### Phases

| Phase | What | Worktree | Tool |
|---|---|---|---|
| **P0 pre-flight** | `insights_sampler` emits hook-rate + hold-rate; light destiny schedule (guarantees one of each decision type fires in a run); minor fixes. Keep `pytest` green. | seq | Claude Code |
| **P1 inference_proxy** | x402-gated image generation via pay.sh on `:8001` (refactor `image_proxy`). Images only — no video. SHA256 cache. | [A] | Claude Code |
| **P2 Shopify DTU + storefront + checkout** | Backend (products/orders/attribution/sim-trickle) + Dawn-skinned storefront UI + Solflare + Solana Pay QR checkout → owner wallet. New `shopify_mcp` (list_products, get_product, list_orders, get_order, get_revenue_summary, get_attribution). | [B] | Claude Code / Codex |
| **P3 creative crew + skills** | Strategist / Creator / Editor sub-agents + 3 skill `.md` files packed from the video transcripts. Creator pays per image via x402. | [C] | Claude Code |
| **P4 Meta Ads Manager UI** | Read-only FB-styled mimic on DTU data at `:8000/manager` (or `:8003`). | [D] | Claude Code + frontend-design |
| **P5 outer SDK loop** | Plain-English Claude Agent SDK loop, sim-clock driven, emits events. Integrates P1–P4. SDK-OAuth probe first. | seq | Claude Code |
| **P6 agent cockpit** | Wire prototype Monitor to live data (wallet / crew / thought / ad-grid / profit / pay-debugger). | seq | Claude Code + design-html |
| **P7 rehearse** | 3 full runs; record backup video; narration cues. | seq | — |

**Critical path:** P0 → (P1 · P2 · P3 · P4 fan out in parallel worktrees) → P5 → P6 → P7. The two new UIs sit off the critical path.

### Cut from the overengineered PRD
guard_mcp, Langfuse, video generation, the "one env var flips to real Meta/Shopify" claim, single-app side-by-side owner/manager views, real Shopify OAuth, complex destiny machinery (a light schedule is enough).

---

## 6. Demo arc (90s, three tabs open)

| t | Beat | Tab | What fires |
|---|---|---|---|
| 0:00 | "Apitherapy sells honey. They want customers. Watch the agent with a USDC budget." | Cockpit | Wallet balance shown |
| 0:05 | Paste `apitherapy.rs` → Go | Cockpit | Agent reads store: 4 SKUs, infers audience |
| 0:15 | Crew generates N variants: Strategist hooks → Creator images (wallet drops per x402) → Editor QA rejects 1 weak | Cockpit | Creative crew loop; x402 image settles |
| 0:35 | Ships approved ads; tops up ad account (x402, wallet drops) | Ads Manager | create_campaign/adset/ad; statuses appear "In review" → "Active" |
| 0:45 | Sim runs 4800×. One ad Meta-rejected → agent reads feedback, regenerates. One loser (low hook/hold-rate) → KILL. Winner (high ROAS) → SCALE | Ads Manager + Cockpit | lifecycle FSM; KILL/SCALE/REGEN decisions stream |
| 1:00 | Customer buys honey — Solflare browser sign **or** QR scan → real testnet USDC → owner wallet | Storefront | Solana devnet tx; wallet ticker **rises** |
| 1:10 | Agent's next poll sees revenue, attributes to winning ad, scales it | Cockpit | reaction to a tx that didn't exist at start |
| 1:25 | Run ends. Profit card: spent $X, earned $Y, surplus $Z → owner-pocket (on-chain) | Cockpit | `pay send` surplus return |

**Autonomy proofs (layered, un-scriptable):** (1) live plain-English reasoning, (2) wallet drops on spend / rises on revenue, (3) two reject sources → regenerate with fix, (4) real purchase → reaction depends on a tx created live, (5) volume + kill/scale = the Motion thesis enacted on stage.

**Backup plan:** live purchase fails → confederate scans QR with a pre-funded wallet. RPC down → Surfpool local validator. SDK loop hangs → fall back to existing `agent/run.sh` Claude Code agent.

---

## 7. Port allocation

| Service | Port | Status |
|---|---|---|
| Meta DTU API + Ads Manager UI | 8000 (`/manager`) | API shipped; UI = P4 |
| inference_proxy | 8001 | refactor P1 |
| Shopify DTU + storefront | 8002 | new P2 |
| Agent cockpit (HTML) | 8501 | wire P6 |

---

## 8. Open items to resolve during implementation

- **SDK OAuth probe** (P5): native `claude_agent_sdk` vs `claude -p` subprocess client.
- **Ads Manager UI host:** serve from DTU at `:8000/manager` vs standalone `:8003`. Default: DTU-served.
- **Token estimation for x402 image quote:** fixed per-image price (~$0.039) is enough; no pre-flight token counting needed for images-only.
- **Wallet topology:** collapse owner/treasury per the pay.sh findings (owner wallet both spends and receives customer revenue for a cleaner surplus narrative).
