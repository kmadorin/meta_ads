# Phase P6 — Agent Cockpit Spec

**Date:** 2026-05-29
**Status:** Ready to implement. Sequential phase; depends on **P5 merged**.
**Master design:** `docs/superpowers/specs/2026-05-29-creative-roulette-cleaned-design.md` — see **§4.3 Agent cockpit**.
**Shared contracts:** `docs/superpowers/specs/2026-05-29-shared-contracts.md` — **§4 emit_action event schema** (consumed here), **§0 ports** (cockpit owns `:8501`).

---

## 1. Goal

Resurrect the pretty 5-screen HTML prototype's **Monitor screen** (`dashboard-prototype/index.html`, `section.screen[data-screen="4"]`) and wire it to **live data**, replacing the old Streamlit `dashboard/` app. The result is the third judge-facing surface (master §4.3): proof of autonomy — a single page on `:8501` where judges watch the agent's wallet drop on spend, rise on revenue, the crew fire, thoughts type out, ads gain lifecycle badges, and a profit card render at the end.

The page subscribes to a **Server-Sent Events** stream of the `emit_action` events that the P5 outer loop pushes (shared-contracts §4) and re-renders each cockpit panel by DOM id. No new agent logic; no backend simulation. The cockpit is a thin presenter over the P5 event stream plus a wallet-balance poll.

---

## 2. Scope

Wire **only the Monitor screen** of the prototype to live data, and stand up the server + SSE endpoint that feeds it. The six cockpit panels from master §4.3:

1. **Wallet panel** — balance (poll `pay get_balance`), spend-by-category bars (image gen vs ad-budget), **REVENUE** (rises on `order_seen` events), per-call cap.
2. **Crew panel** — Strategist / Creator / Editor live status: last-fired timestamp, call count, accumulated cost (derived from each event's `agent` field).
3. **Current-thought ticker** — the latest `ads-manager` event's `thought`, rendered with a type-on animation.
4. **Ad grid** — variants with lifecycle state + **KILL / SCALE / REGEN / ROTATE** badges, driven by `shipped` / `killed` / `scaled` / `rotated` / `regenerated` / `creative_rejected` events.
5. **Profit card** — rendered on `run_complete` / `surplus_returned`: spent $X, earned $Y, surplus $Z.
6. **Open Payment Debugger** button → `http://127.0.0.1:1402/` in a new tab.

Plus the **decommission**: stop launching the old Streamlit `dashboard/` in `scripts/start_all.sh`; launch the new cockpit server instead.

---

## 3. Inputs

### 3.1 SSE events (shared-contracts §4) — primary live source
The P5 outer loop performs `POST /api/timeline` (or the cockpit's chosen ingest path, see §5) with one event per outer-loop action. Event shape (frozen, do not diverge):

```json
{
  "ts": "<iso8601>",
  "agent": "ads-manager | strategist | creator | editor",
  "action": "read_brand | plan | creative_generated | creative_rejected | shipped | sim_advanced | killed | scaled | rotated | regenerated | order_seen | topup | run_complete | surplus_returned",
  "thought": "<plain-english reasoning, may be empty>",
  "tool_call": "<tool name or null>",
  "args": {},
  "result": {},
  "cost_usdc": 0.0,
  "tx_sig": "<sig or null>",
  "asset_preview": "<image url or null>"
}
```

The cockpit derives every panel from this stream:
- **Wallet revenue** rises by the order amount on `order_seen` (`result.amount_usdc` or `args.amount_usdc`).
- **Spend-by-category** accumulates `cost_usdc`: `creative_generated` → image bucket; `topup` → ad-budget bucket.
- **Crew** keyed by `agent` (`strategist`/`creator`/`editor`).
- **Thought ticker** from `agent == "ads-manager"` events' `thought`.
- **Ad grid** from `shipped` (add card), `killed`/`scaled`/`rotated`/`regenerated`/`creative_rejected` (badge + state on the card identified by `args.ad_id` or `result.ad_id`).
- **Profit card** from `run_complete` (`result.spent_usdc`, `result.earned_usdc`) and `surplus_returned` (`result.surplus_usdc`, `tx_sig`).

### 3.2 `pay get_balance` — wallet balance
Wallet balance is read by polling the **pay** wallet. The pay MCP exposes a `get_balance` tool (finale-prd §1.5 tool table; shared-contracts §1 names the `shopify_owner` account as the agent signer). The cockpit server reads balance by shelling out to the `pay` CLI for the configured account and parsing the USDC figure; the account name comes from `COCKPIT_PAY_ACCOUNT` (default `shopify_owner`). On any failure the server returns `null` and the page keeps the last live SSE-derived figure. **Balance is a poll; deltas during a run are driven by SSE `cost_usdc` / `order_seen`** so the wallet visibly moves even if the CLI poll is coarse.

### 3.3 DTU / Shopify revenue — optional reconciliation
Revenue is primarily SSE-driven (`order_seen`). When the Shopify DTU (`:8002`, P2) is up, the server MAY reconcile total revenue from `GET http://localhost:8002/storefront`-side `get_revenue_summary` (shared-contracts §5) on the same poll as balance. This is best-effort: if `:8002` is unreachable the page shows the SSE-accumulated revenue. No hard dependency on P2 for P6 to pass.

---

## 4. Outputs

1. **Wired Monitor page** served at `GET http://127.0.0.1:8501/` — the prototype's Monitor screen with the other four screens left static, panels carrying stable DOM ids, and an inline `<script>` that opens `new EventSource('/api/timeline')` and updates each panel.
2. **SSE endpoint** `GET /api/timeline` — `text/event-stream`; replays the recent event buffer on connect, then streams new events as they arrive.
3. **Ingest endpoint** `POST /api/timeline` — accepts one §4 event (JSON body), appends to the in-memory ring buffer, and fans it out to all connected SSE subscribers. This is the sink that P5 pushes to (shared-contracts §4, sink #1).
4. **Wallet endpoint** `GET /api/wallet` — `{ "balance_usdc": float|null, "account": str, "per_call_cap_usdc": float, "revenue_usdc": float|null }`.
5. **Health** `GET /healthz` → `{ "ok": true }`.
6. **Server** — a small FastAPI app (`cockpit/main.py`) run by uvicorn on `:8501`.
7. **Decommissioned Streamlit launch** in `scripts/start_all.sh`.

---

## 5. File structure (exact paths)

```
cockpit/
  __init__.py                # empty package marker
  main.py                    # FastAPI app: GET / , GET/POST /api/timeline , GET /api/wallet , GET /healthz
  bus.py                     # in-memory event ring buffer + async pub/sub fan-out
  wallet.py                  # read_balance() via pay CLI + optional revenue reconcile
  static/
    cockpit.html             # the resurrected Monitor screen (Monitor markup + palette + wiring <script>)
tests/
  test_cockpit_sse.py        # POST event -> appears on SSE stream; GET / contains panel ids; wallet mocked
scripts/start_all.sh         # MODIFIED: launch cockpit instead of Streamlit dashboard/
```

`cockpit/static/cockpit.html` reuses the prototype's full `<style>` block (palette, classes) verbatim. It keeps the prototype's other screens (`data-screen` 1,2,3,5) as static markup so the page still looks like the product, but only screen 4 (Monitor) is wired and shown active on load. The wiring `<script>` is appended; the prototype's existing demo `<script>` (state machine, mockPay, etc.) is removed or neutered to avoid conflicts.

**Server:** FastAPI mounts `cockpit/static` and serves `cockpit.html` at `/`. SSE uses Starlette `StreamingResponse` with `media_type="text/event-stream"` (no new dependency — `fastapi`, `uvicorn[standard]`, `httpx` already in `requirements.txt`).

---

## 6. Acceptance criteria

A1. **Page loads 200.** `GET http://127.0.0.1:8501/` returns `200` and the body contains every wired panel id: `cockpit-wallet-balance`, `cockpit-revenue`, `cockpit-spend-image`, `cockpit-spend-budget`, `cockpit-cap`, `cockpit-crew-strategist`, `cockpit-crew-creator`, `cockpit-crew-editor`, `cockpit-thought`, `cockpit-ad-grid`, `cockpit-feed`, `cockpit-profit-card`, `cockpit-open-debugger`.

A2. **SSE content type.** `GET /api/timeline` responds with header `content-type: text/event-stream`.

A3. **Injected event flows through.** A `POST /api/timeline` with a §4 event (`action: "shipped"`, `thought: "...", args.ad_id`) appears on an already-open `GET /api/timeline` stream as an SSE `data:` frame containing the same payload (verified in pytest with a streaming client).

A4. **Thought ticker + ad grid update.** Injecting an `ads-manager` event with a non-empty `thought` updates `#cockpit-thought`; injecting a `shipped` event adds a card to `#cockpit-ad-grid`; a subsequent `killed`/`scaled`/`rotated`/`regenerated` event for that `ad_id` applies the KILL/SCALE/ROTATE/REGEN badge + lifecycle state class. (Frontend behavior asserted by the JS handlers; backend flow asserted by A3.)

A5. **Wallet shows a balance.** `GET /api/wallet` returns a JSON object with a numeric `balance_usdc` (mocked in test) and a `per_call_cap_usdc`; the page renders it into `#cockpit-wallet-balance` and the topbar `#walletBalance` chip.

A6. **Profit card renders on run_complete.** A `run_complete` event populates `#cockpit-profit-card` with spent/earned, and a following `surplus_returned` event fills surplus + tx; the card transitions from hidden to visible.

A7. **Payment Debugger button.** `#cockpit-open-debugger` is an anchor/button that opens `http://127.0.0.1:1402/` with `target="_blank"`.

A8. **Decommission.** `scripts/start_all.sh` no longer launches `streamlit run dashboard/app.py`; it launches the cockpit server on `:8501`. `pytest` stays green.

---

## 7. Non-goals

- **Only the Monitor screen is wired.** The prototype's Onboard / Plan / Review / Summary screens may remain static markup; no live wiring required for them.
- **No new agent logic, no simulation in the cockpit.** All decisions/events originate from the P5 outer loop. The cockpit never invents events.
- **No persistence.** The event buffer is in-memory (ring buffer of the most recent N events). Restarting the server clears history; that is acceptable for the demo.
- **No auth.** Localhost-only demo surface.
- **No hard dependency on Shopify DTU (P2).** Revenue reconciliation against `:8002` is best-effort; SSE `order_seen` is the source of truth for the demo.
- **No rebuild of the prototype's CSS/design.** Reuse its palette/classes exactly (master §4: "reuse its palette/classes").
