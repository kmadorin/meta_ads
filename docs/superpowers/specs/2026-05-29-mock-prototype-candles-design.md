# Mock Prototype — Self-Playing Candle-Ads Demo (static, self-contained)

**Date:** 2026-05-29
**Status:** Approved design (brainstorming gate passed). Implementation pending plan.
**Repo root:** `/Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/meta_ads`
**Launch brief:** `docs/superpowers/launch/launch-mock-prototype.md`
**Master design (real build):** `docs/superpowers/specs/2026-05-29-creative-roulette-cleaned-design.md`
**Frozen contracts:** `docs/superpowers/specs/2026-05-29-shared-contracts.md`

---

## 1. Purpose

A fully static, dependency-free, **self-playing demo** that LOOKS like the finished
Creative-Roulette product across all three surfaces. It serves three jobs:

1. **Insurance** — a guaranteed-to-play demo if the live build isn't finished on time.
2. **Video recording** material now.
3. **Visual design target** for the real UI phases (P2 storefront, P4 ads-manager, P6 cockpit) —
   mirror the markup so those phases can lift it.

Must open via `file://` or `python -m http.server`, run **offline** (no CDN), and be trivial to
screen-record.

## 2. Brand pivot — Yummi Candles

The master specs describe **Apitherapy honey**. The available real ad creatives
(`/Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/candle_ads`, scraped from the
Meta Ad Library on 2026-05-29) are **candle** ads. Decision: **pivot the mock to candles** so the
storefront, the ads, and the narrative are coherent. Specs remain the structural reference; the
demo is what gets filmed.

- **Demo store:** **Yummi Candles** (`yummicandles.com`) — chosen because it has 10 real creatives,
  a real product page, clear SKUs (slim pillar candles, gold/black lantern sets, 45 colors), and a
  crisp persona (weddings / galas / event planners).
- **Ad-variant image pool:** candle creatives spread across all four scraped advertisers
  (`yummi_candles`, `bigassluxuries`, `enchanted_wik_candle_co`, `high_heels_cartwheels`) — varied
  styling reads as "the agent generated N distinct variants." All previews render under one page
  identity (**Yummi Candles**); ad **copy/headlines are written fresh** in the agent's voice
  (per the creative-crew hook formulas), not the scraped copy (which names other brands).
- **Pricing:** USD (US brand), ~1:1 USDC. A cheap live-demo SKU (~$3 USDC) for the stage moment,
  mirroring the honey-jar pattern in the master design.
- **Persona × value-driver:** event planners / wedding hosts → occasion + identity drivers.

## 3. Surfaces — 3 files = 3 browser tabs

One self-contained HTML file per surface, living in `mock-prototype/`. Onboarding folds into the
cockpit (one continuous warm-palette flow), so 3 files map cleanly to the 3 real port-surfaces.

### 3.1 `agent.html` — cockpit (real analog: `:8501`)
Warm palette (Crimson Pro serif + IBM Plex sans/mono), reusing `dashboard-prototype/index.html` as
the visual starting point. Two phases in one flow:

- **Onboarding:** owner pastes store URL + a USDC budget, hits Go; a loader streams ✓ lines
  (read store · N SKUs · inferred audience · drafted plan).
- **Cockpit / Monitor:**
  - **Wallet panel** — balance, spend-by-category (image / ad-budget), revenue; **drops** on
    image-spend + topup, **rises** on the purchase; per-call cap.
  - **Crew panel** — Strategist / Creator / Editor live status (last fired, calls, cost).
  - **Current-thought ticker** — plain-English reasoning per outer-loop step (type-on animation).
  - **Ad grid** — variants with lifecycle state + **KILL / SCALE / REGEN / ROTATE** badges.
  - **Decision log** — streamed decisions.
  - **Profit card** (end) — spent $X · earned $Y · surplus $Z returned.

### 3.2 `storefront.html` — Shopify storefront (real analog: `:8002`)
Dawn-theme structure, skinned for Yummi Candles (elegant warm/dark candle aesthetic):

- Announcement bar → header with cart-count bubble → hero → 4-up product grid → footer.
- PDP: image gallery, title, price, variant selector, quantity stepper,
  **"Add to cart" (outlined) + "Buy it now" (filled)**, collapsible description, trust badge.
- Cart drawer slides in from the right.
- **Mock checkout:** one-page, left-column form + sticky right-column order summary. Payment
  section replaced by the Solana path: **"Pay with USDC (Solana)" → faked Solflare-connect modal
  OR a static Solana Pay QR image**, both faking a successful USDC purchase that the cockpit reacts
  to. (Pure mock — no chain calls.)
- **Catalog** (built from candle imagery): e.g. Slim Pillar Candle Set (12), Gold Lantern Set,
  Black Lantern Set, Taper Candles, Floating Candles. Live demo SKU: one item ~$3.00 USDC.

### 3.3 `ads-manager.html` — Meta Ads Manager mimic (real analog: `:8000/manager`)
Recognizably Facebook, stylized (not pixel-perfect). FB palette: canvas `#F0F2F5`, white cards,
text `#1C1E21`, muted `#65676B`, borders `#DADDE1`, Meta blue `#0866FF`, green Create.

- Account selector **`Yummi Candles (act_##########)`**; **Campaigns | Ad sets | Ads** tabs with a
  blue underline; per-row **Off/On** toggle; green **Create** button.
- **Delivery column** with colored status dot (🟢 Active / 🟢 Learning, 🔴 Rejected, ⚪ Off).
- Metric columns: **Results · Reach · Impressions · Cost per result · Amount spent · Purchase
  ROAS** (right-aligned numbers, "Purchases" descriptor under Results).
- **Ad preview cards** (Facebook feed anatomy): page avatar + "Yummi Candles" · "Sponsored" ·
  primary text · candle image · link bar with bold headline (left) + "Shop Now" (right) ·
  Like/Comment/Share footer.

## 4. Shared engine — `mock-prototype/shared/`

The whole prototype is driven from **one canned event log** so the render logic matches what the
real cockpit (P6) consumes.

- **`timeline.js`** — the canned **`emit_action` event log**, shaped exactly like shared-contracts
  §4 (`ts, agent, action, thought, tool_call, args, result, cost_usdc, tx_sig, asset_preview`).
  `action ∈ {read_brand, plan, creative_generated, creative_rejected, shipped, sim_advanced,
  killed, scaled, rotated, regenerated, order_seen, topup, run_complete, surplus_returned}`.
  ~40 events with sim-time timestamps mapping the §6 beat sheet. Single source of truth for all
  three surfaces. Ships as a JS array (no fetch needed for `file://`).
- **`director.js`** — sim-clock + a **play / pause / step / speed (0.5× / 1× / 2× / 4×)** control
  bar injected on every page. Maps sim-time → real time (≈90s at 1×). Broadcasts
  `{simTime, playing, speed}` over **BroadcastChannel**, with a **localStorage fallback** for late
  joiners; open tabs stay in lockstep. Each page renders all events with `ts <= simTime` and
  un-renders on rewind/step-back.
- **`render.js`** — per-surface reducers that consume the event stream and produce DOM state
  (cockpit panels, ads-manager rows/previews, storefront wallet hooks). Reusable by P6.
- **`director.css`** — control-bar styling + a base reset shared across surfaces.

**Sync caveat:** cross-tab sync is reliable when all three files are served from the same origin
via `python -m http.server`. Under raw `file://`, each surface still plays standalone, but
cross-tab sync may be unreliable (null origin) — the README recommends http.server for the synced
3-tab recording.

## 5. Assets — `mock-prototype/assets/`

Candle images copied from `candle_ads/` into the prototype (so it's self-contained and git-tracked):

- **~6 ad-variant creatives** spread across the four advertisers → rendered inside FB-feed preview
  cards in the ads manager and the cockpit ad grid.
- **Clean product shots** → storefront product grid + PDP gallery.
- One deliberately **weak creative** → Editor QA reject; one creative → **Meta reject → regenerated**
  (drives the two un-scriptable rejection beats).
- Static QR image for the Solana Pay path; faked Solflare modal (no real wallet).

## 6. The self-playing loop (maps master design §6)

A director replays a scripted timeline with play / pause / step / speed so the user can narrate:

1. Read store → infer audience → plan.
2. Crew generates N variants: Strategist hook → Creator image (wallet **drops** ~$0.039 each) →
   Editor QA **rejects 1 weak**.
3. Ship approved ads to Meta → ad-account topup (wallet **drops**). Ads "In review" → "Active".
4. Sim days play: one ad **Meta-rejected** → agent reads feedback → **REGEN**; one **loser** (low
   hook/hold-rate) → **KILL**; one **winner** (high ROAS) → **SCALE**.
5. **Customer buys a candle** (Solflare/QR mock) → wallet **rises**; agent's next poll attributes
   the order to the winning ad and scales it.
6. Run ends → **profit card** + surplus return.

## 7. Build & deliverable

- Build in a **git worktree `feat/mock-prototype`**, using parallel subagents per surface
  (`superpowers:using-git-worktrees` + `superpowers:dispatching-parallel-agents`).
- Apply the design skills: `claude-design-system-prompt`
  (`/Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/claude-design-system-prompt`),
  `document-skills:frontend-design`, gstack `/design-html` and `/design-shotgun` for exploration.
- **Self-contained, zero external deps** (inline/vendored CSS+JS, no CDN). Runs offline.
- **`mock-prototype/README.md`** — how to open it, how to drive the loop (controls + keyboard),
  how to screen-record the 90s arc, and the http.server note for synced tabs.
- QA each surface and the synced autoplay with gstack `/browse`.
- Commit on `feat/mock-prototype`; open a PR or merge per the user's preference.

## 8. Non-goals (YAGNI)

- No backend, no devnet, no real payments, no chain calls — everything canned/mocked.
- No real Solflare integration (faked modal), no real QR scanning (static image).
- Not pixel-perfect — recognizable and demo-pretty is the bar.
- No build tooling / bundler / framework — plain HTML + CSS + vanilla JS.

## 9. Decisions settled in brainstorming

| Decision | Choice |
|---|---|
| File structure | One file per surface (3 files; onboarding folds into cockpit) |
| Location | `mock-prototype/` in repo, built in a `feat/mock-prototype` worktree via subagents |
| Fidelity | Recognizable, stylized (not pixel-perfect) |
| Data driver | Canned `emit_action` event log (shared-contracts §4 shape) |
| Tab sync | Shared sim-clock, synced tabs (BroadcastChannel + localStorage) |
| Ad imagery | Real FB-library candle creatives in FB-feed preview cards |
| Brand | Candles — Yummi Candles demo store |
| Pricing | USD (~1:1 USDC), cheap ~$3 live-demo SKU |
