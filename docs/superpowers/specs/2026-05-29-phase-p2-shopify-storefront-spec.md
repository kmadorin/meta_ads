# Phase P2 — Shopify DTU + Storefront + Checkout Spec

**Date:** 2026-05-29
**Status:** Ready for implementation.
**Repo root:** `/Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/meta_ads`
**Worktree:** `feat/p2-shopify-storefront` · **Parallel group:** A (after P0 merged)

**Master design:** `docs/superpowers/specs/2026-05-29-creative-roulette-cleaned-design.md` (§4.1)
**Frozen contracts:** `docs/superpowers/specs/2026-05-29-shared-contracts.md` — this phase **OWNS §5**, **reuses §1** (x402 wire) and §7 (wallets). Conform exactly.

---

## 1. Goal

Build the third judge-facing surface: a Dawn-theme-skinned **Apitherapy** Shopify storefront on `:8002` where real customer revenue lands in the owner's Solana devnet wallet. Backed by a new `shopify_dtu/` FastAPI service (mirroring `dtu/` conventions) for products, orders, attribution, and a Poisson order-trickle tied to winning ads; a Solana-native checkout (Solflare browser sign **and** Solana Pay QR); and a `shopify_mcp/` MCP server (6 tools) registered in `.mcp.json`.

This is the revenue half of the "agent earns money" claim. The agent ships ads (Meta DTU), customers click ad links into this storefront, buy honey, and USDC settles to the owner wallet — attributed back to the winning ad.

---

## 2. Scope

In scope (= shared-contracts §5):

- `shopify_dtu/` FastAPI service on `:8002` mirroring `dtu/` layout: `db.py`, `main.py`, `errors.py`, `routes/`, `solana_pay.py`, `order_sim.py`, `seed/apitherapy.json`.
- DB tables: `products`, `orders`, `attribution_clicks`, `webhooks`.
- Storefront endpoints (§5): `GET /storefront/products`, `GET /storefront/products/{sku}`, `POST /storefront/checkout`, `GET /storefront/checkout/{ref}/status`, `POST /storefront/checkout/{ref}/submit_tx`.
- Admin/attribution endpoints (§5): `GET /admin/orders`, `GET /admin/orders/{id}`, `POST /attribution/click`, `GET /attribution/{ad_id}`.
- Server-rendered storefront HTML + vanilla JS (Dawn-like, Apitherapy amber-on-cream): home (announcement bar → header w/ cart-count bubble → hero → 4-up product grid → footer), PDP, cart drawer, one-page checkout with the Payment section replaced by Solana (Solflare connect+sign + Solana Pay QR).
- `solana_pay.py`: Solana Pay URI builder + `getSignaturesForAddress(REF)` reference poller (devnet RPC).
- `order_sim.py`: background Poisson order trickle tied to winning ads via DTU `GET /top_ad`; live-purchase override attributes real tx to `get_top_performing_ad_id()`.
- `shopify_mcp/` MCP server exposing the 6 tools, registered in `.mcp.json`.
- `scripts/start_all.sh` updated to launch `:8002`.
- `tests/shopify_dtu/` mirroring `tests/dtu/` style.

---

## 3. Inputs (read, do not re-derive)

- **x402 wire (§1):** canonical in `dtu/x402_asgi.py`. Checkout itself is **not** x402-gated (customer pays via Solflare/QR, not the agent's pay MCP). Reuse §1 only if a future gated route is added; not required for P2.
- **Solana constants:** read from `.env` via `os.environ` — `SOLANA_RPC`, `SOLANA_NETWORK_CAIP`, `USDC_MINT_DEVNET`, and the owner wallet. There is **no** owner-wallet env var yet; P2 adds `SHOPIFY_OWNER_WALLET` to `.env`/`.env.example` (contracts §7 `shopify_owner` receives customer USDC). Never hardcode addresses in source — read `os.environ`, with a clearly-marked devnet fallback constant only in tests.
- **DTU `GET /top_ad`** (produced by P0): `{"ad_id": str}`, ranked by ROAS. Shopify DTU calls `http://localhost:8000/top_ad` for attribution override. During P2 standalone dev, the call is wrapped so a connection failure falls back to `ad_id=None` (order still written).
- **Catalog seed:** real SKUs in §4. USDC at **~110 RSD/$1**. Live demo SKU = Linden Honey 500g priced **$3.00 USDC** for the stage.
- **Real product images** live under `https://www.apitherapy.rs/api/media/products/`. Do **not** block on fetching — use `image_url` strings pointing at local placeholder paths (`/storefront/static/img/<sku>.svg`) or the apitherapy.rs URL; describe, do not download.

---

## 4. Catalog (seed — `shopify_dtu/seed/apitherapy.json`)

Tagline: **"Nature in service of health"**. USDC = `round(price_rsd / 110, 2)` except the live demo SKU.

| sku | title | variant | price_rsd | price_usdc | category |
|---|---|---|---|---|---|
| `propolis-tincture-30-10ml` | Propolis Tincture 30% | 10ml | 300 | 2.73 | tincture |
| `bee-pollen-1000g` | Bee Pollen | 1000g | 2000 | 18.18 | pollen |
| `bee-bread-perga-10g` | Bee Bread (Perga) | 10g | 1200 | 10.91 | perga |
| `linden-honey-500g` | Linden Honey Fruška Gora | 500g | 600 | **3.00** (demo override) | honey |
| `linden-honey-1000g` | Linden Honey Fruška Gora | 1000g | 1200 | 10.91 | honey |
| `acacia-honey-500g` | Acacia Honey (Bagrem) | 500g | 650 | 5.91 | honey |
| `sunflower-honey-500g` | Sunflower Honey (Suncokret) | 500g | 550 | 5.00 | honey |
| `meadow-honey-500g` | Meadow Honey (Livadski) | 500g | 600 | 5.45 | honey |

Live demo SKU = `linden-honey-500g` at **$3.00 USDC**. 4-up grid shows the first 4 (propolis, bee pollen, bee bread, linden honey 500g); remaining pad the collection.

---

## 5. Outputs (file structure — exact paths)

```
shopify_dtu/
  __init__.py
  db.py                      # SCHEMA (products, orders, attribution_clicks, webhooks), init_db, db(), get_conn, iso_now, order_id()
  errors.py                  # JSON error handlers (mirror dtu/errors.py shape, generic JSON)
  main.py                    # FastAPI app, lifespan (init_db + seed load + order_sim task), router registration, static mount
  solana_pay.py              # build_solana_pay_uri(...), new_reference_keypair(), poll_reference(ref_pubkey) -> tx_sig|None
  order_sim.py               # poisson_should_emit(rate, dt), order_sim_loop(), fetch_top_ad_id()
  seed/
    apitherapy.json          # catalog seed (table §4)
  routes/
    __init__.py
    products.py              # GET /storefront/products, GET /storefront/products/{sku}
    checkout.py              # POST /storefront/checkout, GET .../status, POST .../submit_tx
    orders.py                # GET /admin/orders, GET /admin/orders/{id}
    attribution.py           # POST /attribution/click, GET /attribution/{ad_id}
    storefront_ui.py         # GET / (home), GET /product/{sku} (PDP), GET /checkout (page) — server-rendered HTML
  static/
    storefront.css           # Apitherapy amber-on-cream Dawn skin
    storefront.js            # cart drawer, qty stepper, Solflare connect+sign, Solana Pay QR render, status poll

shopify_mcp/
  __init__.py
  __main__.py                # python -m shopify_mcp
  server.py                  # FastMCP("shopify"), 6 tools, main() -> stdio

tests/shopify_dtu/
  __init__.py
  conftest.py                # isolate_db fixture + async client fixture (mirror tests/conftest.py)
  test_products.py
  test_checkout.py
  test_attribution.py
  test_orders.py
  test_solana_pay.py
  test_storefront_ui.py
  test_order_sim.py
tests/shopify_mcp/
  __init__.py
  test_mcp_handshake.py      # tools/list returns 6 tools; each callable

# Modified
.mcp.json                    # add "shopify" server
scripts/start_all.sh         # launch uvicorn shopify_dtu.main:app --port 8002
.env / .env.example          # add SHOPIFY_OWNER_WALLET, SHOPIFY_PORT=8002
```

### 5.1 Endpoint contracts (verbatim from §5)

- `GET /storefront/products` → `[{sku, title, price_rsd, price_usdc, image_url, category, description}]`
- `GET /storefront/products/{sku}` → product detail object; if query has `?click_id=&ad_id=`, INSERT into `attribution_clicks`.
- `POST /storefront/checkout` body `{sku, click_id?}` → `{solana_pay_uri, reference_pubkey, recipient_address, amount_usdc, mint}`
- `GET /storefront/checkout/{ref}/status` → `{paid: bool, tx_sig?, order_id?}`
- `POST /storefront/checkout/{ref}/submit_tx` body `{tx_sig}` → `{paid: bool, order_id?}` (Solflare path posts after signing; server still confirms via reference poll)
- `GET /admin/orders` → `{data: [order, ...]}`; `GET /admin/orders/{id}` → order
- `POST /attribution/click` body `{ad_id, click_id, sku?}` → `{ok: true}`
- `GET /attribution/{ad_id}` → `{ad_id, clicks: int, orders: int, revenue_usdc: float, rows: [...]}` (ROAS-ready joined rows)

### 5.2 Solana Pay URI (verbatim from §5)

```
solana:<OWNER_WALLET>?amount=<USDC>&spl-token=<USDC_MINT>&reference=<REF_PUBKEY>&label=Apitherapy&message=<DESC>&memo=ad_<AD_ID>
```

Server polls `getSignaturesForAddress(REF_PUBKEY)` on devnet RPC. Both Solflare and QR paths share the **same** reference pubkey so they land in one poll.

### 5.3 Ad link format & attribution join (verbatim from §5)

Ad creative `link` (set by outer loop P5): `http://localhost:8002/storefront/products/<sku>?click_id=<UUID>&ad_id=<AD_ID>`.
- PDP records the click (`attribution_clicks`).
- Checkout carries `click_id` → order joins to the click → `ad_id`.
- **Live-purchase override:** when a real (non-`sim_`) tx confirms with no resolvable `click_id`/`ad_id`, attribute the order to `fetch_top_ad_id()` (DTU `get_top_performing_ad_id()`).

### 5.4 Order trickle (verbatim from §5)

Background Poisson loop. Sim orders carry `tx_sig` prefixed `sim_`; real purchases carry the real devnet sig. Rate biased toward the current top ad via DTU `GET /top_ad`.

### 5.5 shopify_mcp tools (verbatim from §5)

`list_products()`, `get_product(sku)`, `list_orders(since?, ad_id?)`, `get_order(id)`, `get_revenue_summary(window?)`, `get_attribution(ad_id)`. Each calls the `:8002` HTTP API via `httpx` (`SHOPIFY_BASE_URL`, default `http://localhost:8002`). Registered in `.mcp.json` as server `"shopify"`.

---

## 6. UI requirements — Dawn "this is Shopify" tells

Skin: amber (`#B8860B`/`#C8932A` accents) on cream (`#FBF6EC`), serif headings (e.g. `Georgia`/`"Playfair Display"` stack), sans body (system sans), square-cornered buttons, generous whitespace. Every tell below MUST be present:

1. **Announcement bar** — thin top strip ("Free shipping across Serbia · Nature in service of health").
2. **Header** with cart icon + **count bubble** (updates from JS cart state).
3. **Hero** band with tagline + CTA.
4. **4-up product grid** (collection) with a **Filter + Sort bar** above it.
5. **PDP:** image gallery, title, price (RSD + USDC), **variant selector 500g/1000g**, **qty stepper** (− n +), **"Add to cart" (outlined) + "Buy it now" (filled)** pair, collapsible **description accordion**, **PDO trust badge**.
6. **Cart drawer** slides in **from the right**.
7. **One-page checkout:** left-column form steps + **sticky right-column order summary**; "**Taxes and shipping calculated at checkout**" microcopy.
8. **Payment section replaced** by: "**Pay with USDC (Solana)**" → Solflare browser connect+sign (detect `window.solflare`, `signAndSendTransaction` devnet USDC transfer to owner wallet, post `tx_sig` to `/submit_tx`) **and** a Solana Pay **QR** (render the `solana:` URI). Show total in **RSD + USDC** (~110 RSD/$1).

---

## 7. Acceptance (smoke)

1. **Products list:** `GET /storefront/products` returns ≥4 SKUs incl. `linden-honey-500g` with `price_usdc == 3.0`.
2. **Checkout URI:** `POST /storefront/checkout {"sku":"linden-honey-500g"}` returns `solana_pay_uri` starting `solana:` and containing `spl-token=`, `reference=`, `amount=3`; plus `reference_pubkey`, `recipient_address`, `mint`.
3. **Pay → order written:** with `solana_pay.poll_reference` mocked to return a tx_sig, `POST /storefront/checkout/{ref}/submit_tx {"tx_sig":...}` (or status poll) flips `paid: true` and writes an order retrievable at `GET /admin/orders/{id}`.
4. **Attribution join:** click recorded via `GET /storefront/products/{sku}?click_id=C1&ad_id=A1` (or `POST /attribution/click`), then an order with that `click_id` → `GET /attribution/A1` returns linked order count ≥1 and revenue.
5. **MCP:** `tools/list` over `shopify_mcp` returns exactly **6** tools (`list_products, get_product, list_orders, get_order, get_revenue_summary, get_attribution`); each is callable against a running `:8002` (or stubbed `httpx`).
6. **UI smoke:** `GET /` 200 + contains announcement bar text + cart-count element; `GET /product/linden-honey-500g` 200 + contains "Add to cart" and "Buy it now"; `GET /checkout` 200 + contains "Pay with USDC (Solana)" and "Taxes and shipping calculated at checkout".
7. `pytest tests/shopify_dtu tests/shopify_mcp` green; existing `pytest` stays green.

---

## 8. Non-goals

- **No real Shopify OAuth / Admin API** — this is a mimic, JSON + server-rendered HTML only.
- **No multi-line-item checkout** — single-SKU checkout (qty handled in cart UI, but the checkout/pay flow targets one SKU at the demo price). Cart can show multiple items visually; the demo path pays the single demo SKU.
- **No real shipping/tax engine** — "Taxes and shipping calculated at checkout" is microcopy only.
- **No live image generation / download** — placeholder or remote image URLs only.
- **No on-chain transfer construction in tests** — the Solflare `signAndSendTransaction` path runs only in the browser; tests mock the RPC reference poll.
- **No changes to DTU (`dtu/`)** — Shopify DTU is a separate service; it only *reads* DTU `GET /top_ad` over HTTP.
