# Mock Prototype — Self-Playing Candle-Ads Demo

A fully static, dependency-free, **self-playing** demo of the Creative Roulette product across its
three surfaces, for **Yummi Candles** (a candle store). No backend, no devnet, no real payments —
everything is canned and mocked. Runs offline.

- **Insurance:** a guaranteed-to-play demo if the live build isn't ready.
- **Recording / presentation** material.
- **Visual design target** for the real UI phases (P2 storefront, P4 ads-manager, P6 cockpit).

Design spec: `docs/superpowers/specs/2026-05-29-mock-prototype-candles-design.md`.

## The three surfaces

| File | Real analog | What it shows |
|---|---|---|
| `agent.html` | cockpit `:8501` | Onboarding → live cockpit: wallet (drops on spend, rises on revenue), creative crew, thought ticker, ad grid with KILL/SCALE/REGEN/ROTATE badges, decision log, profit + surplus card. |
| `storefront.html` | Shopify `:8002` | Yummi Candles store: hero, 4-up product grid, PDP, cart drawer, mock Solana checkout (faked Solflare modal + Solana Pay QR → "payment confirmed"). |
| `ads-manager.html` | Meta `:8000/manager` | Facebook Ads Manager mimic: account selector, Campaigns/Ad sets/Ads tabs, status dots, metric columns, clickable Facebook-feed ad preview cards. |

All three are driven by ONE canned event log (`shared/timeline.js`) — the same `emit_action` event
shape the real cockpit consumes — and synced by a shared sim-clock (`shared/director.js`).

## How to open

### Synced 3-tab demo (recommended — required for cross-tab sync)

```bash
cd mock-prototype
python3 -m http.server 8080
```

Then open three browser tabs (or windows, for recording):

- http://localhost:8080/agent.html
- http://localhost:8080/storefront.html
- http://localhost:8080/ads-manager.html

All three share one sim-clock over `BroadcastChannel` + `localStorage`, so playing/pausing/scrubbing
in any tab drives all of them in lockstep.

### Standalone (no sync)

You can also open any single file directly via `file://…/agent.html`. Each surface plays on its own,
but **cross-tab sync is unreliable under `file://`** (the origin is `null`) — use the http.server
above whenever you want the three tabs in step.

## How to drive the loop

A control bar is pinned to the bottom of every page:

- **▶︎ / ⏸** — play / pause (keyboard: **Space**)
- **⏮ step / step ⏭** — jump to the previous / next event (keyboard: **←** / **→**)
- **scrub bar** — drag to any point in the 90-second timeline
- **0.5× / 1× / 2× / 4×** — playback speed (the full run is ~90s at 1×)
- **⟲** — reset to the start
- **Day N** — the current sim-day, derived from the timeline

The last tab you interact with becomes the clock leader and the others follow.

## How to record the 90s arc

1. Start the server and open the three tabs/windows; arrange them side by side (or record one at a time).
2. Hit **⟲** (reset) in any tab — all reset to 0.
3. Choose a speed (1× for the full 90s; 2× for a tighter cut).
4. Press **Space** (play). Narrate the beats as they fire:
   - read store → plan → crew generates variants (wallet drops per image; Editor rejects one weak)
   - ship + ad-account topup → ads go "In review" → "Active"
   - one ad Meta-rejected → regenerated; one loser → KILL; one winner → SCALE
   - customer buys a candle (storefront checkout) → cockpit wallet rises → attributed to the winner
   - run ends → profit card → surplus returned on-chain
5. For the purchase beat you can either let it auto-land (the storefront auto-advances to the
   success state when the order event fires while you're on checkout) or click through the checkout
   manually for live narration.

## How it's built

- **`shared/timeline.js`** — `window.SIM`, `window.CATALOG`, `window.CREATIVES`, and `window.TIMELINE`
  (21 canned `emit_action` events). The single source of truth.
- **`shared/director.js`** — `window.Director`: the sim-clock, the control bar, and cross-tab sync.
  Call `Director.init({durationSec:90})` then `Director.onTick(render)`; render folds `state.events`
  (all events with `ts <= simTime`) into the view each frame.
- **`shared/director.css`** — the control-bar styling + a base reset.
- **`assets/`** — real candle ad creatives (from the Meta Ad Library) + product shots + page avatar +
  a placeholder Solana Pay QR (`qr.svg`).

Everything is inline HTML/CSS/vanilla JS — no frameworks, no CDNs, no network fonts.
