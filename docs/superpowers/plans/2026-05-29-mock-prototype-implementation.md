# Mock Prototype — Self-Playing Candle-Ads Demo — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A static, dependency-free, self-playing 3-tab demo (cockpit + Shopify storefront + Meta Ads Manager) for a candle store (Yummi Candles), driven by one canned `emit_action` event log and synced across tabs by a shared sim-clock.

**Architecture:** One self-contained HTML file per surface in `mock-prototype/`. A shared engine (`timeline.js` = canned event log, `director.js` = sim-clock + controls + cross-tab sync, `director.css` = control bar) is the only cross-surface contract. Each surface owns its render code inline and subscribes to the Director. No backend, no build tooling, no CDN — plain HTML/CSS/vanilla JS, runs offline (`file://` per-surface; `python -m http.server` for synced tabs).

**Tech Stack:** HTML5, CSS3, vanilla ES6 JS, BroadcastChannel + localStorage (tab sync). Design skills for the visual layer: `claude-design-system-prompt`, `document-skills:frontend-design`, gstack `/design-html`, `/browse` for QA.

**Spec:** `docs/superpowers/specs/2026-05-29-mock-prototype-candles-design.md`

---

## Testing approach (read first)

This is a static front-end demo — there is **no pytest harness**. "Verify" steps mean:
1. Open the file (`file://…` or via `python -m http.server 8080` in `mock-prototype/`).
2. Check the **browser console for zero errors**.
3. Assert visible state in the **console** using documented globals/DOM hooks (exact commands given per task).
4. Screenshot with gstack `/browse` for visual acceptance.

The cross-surface contracts (Director API §, event schema §, catalog schema §) are the lock-ins — get those exactly right and the three surfaces integrate without rework.

---

## File structure

```
mock-prototype/
  README.md               # how to open, drive, record (Task 9)
  agent.html              # onboarding + cockpit  (real analog :8501)  (Task 6)
  storefront.html         # Yummi Candles shop    (real analog :8002)  (Task 7)
  ads-manager.html        # Meta Ads Manager mimic (real analog :8000) (Task 8)
  shared/
    timeline.js           # window.TIMELINE, window.SIM, window.CATALOG, window.CREATIVES (Task 3,4)
    director.js           # window.Director — clock, controls, cross-tab sync (Task 5)
    director.css          # control-bar + base reset (Task 5)
  assets/
    ads/ad-01.jpg … ad-06.jpg   # candle ad creatives (Task 2)
    products/p-01.jpg …         # clean product shots (Task 2)
    qr.png                      # static Solana Pay QR (Task 2)
    avatar.png                  # Yummi Candles page avatar (Task 2)
```

**Dependency graph:** Task 0 → 1 → 2 → (3, 4) → 5 → **(6 ∥ 7 ∥ 8 fan out in parallel)** → 9.
Tasks 3 & 4 are pure data and can be done together. Task 5 is the Director. Tasks 6/7/8 each consume the frozen contracts and can be built by parallel subagents in the worktree.

---

## CONTRACT A — Event schema (`window.TIMELINE`)

Array of events, shaped per shared-contracts §4, ordered by `ts` (seconds, float, 0–90):

```js
{
  ts: 4.0,                       // sim-seconds from run start
  agent: "strategist",           // "ads-manager" | "strategist" | "creator" | "editor"
  action: "creative_generated",  // see enum below
  thought: "Wedding planners…",  // plain-English reasoning (may be "")
  tool_call: "generate_image",   // tool name or null
  args: { /* action-specific */ },
  result: { /* action-specific */ },
  cost_usdc: 0.039,              // wallet delta OUT (>=0)
  revenue_usdc: 0.0,             // wallet delta IN  (>=0)  [extension for the mock]
  tx_sig: null,                  // sig string or null
  asset_preview: "assets/ads/ad-01.jpg"  // image url or null
}
```

`action ∈ { read_brand, plan, creative_generated, creative_rejected, shipped, sim_advanced, killed, scaled, rotated, regenerated, order_seen, topup, run_complete, surplus_returned }`.

**Per-action payloads (the fields surfaces read):**

| action | key `args`/`result` fields |
|---|---|
| `read_brand` | `result.products:int, result.audience:str` |
| `plan` | `result.objective:str, result.budget_usdc:num, result.n_variants:int` |
| `creative_generated` | `result.ad`: `{ad_id, creative_id, headline, primary_text, cta, image, persona, value_driver, qa_score, approved:true}` |
| `creative_rejected` | `result.ad`: same shape, `approved:false, reject_reason:str` |
| `shipped` | `result.ad_ids:[str], result.campaign:str` (sets each ad status → `In review`) |
| `topup` | `result.account:str` (cost_usdc = topup amount) |
| `sim_advanced` | `result.day:int, result.insights:[{ad_id, status, results, reach, impressions, cpr_usdc, spend_usdc, roas, hook_rate, hold_rate}]` |
| `killed` / `scaled` / `rotated` / `regenerated` | `args.ad_id:str`, `result.reason:str`; `regenerated` also `result.ad`(new creative) + `result.fix_hint:str` |
| `order_seen` | `result.order_id:str, result.ad_id:str, result.sku:str` (revenue_usdc set) |
| `run_complete` | `result.spent_usdc, result.earned_usdc, result.surplus_usdc` |
| `surplus_returned` | `result.to:str` (cost_usdc = surplus; tx_sig set) |

`status ∈ { "In review", "Active", "Learning", "Rejected", "Off", "Paused" }`.

## CONTRACT B — Director API (`window.Director`)

```js
Director.init({ durationSec: 90 });        // reads window.TIMELINE; injects control bar
Director.onTick(fn);                       // fn(state); called every animation frame + on seek
// state = { simTime:number, events:Event[], playing:boolean, speed:number, day:number }
//   events = all TIMELINE entries with ts <= simTime (ascending)
Director.play(); Director.pause(); Director.togglePlay();
Director.step(+1);  Director.step(-1);     // jump to next/prev event ts
Director.setSpeed(x);                       // 0.5 | 1 | 2 | 4
Director.seek(simTime);                     // absolute scrub
Director.reset();                           // simTime = 0
```

Each surface calls `Director.init()` once, then `Director.onTick(render)` and rebuilds its view from `state.events` (idempotent reducer — safe to re-run every frame). Cross-tab sync is internal to the Director (CONTRACT C).

## CONTRACT C — Cross-tab sync

- Channel name: `BroadcastChannel('creative-roulette')`. Message: `{type:'clock', simTime, playing, speed, day, originId}`.
- **Last-interacted tab is leader.** Any `play/pause/step/setSpeed/seek` makes the current tab the leader; while playing, the leader broadcasts the `clock` message at ~10 Hz (every animation frame is fine). Follower tabs apply received `simTime`/`playing`/`speed` and do **not** advance their own clock.
- **localStorage mirror:** leader also writes `localStorage['cr-clock'] = JSON.stringify(msg)` on each broadcast; a tab opened late reads it on `init` to catch up. (BroadcastChannel may be unreliable on `file://`; localStorage `storage` events are the fallback.)
- `originId` = a per-tab random id generated at `init` from `crypto.randomUUID()` (avoids a tab reacting to its own echo).

---

## Task 0: Worktree + scaffold

**Files:**
- Create dir: `mock-prototype/`, `mock-prototype/shared/`, `mock-prototype/assets/{ads,products}`

- [ ] **Step 1: Create the worktree**

Use `superpowers:using-git-worktrees`. Branch `feat/mock-prototype` off `main`. All subsequent work happens in that worktree.

- [ ] **Step 2: Scaffold directories**

```bash
mkdir -p mock-prototype/shared mock-prototype/assets/ads mock-prototype/assets/products
```

- [ ] **Step 3: Add a placeholder so the dir is tracked, commit**

```bash
printf '# Mock Prototype\n\nSee plan: docs/superpowers/plans/2026-05-29-mock-prototype-implementation.md\n' > mock-prototype/README.md
git add mock-prototype/README.md
git commit -m "chore(mock): scaffold mock-prototype directory"
```

---

## Task 1: Inspect & select source ad copy/images

**Files:**
- Read-only: `/Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/candle_ads/*`

- [ ] **Step 1: List every candle image + read every ad.txt**

```bash
find /Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/candle_ads -iname '*.jpg' | sort
for f in /Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/candle_ads/*/ad.txt; do echo "== $f =="; cat "$f"; done
```

- [ ] **Step 2: Pick the demo store + curate**

Decide and write down (in a scratch comment, finalized in Task 2):
- **Store = Yummi Candles** (`yummicandles.com`). Persona: wedding/event planners.
- **6 ad-variant images** spanning all 4 advertisers (varied styling = "N distinct variants"). Note which one will be the **Editor-rejected weak** creative and which will be the **Meta-rejected → regenerated** one.
- **4–5 clean product shots** for the storefront grid/PDP (prefer the cleanest `yummi_candles/img_*.jpg`).

Expected: a written shortlist of exact source paths → target filenames. No commit (notes only).

---

## Task 2: Copy & normalize assets

**Files:**
- Create: `mock-prototype/assets/ads/ad-01.jpg`…`ad-06.jpg`, `mock-prototype/assets/products/p-01.jpg`…, `assets/avatar.png`, `assets/qr.png`

- [ ] **Step 1: Copy the curated images into the prototype**

Copy the 6 chosen ad images → `assets/ads/ad-01.jpg`…`ad-06.jpg` and the product shots → `assets/products/p-01.jpg`… (use `cp`, exact source paths from Task 1). Keep filenames sequential and stable — `timeline.js` references them.

- [ ] **Step 2: Add a page avatar + a Solana Pay QR placeholder**

- `assets/avatar.png` — a simple circular candle/flame mark for the FB page avatar. Generate a tiny solid-color PNG with a flame glyph, or crop a clean product shot. Must be square.
- `assets/qr.png` — a static QR-looking image (any placeholder QR PNG). It only needs to *look* like a Solana Pay QR; it is never scanned.

- [ ] **Step 3: Verify assets load**

```bash
cd mock-prototype && ls -1 assets/ads assets/products assets/*.png
```
Expected: 6 ad images, ≥4 product images, `avatar.png`, `qr.png`.

- [ ] **Step 4: Commit**

```bash
git add mock-prototype/assets
git commit -m "feat(mock): vendor curated candle ad + product images"
```

---

## Task 3: Catalog + creatives data (`timeline.js` part 1)

**Files:**
- Create: `mock-prototype/shared/timeline.js`

- [ ] **Step 1: Write the catalog + creatives + SIM config**

```js
// shared/timeline.js — single source of truth for all three surfaces.
// Part 1: static data (catalog, creatives, sim config). Part 2 (Task 4) appends TIMELINE.

window.SIM = {
  store: "Yummi Candles",
  domain: "yummicandles.com",
  ad_account: "act_4417026318",
  durationSec: 90,
  startBalanceUsdc: 20.00,
  currency: "USDC",
};

// Storefront catalog (USD ~1:1 USDC). Live-demo SKU is the cheap one.
window.CATALOG = [
  { sku: "SLIM-PILLAR-12", title: "Slim Pillar Candles — Set of 12", price_usdc: 39.00,
    image: "assets/products/p-01.jpg", category: "Pillar Candles",
    description: "Twelve slim pillar candles in 45 colors. Long burn, soft flicker — the centerpiece for weddings and galas." },
  { sku: "GOLD-LANTERN", title: "Gold Lantern Set", price_usdc: 58.00,
    image: "assets/products/p-02.jpg", category: "Lanterns",
    description: "Intricate gold lanterns that turn any tablescape into an event." },
  { sku: "BLACK-LANTERN", title: "Black Lantern Set", price_usdc: 54.00,
    image: "assets/products/p-03.jpg", category: "Lanterns",
    description: "Matte black lanterns for modern, dramatic receptions." },
  { sku: "TAPER-CANDLE", title: "Taper Candles — Box of 24", price_usdc: 3.00,
    image: "assets/products/p-04.jpg", category: "Taper Candles",
    description: "Classic dripless tapers. The live-demo favorite." },  // ← stage SKU (~$3)
];

// Ad creatives the crew "generates". ad_id is the join key across surfaces.
// destiny drives the demo beats. One is editor-rejected; one is meta-rejected→regenerated.
window.CREATIVES = {
  "ad_1001": { ad_id:"ad_1001", creative_id:"cr_01", image:"assets/ads/ad-01.jpg",
    headline:"Your Reception, Reimagined", cta:"Shop Now",
    primary_text:"Event planners are quietly switching to this. 45 colors, one unforgettable glow. ✨",
    persona:"Wedding planner", value_driver:"occasion", qa_score:9, destiny:"WINNER" },
  "ad_1002": { ad_id:"ad_1002", creative_id:"cr_02", image:"assets/ads/ad-02.jpg",
    headline:"The Tablescape Secret", cta:"Shop Now",
    primary_text:"Hosts keep getting asked where the candles are from. Here's the answer. 🔥",
    persona:"Luxe host", value_driver:"identity", qa_score:8, destiny:"STEADY" },
  "ad_1003": { ad_id:"ad_1003", creative_id:"cr_03", image:"assets/ads/ad-03.jpg",
    headline:"Buy Candles Now!!!", cta:"Shop Now",
    primary_text:"Best candles. Great price. Buy today!!!",
    persona:"(generic)", value_driver:"price", qa_score:4, destiny:"REJECT_EDITOR",
    reject_reason:"Hook reveals product in second 1; no curiosity gap; salesy. Score 4/10 — below ship gate." },
  "ad_1004": { ad_id:"ad_1004", creative_id:"cr_04", image:"assets/ads/ad-04.jpg",
    headline:"Galas Don't Glow Themselves", cta:"Shop Now",
    primary_text:"The difference between a nice event and an unforgettable one is the lighting. 🕯️",
    persona:"Event decorator", value_driver:"outcome", qa_score:8, destiny:"LOSER" },
  "ad_1005": { ad_id:"ad_1005", creative_id:"cr_05", image:"assets/ads/ad-05.jpg",
    headline:"Sponsored by Every Wedding Board on Pinterest", cta:"Shop Now",
    primary_text:"You've seen these. Now you can have them. Lighting up real weddings nationwide.",
    persona:"Bride-to-be", value_driver:"identity", qa_score:7, destiny:"REJECT_META",
    reject_reason:"" },
  // Regenerated replacement for the Meta-rejected ad_1005:
  "ad_1006": { ad_id:"ad_1006", creative_id:"cr_06", image:"assets/ads/ad-06.jpg",
    headline:"The Glow Every Wedding Is Copying", cta:"Shop Now",
    primary_text:"Soft, flickering, photogenic. The candles real planners reach for first. 🕯️",
    persona:"Bride-to-be", value_driver:"identity", qa_score:9, destiny:"WINNER_2" },
};
```

- [ ] **Step 2: Verify it parses**

Open a scratch HTML or run in browser console after `<script src="shared/timeline.js">`:
```js
console.log(window.CATALOG.length, Object.keys(window.CREATIVES).length, window.SIM.store);
```
Expected: `4 6 "Yummi Candles"`. Zero console errors.

- [ ] **Step 3: Commit**

```bash
git add mock-prototype/shared/timeline.js
git commit -m "feat(mock): catalog + creatives + sim config data"
```

---

## Task 4: The canned event log (`timeline.js` part 2)

**Files:**
- Modify: `mock-prototype/shared/timeline.js` (append `window.TIMELINE`)

- [ ] **Step 1: Append the event log mapping the 90s beat sheet**

Append to `timeline.js`. Wallet math is fixed and consistent: start $20.00; image gen 6×$0.039=$0.234; ad topups $8.00; revenue $42.00 across orders; profit card spent ≈ $8.23, earned $42.00, surplus $33.77 returned. (`C` is a local helper for brevity.)

```js
// Part 2: the canned emit_action event log (ordered by ts). One source of truth.
const C = window.CREATIVES;
window.TIMELINE = [
  { ts:0.5, agent:"ads-manager", action:"read_brand",
    thought:"Reading yummicandles.com — pulling products and inferring who buys them.",
    tool_call:"read_store", args:{url:"yummicandles.com"},
    result:{products:4, audience:"Wedding & event planners, luxe hosts (US, 25–55)"},
    cost_usdc:0, revenue_usdc:0, tx_sig:null, asset_preview:null },
  { ts:2.5, agent:"ads-manager", action:"plan",
    thought:"Objective: Sales. I'll test 5 angles across persona × value-driver and let data pick winners.",
    tool_call:"plan_campaign", args:{},
    result:{objective:"Sales", budget_usdc:20.00, n_variants:5},
    cost_usdc:0, revenue_usdc:0, tx_sig:null, asset_preview:null },

  // ── Creative crew: 5 variants, Editor rejects 1 weak (ad_1003) ──
  { ts:5,  agent:"strategist", action:"creative_generated",
    thought:"Wedding planners, occasion driver. Curiosity-gap hook, no product reveal in sec 1.",
    tool_call:"generate_image", args:{persona:"Wedding planner"},
    result:{ad:C.ad_1001}, cost_usdc:0.039, revenue_usdc:0, tx_sig:"sim_img_01", asset_preview:C.ad_1001.image },
  { ts:8,  agent:"creator", action:"creative_generated",
    thought:"Luxe-host identity angle. Bright, elevated UGC look.",
    tool_call:"generate_image", args:{persona:"Luxe host"},
    result:{ad:C.ad_1002}, cost_usdc:0.039, revenue_usdc:0, tx_sig:"sim_img_02", asset_preview:C.ad_1002.image },
  { ts:11, agent:"editor", action:"creative_rejected",
    thought:"This one reveals the product in second 1 and reads salesy. 4/10 — below the ship gate. Reject.",
    tool_call:"qa_score", args:{ad_id:"ad_1003"},
    result:{ad:C.ad_1003}, cost_usdc:0.039, revenue_usdc:0, tx_sig:"sim_img_03", asset_preview:C.ad_1003.image },
  { ts:13, agent:"creator", action:"creative_generated",
    thought:"Outcome driver — 'nice vs unforgettable'. Distinct opening visual.",
    tool_call:"generate_image", args:{persona:"Event decorator"},
    result:{ad:C.ad_1004}, cost_usdc:0.039, revenue_usdc:0, tx_sig:"sim_img_04", asset_preview:C.ad_1004.image },
  { ts:15, agent:"creator", action:"creative_generated",
    thought:"Bride-to-be identity angle.",
    tool_call:"generate_image", args:{persona:"Bride-to-be"},
    result:{ad:C.ad_1005}, cost_usdc:0.039, revenue_usdc:0, tx_sig:"sim_img_05", asset_preview:C.ad_1005.image },

  // ── Ship the 4 approved ads + ad-account topup ──
  { ts:18, agent:"ads-manager", action:"topup",
    thought:"Funding the Meta ad account so the approved ads can run.",
    tool_call:"topup_ad_account", args:{amount_usdc:8.00},
    result:{account:window.SIM.ad_account}, cost_usdc:8.00, revenue_usdc:0, tx_sig:"5xTopUp…9aQ", asset_preview:null },
  { ts:20, agent:"ads-manager", action:"shipped",
    thought:"Shipping ad_1001, ad_1002, ad_1004, ad_1005 to Meta. Status: In review.",
    tool_call:"create_ads", args:{},
    result:{campaign:"Yummi — Sales — Q2", ad_ids:["ad_1001","ad_1002","ad_1004","ad_1005"]},
    cost_usdc:0, revenue_usdc:0, tx_sig:null, asset_preview:null },

  // ── Sim day 1: ads go Active/Learning ──
  { ts:26, agent:"ads-manager", action:"sim_advanced",
    thought:"Day 1. Ads cleared review and entered the learning phase.",
    tool_call:"read_insights", args:{}, result:{ day:1, insights:[
      {ad_id:"ad_1001", status:"Learning", results:2,  reach:1800, impressions:2400, cpr_usdc:1.10, spend_usdc:2.20, roas:1.4, hook_rate:0.31, hold_rate:0.22},
      {ad_id:"ad_1002", status:"Learning", results:1,  reach:1600, impressions:2100, cpr_usdc:1.80, spend_usdc:1.80, roas:0.9, hook_rate:0.24, hold_rate:0.18},
      {ad_id:"ad_1004", status:"Learning", results:0,  reach:1500, impressions:2000, cpr_usdc:0.00, spend_usdc:1.60, roas:0.0, hook_rate:0.12, hold_rate:0.09},
      {ad_id:"ad_1005", status:"Rejected", results:0,  reach:0,    impressions:0,    cpr_usdc:0.00, spend_usdc:0.00, roas:0.0, hook_rate:0.0,  hold_rate:0.0}
    ]}, cost_usdc:0, revenue_usdc:0, tx_sig:null, asset_preview:null },

  // ── Meta rejected ad_1005 → read feedback → regenerate as ad_1006 ──
  { ts:32, agent:"ads-manager", action:"regenerated",
    thought:"Meta rejected ad_1005: 'Unsubstantiated claim (\"every wedding board\")'. Rewriting the hook to drop the claim and regenerating.",
    tool_call:"generate_image", args:{ad_id:"ad_1005"},
    result:{ ad:C.ad_1006, fix_hint:"Remove unverifiable 'every wedding board' claim; keep identity angle." },
    cost_usdc:0.039, revenue_usdc:0, tx_sig:"sim_img_06", asset_preview:C.ad_1006.image },
  { ts:35, agent:"ads-manager", action:"shipped",
    thought:"Re-shipping the fixed creative as ad_1006.",
    tool_call:"create_ads", args:{}, result:{campaign:"Yummi — Sales — Q2", ad_ids:["ad_1006"]},
    cost_usdc:0, revenue_usdc:0, tx_sig:null, asset_preview:null },

  // ── Sim day 2: a clear loser emerges ──
  { ts:42, agent:"ads-manager", action:"sim_advanced",
    thought:"Day 2. ad_1004's hook-rate is dead (0.10) — not the funnel, the creative. Volume's job is to find this fast.",
    tool_call:"read_insights", args:{}, result:{ day:2, insights:[
      {ad_id:"ad_1001", status:"Active",  results:9,  reach:7200, impressions:9800,  cpr_usdc:0.70, spend_usdc:6.30, roas:3.1, hook_rate:0.41, hold_rate:0.33},
      {ad_id:"ad_1002", status:"Active",  results:5,  reach:6100, impressions:8200,  cpr_usdc:1.10, spend_usdc:5.50, roas:1.7, hook_rate:0.29, hold_rate:0.21},
      {ad_id:"ad_1004", status:"Active",  results:1,  reach:5400, impressions:7600,  cpr_usdc:4.20, spend_usdc:4.20, roas:0.3, hook_rate:0.10, hold_rate:0.07},
      {ad_id:"ad_1006", status:"Learning",results:3,  reach:2200, impressions:2900,  cpr_usdc:0.90, spend_usdc:2.70, roas:2.0, hook_rate:0.36, hold_rate:0.28}
    ]}, cost_usdc:0, revenue_usdc:0, tx_sig:null, asset_preview:null },
  { ts:46, agent:"ads-manager", action:"killed",
    thought:"Killing ad_1004. Hook-rate 0.10 after the learning window — no signal. Losers are cheap learning; cut it.",
    tool_call:"pause_ad", args:{ad_id:"ad_1004"}, result:{reason:"hook_rate 0.10 < 0.15 floor after learning"},
    cost_usdc:0, revenue_usdc:0, tx_sig:null, asset_preview:C.ad_1004.image },

  // ── Sim day 3: a winner, then scale ──
  { ts:54, agent:"ads-manager", action:"sim_advanced",
    thought:"Day 3. ad_1001 is the rare winner — ROAS 4.3, healthy hold-rate. This is what volume buys: a hit to scale.",
    tool_call:"read_insights", args:{}, result:{ day:3, insights:[
      {ad_id:"ad_1001", status:"Active", results:21, reach:14800, impressions:19500, cpr_usdc:0.52, spend_usdc:10.9, roas:4.3, hook_rate:0.44, hold_rate:0.36},
      {ad_id:"ad_1002", status:"Active", results:8,  reach:9200,  impressions:12100, cpr_usdc:1.00, spend_usdc:8.00, roas:1.9, hook_rate:0.30, hold_rate:0.22},
      {ad_id:"ad_1006", status:"Active", results:11, reach:7600,  impressions:9900,  cpr_usdc:0.70, spend_usdc:7.70, roas:3.0, hook_rate:0.38, hold_rate:0.30}
    ]}, cost_usdc:0, revenue_usdc:0, tx_sig:null, asset_preview:null },
  { ts:58, agent:"ads-manager", action:"scaled",
    thought:"Scaling ad_1001 — doubling its budget. High ROAS + healthy hold-rate on a steady ad.",
    tool_call:"update_budget", args:{ad_id:"ad_1001"}, result:{reason:"ROAS 4.3, hold_rate 0.36 — ×2 budget"},
    cost_usdc:0, revenue_usdc:0, tx_sig:null, asset_preview:C.ad_1001.image },

  // ── Live customer purchase → wallet rises → attribute → scale again ──
  { ts:64, agent:"ads-manager", action:"order_seen",
    thought:"A real order just landed on-chain — a Taper Candles box. Attributing it to the top ad, ad_1001.",
    tool_call:"poll_orders", args:{}, result:{order_id:"#1042", ad_id:"ad_1001", sku:"TAPER-CANDLE"},
    cost_usdc:0, revenue_usdc:3.00, tx_sig:"4QbuyTaper…7kP", asset_preview:null },
  { ts:70, agent:"ads-manager", action:"sim_advanced",
    thought:"Day 4. Orders compounding on the winner. ad_1002 fatiguing — hold-rate slipping.",
    tool_call:"read_insights", args:{}, result:{ day:4, insights:[
      {ad_id:"ad_1001", status:"Active", results:34, reach:24000, impressions:31000, cpr_usdc:0.46, spend_usdc:15.6, roas:4.6, hook_rate:0.45, hold_rate:0.37},
      {ad_id:"ad_1002", status:"Active", results:9,  reach:12800, impressions:17000, cpr_usdc:1.30, spend_usdc:11.7, roas:1.3, hook_rate:0.22, hold_rate:0.14},
      {ad_id:"ad_1006", status:"Active", results:16, reach:11200, impressions:14500, cpr_usdc:0.64, spend_usdc:10.2, roas:3.3, hook_rate:0.37, hold_rate:0.29}
    ]}, cost_usdc:0, revenue_usdc:39.00, tx_sig:null, asset_preview:null },
  { ts:74, agent:"ads-manager", action:"rotated",
    thought:"Rotating ad_1002 — hold-rate decayed from 0.22 to 0.14. Fatigue, not failure. Refreshing from the winning angle.",
    tool_call:"rotate_creative", args:{ad_id:"ad_1002"}, result:{reason:"hold_rate decay 0.22→0.14 (fatigue)"},
    cost_usdc:0, revenue_usdc:0, tx_sig:null, asset_preview:C.ad_1002.image },

  // ── Run end: profit + surplus return ──
  { ts:84, agent:"ads-manager", action:"run_complete",
    thought:"Run complete. Spent $8.23 on images + ad budget. Earned $42.00 in candle sales. The machine found a winner and scaled it.",
    tool_call:"report", args:{}, result:{spent_usdc:8.23, earned_usdc:42.00, surplus_usdc:33.77},
    cost_usdc:0, revenue_usdc:0, tx_sig:null, asset_preview:null },
  { ts:88, agent:"ads-manager", action:"surplus_returned",
    thought:"Returning the $33.77 surplus to the owner's wallet. On-chain.",
    tool_call:"pay_send", args:{}, result:{to:"owner-pocket"},
    cost_usdc:33.77, revenue_usdc:0, tx_sig:"5SurpLus…2zR", asset_preview:null },
];
```

- [ ] **Step 2: Verify the log is well-formed**

Console after loading `timeline.js`:
```js
const t = window.TIMELINE;
console.log("events:", t.length);
console.log("monotonic:", t.every((e,i)=> i===0 || e.ts >= t[i-1].ts));
console.log("actions:", [...new Set(t.map(e=>e.action))]);
// wallet end-state check:
const spent = t.reduce((s,e)=>s+e.cost_usdc,0), rev = t.reduce((s,e)=>s+e.revenue_usdc,0);
console.log("spent", spent.toFixed(2), "revenue", rev.toFixed(2));
```
Expected: `events: 21`, `monotonic: true`, all 14 action types present incl. `killed/scaled/regenerated/rotated/order_seen/run_complete/surplus_returned`, and `revenue 42.00`. (`spent` includes the $33.77 surplus-return leg.)

- [ ] **Step 3: Commit**

```bash
git add mock-prototype/shared/timeline.js
git commit -m "feat(mock): canned emit_action event log (90s beat sheet)"
```

---

## Task 5: Director — clock, controls, cross-tab sync

**Files:**
- Create: `mock-prototype/shared/director.js`, `mock-prototype/shared/director.css`

- [ ] **Step 1: Write `director.css` (control bar + base reset)**

```css
/* shared/director.css — control bar fixed to bottom; surface-agnostic. */
*,*::before,*::after{box-sizing:border-box}
.cr-bar{position:fixed;left:0;right:0;bottom:0;z-index:9999;display:flex;align-items:center;
  gap:12px;padding:10px 16px;background:#15110d;color:#f3ece2;font:13px/1.2 system-ui,sans-serif;
  border-top:1px solid #2a2118}
.cr-bar button{background:#2a2118;color:#f3ece2;border:1px solid #3d3022;border-radius:6px;
  padding:6px 10px;cursor:pointer;font:inherit}
.cr-bar button:hover{background:#3d3022}
.cr-bar .cr-spacer{flex:1}
.cr-bar .cr-time{font-variant-numeric:tabular-nums;opacity:.8}
.cr-bar .cr-speed[data-active="1"]{outline:2px solid #d9a441}
.cr-scrub{flex:2;accent-color:#d9a441}
.cr-day{font-weight:600;color:#d9a441}
```

- [ ] **Step 2: Write `director.js`**

```js
// shared/director.js — window.Director. Reads window.TIMELINE. Implements CONTRACT B & C.
(function () {
  const TL = () => window.TIMELINE || [];
  const CH = "creative-roulette";
  const LS_KEY = "cr-clock";
  const id = (crypto.randomUUID ? crypto.randomUUID() : String(Math.random())); // per-tab origin

  let durationSec = 90, simTime = 0, playing = false, speed = 1, lastFrame = null;
  let isLeader = false;
  const listeners = [];
  let bc = null;
  try { bc = new BroadcastChannel(CH); } catch (e) { bc = null; }

  function currentDay() {
    const days = TL().filter(e => e.action === "sim_advanced" && e.ts <= simTime);
    return days.length ? days[days.length - 1].result.day : 0;
  }
  function visibleEvents() { return TL().filter(e => e.ts <= simTime + 1e-6); }
  function state() { return { simTime, events: visibleEvents(), playing, speed, day: currentDay() }; }
  function emit() { const s = state(); listeners.forEach(fn => fn(s)); renderBar(); }

  function broadcast() {
    const msg = { type: "clock", simTime, playing, speed, day: currentDay(), originId: id };
    if (bc) bc.postMessage(msg);
    try { localStorage.setItem(LS_KEY, JSON.stringify(msg)); } catch (e) {}
  }
  function applyRemote(msg) {
    if (!msg || msg.originId === id) return;
    isLeader = false; simTime = msg.simTime; playing = msg.playing; speed = msg.speed; emit();
  }
  if (bc) bc.onmessage = (ev) => applyRemote(ev.data);
  window.addEventListener("storage", (ev) => { if (ev.key === LS_KEY && ev.newValue) applyRemote(JSON.parse(ev.newValue)); });

  function frame(now) {
    if (lastFrame == null) lastFrame = now;
    const dt = (now - lastFrame) / 1000; lastFrame = now;
    if (playing && isLeader) {
      simTime = Math.min(durationSec, simTime + dt * speed);
      if (simTime >= durationSec) { playing = false; }
      broadcast(); emit();
    }
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);

  function becomeLeader() { isLeader = true; }

  const Director = {
    init(opts = {}) {
      durationSec = opts.durationSec || (window.SIM && window.SIM.durationSec) || 90;
      injectBar();
      // late-join catch-up:
      try { const m = JSON.parse(localStorage.getItem(LS_KEY) || "null"); if (m) { simTime = m.simTime; speed = m.speed; } } catch (e) {}
      emit();
      return Director;
    },
    onTick(fn) { listeners.push(fn); fn(state()); return Director; },
    play()  { becomeLeader(); playing = true;  lastFrame = null; broadcast(); emit(); },
    pause() { becomeLeader(); playing = false; broadcast(); emit(); },
    togglePlay() { playing ? Director.pause() : Director.play(); },
    setSpeed(x) { becomeLeader(); speed = x; broadcast(); emit(); },
    step(dir) {
      becomeLeader();
      const ts = TL().map(e => e.ts);
      let target = simTime;
      if (dir > 0) { const nxt = ts.find(t => t > simTime + 1e-6); target = nxt == null ? durationSec : nxt; }
      else { const prev = [...ts].reverse().find(t => t < simTime - 1e-6); target = prev == null ? 0 : prev; }
      simTime = target; playing = false; broadcast(); emit();
    },
    seek(t) { becomeLeader(); simTime = Math.max(0, Math.min(durationSec, t)); broadcast(); emit(); },
    reset() { becomeLeader(); simTime = 0; playing = false; broadcast(); emit(); },
    getState: state,
  };

  // ── control bar ──
  let barEl = null;
  function injectBar() {
    if (barEl) return;
    barEl = document.createElement("div");
    barEl.className = "cr-bar";
    barEl.innerHTML = `
      <button data-act="toggle">▶︎ / ⏸</button>
      <button data-act="back">⏮ step</button>
      <button data-act="fwd">step ⏭</button>
      <span class="cr-day">Day <span data-day>0</span></span>
      <input class="cr-scrub" type="range" min="0" max="${durationSec}" step="0.1" value="0" />
      <span class="cr-time"><span data-now>0.0</span>s / ${durationSec}s</span>
      <span class="cr-spacer"></span>
      ${[0.5,1,2,4].map(x=>`<button class="cr-speed" data-speed="${x}">${x}×</button>`).join("")}
      <button data-act="reset">⟲</button>`;
    document.body.appendChild(barEl);
    barEl.addEventListener("click", (e) => {
      const a = e.target.closest("[data-act]"); const sp = e.target.closest("[data-speed]");
      if (a) ({ toggle:()=>Director.togglePlay(), back:()=>Director.step(-1), fwd:()=>Director.step(1), reset:()=>Director.reset() }[a.dataset.act]());
      if (sp) Director.setSpeed(parseFloat(sp.dataset.speed));
    });
    barEl.querySelector(".cr-scrub").addEventListener("input", (e) => Director.seek(parseFloat(e.target.value)));
    // keyboard: space=play/pause, ←/→ = step
    window.addEventListener("keydown", (e) => {
      if (e.target.tagName === "INPUT") return;
      if (e.code === "Space") { e.preventDefault(); Director.togglePlay(); }
      if (e.code === "ArrowRight") Director.step(1);
      if (e.code === "ArrowLeft") Director.step(-1);
    });
  }
  function renderBar() {
    if (!barEl) return;
    barEl.querySelector("[data-now]").textContent = simTime.toFixed(1);
    barEl.querySelector("[data-day]").textContent = currentDay();
    const scrub = barEl.querySelector(".cr-scrub"); if (document.activeElement !== scrub) scrub.value = simTime;
    barEl.querySelectorAll(".cr-speed").forEach(b => b.dataset.active = (parseFloat(b.dataset.speed) === speed) ? "1" : "0");
  }

  window.Director = Director;
})();
```

- [ ] **Step 3: Verify with a scratch harness**

Create a throwaway `mock-prototype/_scratch.html`:
```html
<!doctype html><meta charset=utf8><link rel=stylesheet href=shared/director.css>
<pre id=out></pre>
<script src=shared/timeline.js></script><script src=shared/director.js></script>
<script>
  Director.init({durationSec:90});
  Director.onTick(s => out.textContent =
    `t=${s.simTime.toFixed(1)} day=${s.day} playing=${s.playing} speed=${s.speed} visible=${s.events.length}`);
</script>
```
Serve and open:
```bash
cd mock-prototype && python3 -m http.server 8080
```
Open `http://localhost:8080/_scratch.html`. Verify: control bar visible; **Space** toggles play and `t` advances; `4×` button speeds it; scrubbing the slider changes `visible` count; **Day** climbs 0→4 as it plays; console has zero errors. Open the same URL in a **second tab** — pressing play in one advances the other in lockstep.

- [ ] **Step 4: Delete the scratch file, commit**

```bash
rm mock-prototype/_scratch.html
git add mock-prototype/shared/director.js mock-prototype/shared/director.css
git commit -m "feat(mock): director sim-clock, controls, cross-tab sync"
```

---

## PARALLEL FAN-OUT: Tasks 6, 7, 8

Tasks 6/7/8 each include `shared/timeline.js` + `shared/director.js` + `shared/director.css`, call `Director.init()` + `Director.onTick(render)`, and rebuild their view from `state.events` every tick (idempotent reducer). They share **no files** with each other → safe to build with parallel subagents. Each MUST apply the design skills (`claude-design-system-prompt`, `document-skills:frontend-design`, `/design-html`) for the visual layer and QA with `/browse`.

**Shared rendering rule for all three:** the render function receives `state.events` (all events with `ts <= simTime`). Derive current view by folding the events (latest status per `ad_id`, running wallet totals, etc.). Re-render fully each tick — do not animate off deltas (scrubbing/step-back must work).

---

## Task 6: `agent.html` — onboarding + cockpit

**Files:**
- Create: `mock-prototype/agent.html`

Visual starting point: `dashboard-prototype/index.html` (warm Crimson Pro serif + IBM Plex; reuse its onboarding + monitor markup/palette). Self-contained — copy needed CSS inline; do not link to `dashboard-prototype/`.

**Required structure & data bindings:**
- **Onboarding (shown while `simTime < 2.5`, i.e. before `plan`):** URL input pre-filled `yummicandles.com`, a USDC budget field pre-filled `20`, a "Go" button. A loader streams ✓ lines from the `read_brand`/`plan` events (`✓ read store · 4 SKUs`, `✓ inferred audience: …`, `✓ drafted plan: 5 variants`). After `plan` event is visible, transition to the cockpit.
- **Cockpit panels (fold from `state.events`):**
  - **Wallet panel** — `balance = SIM.startBalanceUsdc − Σcost_usdc + Σrevenue_usdc` over visible events; show spend-by-category (image vs ad-budget via `tool_call`), and revenue. Animate the number; it must **drop** on `creative_generated`/`topup` and **rise** on `order_seen`.
  - **Crew panel** — Strategist / Creator / Editor rows; for each, last-fired action + count + Σcost from events where `agent` matches.
  - **Current-thought ticker** — the `thought` of the latest visible event, type-on animation.
  - **Ad grid** — one card per `ad_id` seen in `creative_generated`/`regenerated`; show image (`asset_preview`/`CREATIVES`), headline, current lifecycle badge derived from the latest `killed`/`scaled`/`rotated`/`regenerated`/`creative_rejected` event for that ad → **KILL / SCALE / ROTATE / REGEN / REJECTED** badge; otherwise "Active"/"Learning"/"In review" from the latest `sim_advanced` insight.
  - **Decision log** — reverse-chronological list of `killed/scaled/rotated/regenerated/order_seen/shipped/topup` events with thought + ts.
  - **Profit card** — shown when `run_complete` visible: Spent $8.23 · Earned $42.00 · Surplus $33.77 returned (read from `result`). Surplus-return tx shown when `surplus_returned` visible.

- [ ] **Step 1: Build the page** — scaffold the HTML, inline the warm palette CSS, include the 3 shared scripts, write the `render(state)` reducer covering all panels above. Use the design skills for polish.
- [ ] **Step 2: Verify** — serve (`python3 -m http.server 8080`), open `http://localhost:8080/agent.html`, press Space. `/browse` screenshot at `simTime≈10` (crew working, wallet dropping), `≈64` (wallet rises on order), `≈88` (profit card). Console zero errors. Confirm wallet balance at end ≈ `$53.77` before surplus return and the profit card reads spent $8.23 / earned $42.00 / surplus $33.77.
- [ ] **Step 3: Commit** — `git add mock-prototype/agent.html && git commit -m "feat(mock): agent cockpit + onboarding surface"`

---

## Task 7: `storefront.html` — Yummi Candles shop

**Files:**
- Create: `mock-prototype/storefront.html`

Dawn-theme structure, candle aesthetic (elegant warm/dark). Self-contained. Renders the catalog from `window.CATALOG`. This surface is **mostly self-driven** (a shopper browses) but listens to the Director so the **checkout-success moment lines up with the `order_seen` event (`ts≈64`)** when recording all tabs.

**Required structure:**
- Announcement bar ("Free US shipping over $50") → header with logo "Yummi Candles" + cart-count bubble → hero → **4-up product grid** (from `CATALOG`) → footer.
- **PDP** (click a product): gallery (product image), title, price (USDC), variant/qty stepper, **"Add to cart" (outlined) + "Buy it now" (filled)**, collapsible description, trust badge.
- **Cart drawer** slides from the right on add-to-cart.
- **Mock checkout:** one-page, left form (email/address — non-functional) + sticky right order summary. Payment section = **"Pay with USDC (Solana)"** with two options: a **"Connect Solflare"** button → faked modal that "signs" after ~1.2s, and a **Solana Pay QR** (`assets/qr.png`). Either path → a success state ("Payment confirmed · order #1042 · tx 4Qbuy…7kP") using the `order_seen` event's `order_id`/`tx_sig` if present, else a canned value. No chain calls.
- **Director hook:** when `order_seen` becomes visible (`ts≥64`), if the user is on checkout, auto-advance to the success state (so a hands-off recording shows the purchase land in sync with the cockpit). Manual clicking still works for live narration.

- [ ] **Step 1: Build the page** — HTML + inline candle-themed CSS + the 3 shared scripts + a small `render(state)` that (a) renders catalog, (b) watches for `order_seen` to trigger the success state. Use the design skills.
- [ ] **Step 2: Verify** — serve, open `http://localhost:8080/storefront.html`. `/browse`: screenshot grid, PDP, cart drawer, checkout, and the success state. Click "Buy it now" on Taper Candles ($3.00) → checkout → Connect Solflare → success shows order #1042. Console zero errors.
- [ ] **Step 3: Commit** — `git add mock-prototype/storefront.html && git commit -m "feat(mock): Yummi Candles storefront + mock Solana checkout"`

---

## Task 8: `ads-manager.html` — Meta Ads Manager mimic

**Files:**
- Create: `mock-prototype/ads-manager.html`

FB palette (canvas `#F0F2F5`, white cards, text `#1C1E21`, muted `#65676B`, borders `#DADDE1`, blue `#0866FF`, green Create). Self-contained. Renders entirely from `state.events`.

**Required structure:**
- Top bar: account selector **`Yummi Candles (act_4417026318)`**, green **Create** button.
- Tabs **Campaigns | Ad sets | Ads** with a blue underline (Ads tab active).
- **Table** — one row per `ad_id` (from `creative_generated`/`regenerated`), columns: per-row **Off/On toggle**, **Name** cell (thumbnail + headline + status dot), **Delivery** (status dot + label: 🟢 Active / 🟢 Learning, 🔴 Rejected, ⚪ Off/Paused), **Results** (with "Purchases" sub-descriptor), **Reach**, **Impressions**, **Cost per result**, **Amount spent**, **Purchase ROAS** — all from the latest visible `sim_advanced` insight for that ad; right-aligned numbers. Killed ads → ⚪ Off; rejected → 🔴 Rejected.
- Clicking a row opens the **Ad preview card** (FB feed anatomy): page avatar (`assets/avatar.png`) + "Yummi Candles" · "Sponsored" · `primary_text` · the creative image · link bar with bold `headline` (left) + `cta` "Shop Now" button (right) · Like/Comment/Share footer.
- Must visibly update as the Director plays: statuses flip (In review → Learning → Active → Rejected/Off) and ROAS climbs.

- [ ] **Step 1: Build the page** — HTML + inline FB-styled CSS + 3 shared scripts + `render(state)` folding events into the rows + preview card. Use the design skills.
- [ ] **Step 2: Verify** — serve, open `http://localhost:8080/ads-manager.html`, play. `/browse` screenshots at `ts≈20` (In review), `≈26` (Learning + one Rejected), `≈54` (winner ROAS 4.3). Click a row → preview card with candle creative. Console zero errors.
- [ ] **Step 3: Commit** — `git add mock-prototype/ads-manager.html && git commit -m "feat(mock): Meta Ads Manager mimic surface"`

---

## Task 9: README + synced-tab integration QA

**Files:**
- Modify: `mock-prototype/README.md`

- [ ] **Step 1: Write the README**

Cover: what it is; **how to open** (`cd mock-prototype && python3 -m http.server 8080`, then open the 3 URLs in 3 tabs); **note** that synced tabs require the http.server origin (raw `file://` plays each surface standalone but won't sync); **how to drive the loop** (Space = play/pause, ←/→ = step, speed buttons, scrub bar); **how to record the 90s arc** (arrange 3 tabs/windows, reset, hit play in any tab — all sync); the canned-data note (driven by `shared/timeline.js`, same `emit_action` shape as the real cockpit).

- [ ] **Step 2: Full integration QA with `/browse`**

Serve, open all three URLs. Reset, press play in one tab. Verify across tabs in lockstep: cockpit crew works + wallet drops (≈t10) → ads appear In review (≈t20) → one Rejected + regenerated (≈t32) → KILL (≈t46) → winner SCALE (≈t58) → storefront purchase + cockpit wallet rises (≈t64) → profit card + surplus return (≈t84–88). Screenshot the three tabs at t≈64 to prove sync. Fix any desync or console errors.

- [ ] **Step 3: Commit + finish the branch**

```bash
git add mock-prototype/README.md
git commit -m "docs(mock): README — open, drive, record the demo"
```
Then use `superpowers:finishing-a-development-branch` to merge/PR per the user's preference.

---

## Self-review against spec

- **§1 purpose (insurance/recording/design-target):** static, offline, self-contained — Tasks 5–9. ✓
- **§2 brand pivot (Yummi Candles, candle ads, USD, $3 SKU, persona):** Tasks 1–4 (catalog, creatives, copy). ✓
- **§3.1 cockpit (wallet/crew/thought/ad-grid/decision-log/profit):** Task 6. ✓
- **§3.2 storefront (grid/PDP/cart/checkout/Solflare+QR/$3 demo SKU):** Task 7. ✓
- **§3.3 ads-manager (account selector/tabs/status dots/metric cols/preview card):** Task 8. ✓
- **§4 shared engine (timeline §4-schema / director / sync / per-surface reducers):** Tasks 3,4,5 + CONTRACTS A/B/C. ✓
- **§5 assets (6 ad creatives, product shots, weak+meta-reject creatives, QR, avatar):** Tasks 1,2 + CREATIVES destinies. ✓
- **§6 loop (all 6 beats):** the TIMELINE in Task 4 maps every beat (read→plan→crew+reject→ship+topup→sim days w/ KILL/SCALE/REGEN/ROTATE→order→profit→surplus). ✓
- **§7 build (worktree, subagents, design skills, README, /browse):** Task 0 (worktree) + parallel 6/7/8 + Task 9. ✓
- **§8 non-goals:** no backend/build tooling/real chain — honored throughout. ✓

All spec requirements map to a task. No placeholders. Type/contract names consistent across tasks (`Director`, `state.events`, `ad_id`, `CREATIVES`, `CATALOG`, `SIM`, action enum).
