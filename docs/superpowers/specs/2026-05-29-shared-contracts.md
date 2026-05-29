# Shared Contracts — Creative Roulette Finale

> The frozen cross-phase interfaces. Every phase plan (P0–P6) MUST conform to these so parallel worktrees integrate without rework. If a phase needs to change a contract, that is a coordination event — flag it, do not silently diverge.

Master design: `2026-05-29-creative-roulette-cleaned-design.md`.

---

## 0. Ports & processes

| Service | Port | Owner phase |
|---|---|---|
| Meta DTU API + Ads Manager UI (`/manager`) | 8000 | API exists; UI = P4 |
| inference_proxy | 8001 | P1 |
| Shopify DTU + storefront | 8002 | P2 |
| Agent cockpit (HTML + SSE) | 8501 | P6 |
| pay Payment Debugger (from `pay --debugger`) | 1402 | external |

---

## 1. x402 wire shape (CANONICAL = `dtu/x402_asgi.py`)

Any new x402-gated endpoint (inference_proxy `/v1/images/generate`, shopify checkout if gated) MUST reuse the exact pattern in `dtu/x402_asgi.py`. Do not re-derive. Key invariants verified on devnet (see finale-prd §1.5):

- Challenge body: `{"x402Version": 2, "accepts": [{"scheme": "exact", "network": "solana:<chain>", "maxAmountRequired": "<micro>", "asset": "<USDC_mint>", "payTo": "<treasury>", "resource": "<url>", "description": "...", "mimeType": "...", "maxTimeoutSeconds": 60, "extra": {"feePayer": "<feePayer>"}}]}`
- Accept BOTH client headers: `PAYMENT-SIGNATURE` (v2, preferred) and `X-PAYMENT` (v1).
- Forwarding to facilitator `/verify` + `/settle`: body uses `amount`, NOT `maxAmountRequired` (translate).
- `extra.feePayer` REQUIRED.
- Constants (mint, treasury, feePayer, network CAIP) come from `.env` / `dtu/x402_asgi.py` — read them there, do not hardcode new values.
- After settle, the handler reads `scope["x402_settlement_tx"]` and `scope["x402_settled_micro"]`.

Client side: the agent pays via the **pay MCP `curl` tool** (`pay --account shopify_owner curl <url>`), never a hand-rolled httpx 402 client.

---

## 2. inference_proxy (P1 produces; P3 Creator + P5 consume)

Refactor of `image_proxy/` → `inference_proxy/` on **:8001**. Images only (no video, no text proxy for v1).

- `POST /v1/images/generate`
  - Request body: `{"prompt": str, "size": "1024x1024"}`
  - x402-gated, fixed price **$0.039 USDC = 39000 micro** (reuse §1 wire).
  - On settle returns: `{"url": str, "cache_hit": bool, "cost_usdc": 0.039, "prompt_sha256": str}`
  - SHA256 cache keyed by `prompt`. Cache hit still emits 402 (so the on-chain settle is visible), then returns cached bytes.
  - Image bytes served at `GET /img/{sha256}.png`.
  - Upstream: OpenRouter `google/gemini-2.5-flash-image` if `OPENROUTER_API_KEY`/`OPENAI_API_KEY` set; else 67-byte placeholder PNG (existing behavior).
- `GET /healthz` → `{"ok": true}`

P3's Creator calls this through pay MCP `curl`. During P3 standalone dev, a stub returning `{"url": "http://localhost:8001/img/stub.png", "cache_hit": false, "cost_usdc": 0.039}` is acceptable; real wiring happens in P5.

---

## 3. DTU extensions (P0 produces; P4 + P5 consume)

- **`insights` response + `insights_snapshots` row** gain two fields alongside existing `ctr`, `roas`, `impressions`, `conversions`, `spend_cents`:
  - `hook_rate`: float 0–1 (3-second-view rate / scroll-stop proxy)
  - `hold_rate`: float 0–1 (avg watch-through / dwell proxy)
- `GET /{ad_id}/insights` MUST INSERT the computed snapshot into `insights_snapshots` on every poll (so UIs read real numbers).
- **`ads` table** gains nullable `destiny TEXT`. Enum values: `WINNER`, `WINNER_2`, `LOSER`, `FATIGUE`, `REJECT`, `DERIVATIVE`, `ORGANIC`.
- `POST /sim/destiny_schedule` — body `[{"ad_id": str, "destiny": str}, ...]` → sets `destiny` per ad. `insights_sampler` reads `destiny` to bias the beta-CTR / hold-rate / ROAS draws and force the `REJECT` review path, guaranteeing one of each agent decision fires per run.
- `GET /top_ad` → `{"ad_id": str}` (helper `get_top_performing_ad_id()`, ranked by ROAS) — used by Shopify DTU live-purchase attribution override.
- Existing routes, lifecycle FSM, `review_feedback`, decision_log unchanged.

---

## 4. emit_action event schema (P5 produces; P6 + DTU decision_log consume)

Every outer-loop action emits one event:

```json
{
  "ts": "<iso8601>",
  "agent": "ads-manager | strategist | creator | editor",
  "action": "<see list>",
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

Sinks (all three):
1. Dashboard SSE channel `GET /api/timeline` (P6 serves; P5 pushes).
2. DTU `POST /decision` (existing decision_log).
3. stdout (plain-English line, for the legible terminal view).

---

## 5. Shopify DTU + storefront (P2 produces; P5 consumes)

Service on **:8002**.

Storefront (customer-facing HTML + JSON):
- `GET /storefront/products` → `[{sku, title, price_rsd, price_usdc, image_url, category, description}]`
- `GET /storefront/products/{sku}` → product detail (records `?click_id=&ad_id=` into `attribution_clicks` if present)
- `POST /storefront/checkout` — body `{sku, click_id?}` → `{solana_pay_uri, reference_pubkey, recipient_address, amount_usdc, mint}`
- `GET /storefront/checkout/{ref}/status` → `{paid: bool, tx_sig?, order_id?}`
- `POST /storefront/checkout/{ref}/submit_tx` — body `{tx_sig}` (Solflare browser path posts after signing; server still verifies via reference poll)

Admin / attribution:
- `GET /admin/orders`, `GET /admin/orders/{id}`
- `POST /attribution/click`, `GET /attribution/{ad_id}` → ROAS-ready joined rows

Order trickle (background): Poisson, tied to winning ads via DTU `GET /top_ad`. Sim orders carry `tx_sig` prefixed `sim_`; real purchases carry the real devnet sig. Live override: on real-tx confirm, write order against `get_top_performing_ad_id()`.

Solana Pay URI: `solana:<OWNER_WALLET>?amount=<USDC>&spl-token=<USDC_MINT>&reference=<REF_PUBKEY>&label=Apitherapy&message=<DESC>&memo=ad_<AD_ID>`. Server polls `getSignaturesForAddress(REF_PUBKEY)` on devnet RPC.

Ad creative `link` field (set by outer loop): `http://localhost:8002/storefront/products/<sku>?click_id=<UUID>&ad_id=<AD_ID>`.

`shopify_mcp/` MCP server (6 tools), registered in `.mcp.json`:
`list_products()`, `get_product(sku)`, `list_orders(since?, ad_id?)`, `get_order(id)`, `get_revenue_summary(window?)`, `get_attribution(ad_id)`.

Catalog seed (`shopify_dtu/seed/apitherapy.json`): real SKUs — Propolis Tincture 30% 10ml (300 RSD), Bee Pollen 1000g (2000), Bee Bread 10g (1200), Linden Honey 500g/1000g (600/~1200). USDC at ~110 RSD/$1. Live demo SKU: Linden Honey 500g priced $3.00 USDC for the stage.

---

## 6. Creative crew (P3 produces; P5 consumes)

Python package `creative_crew/` exposing one async entrypoint the outer loop calls:

```python
async def generate_creative(
    brand: dict,            # name, voice, products, audience
    hook: str | None = None,        # reuse a specific hook (for rotation)
    derivative_of: str | None = None,  # creative_id this derives from
    fix_hint: str | None = None,    # e.g. Meta review_feedback to address on regen
) -> Creative
```

`Creative` = `{creative_id, hook, primary_text, headline, cta, image_url, persona, value_driver, qa_score, approved: bool, reject_reason: str | None, cost_usdc}`.

Internally runs **Strategist → Creator → Editor**:
- Strategist: chooses persona × value-driver, writes curiosity-gap hook + Hook→Story→CTA copy + a distinct opening-visual prompt.
- Creator: calls inference_proxy `/v1/images/generate` via pay MCP `curl` (x402). Returns `image_url`, `cost_usdc`.
- Editor: scores against the 12-point checklist (0–10 each); `approved = score_gate_passed`; on reject sets `reject_reason`; checks FTC compliance.

Each role is a Claude Agent SDK sub-agent (or a `query()` call) loading its skill file. Skill files live at:
`creative_crew/skills/ads-strategist.md`, `ads-creator.md`, `ads-editor.md` (packed from the video transcripts — content provided to P3).

The outer loop (P5) handles the regenerate loop: if `approved == False`, call `generate_creative(..., fix_hint=reject_reason)` again.

---

## 7. Wallets (devnet, via pay.sh)

| Wallet | Role |
|---|---|
| `shopify_owner` (pay account) | agent signer; ALSO receives customer USDC checkout (revenue) |
| `dtu-treasury` | receives ad-account `/topup` settles |
| `inference-treasury` | receives inference_proxy settles |
| `owner-pocket` | surplus-return destination |

Exact addresses, mint, feePayer, network CAIP: read from `.env` and `~/.config/pay/accounts.yml` (devnet block). Do not invent new addresses.

---

## 8. Worktree + parallelism

| Phase | Worktree branch | Depends on | Parallel group |
|---|---|---|---|
| P0 | `feat/p0-preflight` | — | run FIRST, alone |
| P1 | `feat/p1-inference-proxy` | P0 merged | group A |
| P2 | `feat/p2-shopify-storefront` | P0 merged | group A |
| P3 | `feat/p3-creative-crew` | P0 merged (inference_proxy stubbed) | group A |
| P4 | `feat/p4-ads-manager-ui` | P0 merged | group A |
| P5 | `feat/p5-outer-loop` | P1+P2+P3 merged | sequential |
| P6 | `feat/p6-cockpit` | P5 merged | sequential |

Each worktree created via superpowers:using-git-worktrees. Each phase merged to `main` after review (superpowers:requesting-code-review) before dependents start. `pytest` must stay green at every merge.
