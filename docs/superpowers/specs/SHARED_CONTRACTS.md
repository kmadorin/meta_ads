# SHARED_CONTRACTS — Creative Roulette

Canonical schemas, paths, env vars, wire formats. Every bundle reads this. **Do not invent shapes not in this file.** If a shape is missing here, add it here first, then implement.

---

## 1. Repo layout

```
creative-roulette/
├── .env                              # gitignored; copy from .env.example
├── .env.example
├── requirements.txt                  # consolidated Python deps
├── README.md
├── docs/superpowers/specs/           # this directory
├── policies/
│   ├── spending-cap.json             # OWS policy declarative + executable pointer
│   └── spending-cap.py               # OWS executable policy
├── seed/
│   ├── seed_ads.json                 # hand-curated 30 candle ads
│   └── images/                       # JPGs referenced by seed_ads.json
├── dtu/
│   ├── __init__.py
│   ├── main.py                       # FastAPI app entrypoint
│   ├── db.py                         # SQLite helpers + schema init
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── campaigns.py
│   │   ├── adsets.py
│   │   ├── ads.py
│   │   ├── adcreatives.py
│   │   ├── insights.py
│   │   ├── topup.py                  # x402-gated
│   │   └── sim.py                    # /sim/clock /sim/time /sim/seed
│   ├── lifecycle.py                  # FSM
│   ├── insights_sampler.py           # beta-distribution generator
│   ├── x402_middleware.py            # x402 server config
│   └── parsers.py                    # Meta form-encoded body parser
├── image_proxy/
│   ├── __init__.py
│   └── main.py                       # separate FastAPI service
├── meta_ads_mcp/                     # cloned/forked at build time
│   └── (override: meta_ads_mcp/core/api.py)
├── agent/
│   ├── system_prompt.md
│   └── brief.example.json
├── dashboard/
│   └── app.py                        # Streamlit
└── scripts/
    ├── start_all.sh                  # tmux/multi-terminal launcher
    └── smoke.sh                      # end-to-end smoke test
```

**Naming rule**: snake_case modules. No hyphens in directory names that Python imports.

---

## 2. Environment variables (.env.example)

```dotenv
# AI
ANTHROPIC_API_KEY=sk-ant-...
OPENAI_API_KEY=sk-...

# OWS
OWS_WALLET=creative-roulette
OWS_KEY=ows_key_...                   # issued by `ows key create`

# Meta MCP swap
META_TARGET=DTU                       # DTU | REAL
DTU_BASE_URL=http://localhost:8000
DTU_TOKEN=dtu-dev                     # token MCP passes to DTU, ignored server-side

# Sim
SIM_MULTIPLIER=4800                   # 4800x = 1 sim-day per 18s

# Solana
SOLANA_RPC=http://127.0.0.1:8899      # local Surfpool; or https://402.surfnet.dev
SOLANA_NETWORK_CAIP=solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1   # devnet
USDC_MINT_DEVNET=4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU
DTU_TREASURY=                         # filled at build time from `ows wallet info`

# x402
X402_FACILITATOR_URL=https://x402.org/facilitator

# Service ports
DTU_PORT=8000
IMAGE_PROXY_PORT=8001
DASHBOARD_PORT=8501
```

**Port assignments are fixed.** Do not move without updating every consumer.

---

## 3. SQLite schema (dtu/db.py)

```sql
CREATE TABLE IF NOT EXISTS campaigns (
    id              TEXT PRIMARY KEY,            -- "120211234567890"
    account_id      TEXT NOT NULL,               -- "act_X"
    name            TEXT NOT NULL,
    objective       TEXT NOT NULL,               -- "OUTCOME_SALES" etc.
    status          TEXT NOT NULL DEFAULT 'PAUSED',
    buying_type     TEXT NOT NULL DEFAULT 'AUCTION',
    special_ad_categories_json TEXT NOT NULL DEFAULT '[]',
    created_at      TEXT NOT NULL                -- ISO-8601 sim-time
);

CREATE TABLE IF NOT EXISTS adsets (
    id              TEXT PRIMARY KEY,
    account_id      TEXT NOT NULL,
    campaign_id     TEXT NOT NULL,
    name            TEXT NOT NULL,
    daily_budget    INTEGER NOT NULL,            -- USDC cents
    billing_event   TEXT NOT NULL,
    optimization_goal TEXT NOT NULL,
    bid_strategy    TEXT NOT NULL DEFAULT 'LOWEST_COST_WITHOUT_CAP',
    targeting_json  TEXT NOT NULL,               -- raw JSON blob from Meta input
    status          TEXT NOT NULL DEFAULT 'PAUSED',
    start_time      TEXT,
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS adcreatives (
    id              TEXT PRIMARY KEY,
    account_id      TEXT NOT NULL,
    name            TEXT NOT NULL,
    object_story_spec_json TEXT NOT NULL,
    image_url       TEXT,
    body_text       TEXT,
    hook_category   TEXT,                        -- inferred from body_text via embed nearest-neighbor
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ads (
    id              TEXT PRIMARY KEY,
    account_id      TEXT NOT NULL,
    name            TEXT NOT NULL,
    adset_id        TEXT NOT NULL,
    creative_id     TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'PAUSED',
    review_status   TEXT NOT NULL DEFAULT 'PENDING_REVIEW',
    review_feedback TEXT,                        -- populated on REJECTED
    lifecycle_state TEXT NOT NULL DEFAULT 'PENDING_REVIEW',
                                                 -- PENDING_REVIEW|ACTIVE|LEARNING|STEADY|FATIGUING|REJECTED|KILLED
    state_entered_at TEXT NOT NULL,
    fingerprint     TEXT,                        -- hash of body_text+image_url for nearest-neighbor
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS insights_snapshots (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ad_id           TEXT NOT NULL,
    sim_day         INTEGER NOT NULL,
    impressions     INTEGER NOT NULL,
    clicks          INTEGER NOT NULL,
    ctr             REAL NOT NULL,
    cpm             REAL NOT NULL,
    spend_cents     INTEGER NOT NULL,
    conversions     INTEGER NOT NULL,
    purchase_roas   REAL NOT NULL,
    captured_at     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS account_balance (
    account_id      TEXT PRIMARY KEY,
    balance_cents   INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS tx_log (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    kind            TEXT NOT NULL,               -- topup|inference|image_gen|decision
    amount_usdc_cents INTEGER,
    tx_signature    TEXT,
    note            TEXT,
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS decision_log (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    sim_time        TEXT NOT NULL,
    action          TEXT NOT NULL,               -- e.g. "kill_ad" "scale_budget" "generate_derivative"
    target_id       TEXT,
    reasoning       TEXT NOT NULL,
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sim_state (
    key             TEXT PRIMARY KEY,
    value           TEXT NOT NULL
);
-- keys: epoch_real (UNIX ts of sim-time t=0), multiplier
```

**Money unit**: integer cents everywhere in DB. USDC has 6 decimals on chain — convert at x402 boundary (1 cent USDC = 10000 micro-USDC base units).

**IDs**: synthetic snowflake-style 15-digit numeric string. Generator: `1202` + base36(time-ns)[:11] padded.

---

## 4. Meta-shaped HTTP wire formats (DTU)

All write endpoints accept `application/x-www-form-urlencoded`. Nested objects (`targeting`, `object_story_spec`, `special_ad_categories`) arrive as JSON-encoded strings inside form fields. `parsers.py` provides `parse_meta_form(request) -> dict` that auto-JSON-parses any field whose value starts with `{` or `[`.

All endpoints accept `access_token` as query param OR form field (Meta accepts both). DTU ignores its value when `META_TARGET=DTU`.

### Campaigns

```
POST /act_{account_id}/campaigns
Body (form): name, objective, status?, special_ad_categories?, buying_type?
→ 200 {"id": "<snowflake>"}

GET /act_{account_id}/campaigns
→ 200 {"data": [...], "paging": {"cursors": {...}}}

POST /{campaign_id}
Body (form): name?, status?
→ 200 {"success": true}
```

### Adsets

```
POST /act_{account_id}/adsets
Body: name, campaign_id, daily_budget, billing_event, optimization_goal,
      bid_strategy?, targeting (JSON-string), status?, start_time?
→ 200 {"id": "<snowflake>"}

POST /{adset_id}
Body: name?, daily_budget?, status?
→ 200 {"success": true}
```

### Ad creatives

```
POST /act_{account_id}/adcreatives
Body: name, object_story_spec (JSON-string)
→ 200 {"id": "<snowflake>"}
```

### Ads

```
POST /act_{account_id}/ads
Body: name, adset_id, creative (JSON-string {"creative_id": "..."}), status?
→ 200 {"id": "<snowflake>", "review_status": "PENDING_REVIEW"}

POST /{ad_id}
Body: name?, status?
→ 200 {"success": true}
```

### Insights

```
GET /act_{account_id}/insights?level=ad&date_preset=last_7d
GET /{ad_id}/insights?date_preset=last_7d
→ 200 {
  "data": [{
    "ad_id": "<id>",
    "impressions": "1847",        # strings, Meta convention
    "clicks": "37",
    "ctr": "2.00",
    "cpm": "8.42",
    "spend": "15.55",
    "conversions": [{"action_type":"offsite_conversion.fb_pixel_purchase","value":"4"}],
    "purchase_roas": [{"action_type":"omni_purchase","value":"3.21"}],
    "date_start": "2026-05-15",
    "date_stop": "2026-05-15"
  }],
  "paging": {"cursors": {"before":"...","after":"..."}}
}
```

### Errors

```
4xx → {"error": {"message": "<human>", "code": <int>, "error_subcode": <int|null>}}
```

Codes used: 100 (validation), 190 (auth — DTU never returns this), 4 (rate limit — DTU never returns this), 200 (generic write fail).

**FastAPI must register a global 404 + 500 handler returning the Meta-shaped error body** (not the default `{"detail": "Not Found"}`). Pipeboard MCP's response parser expects `{"error": {...}}`.

### FastAPI route ordering rule

Meta updates use bare node IDs at root: `POST /{ad_id}`. To avoid catching `/sim/*` or `/act_*/*`, declare routers in this order:

1. `/sim/*` (sim.py)
2. `/act_{account_id}/*` (campaigns, adsets, ads, adcreatives, insights, topup)
3. `/seed/peek` (peek route)
4. `/decision` (decision log writer)
5. `/dashboard/state` (optional aggregator)
6. **Catchall last**: `POST /{node_id}` and `GET /{node_id}` (updates) — checked against all four object tables by ID lookup; first hit wins.

### Decision log writer

```
POST /decision
Body (JSON): {"action": "kill_ad", "target_id": "<ad_id>", "reasoning": "..."}
→ 200 {"id": <int>}
```

Server stamps `sim_time` and `created_at`.

### Seed peek (read-only, unpaid)

```
GET /seed/peek?n=5&hook=transformation
→ 200 {"data": [{"page_name": "...", "body_text": "...", "hook_category": "...", "image_path": "...", "approx_ctr": 2.4, "approx_roas": 3.1}, ...]}
```

If `hook` omitted, samples uniformly across categories.

### Sim clock

```
GET  /sim/time              → {"now": "2026-05-15T12:34:56", "sim_day": 2, "multiplier": 4800}
POST /sim/clock              body {"multiplier": 4800} → {"multiplier": 4800}
POST /sim/seed               body {"path": "./seed/seed_ads.json"} → {"loaded": 30}
POST /sim/tick               body {"sim_days": 1} → advances state explicitly (for tests)
```

### Top-up (x402-gated, custom — not in Meta)

```
POST /act_{account_id}/topup
Body (JSON): {"amount_usdc": "25.00"}

→ 402 Payment Required (per x402 spec)
{
  "x402Version": 1,
  "error": "X-PAYMENT required",
  "accepts": [{
    "scheme": "exact",
    "network": "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1",
    "maxAmountRequired": "25000000",      # micro-USDC, 6 decimals
    "asset": "<USDC_MINT_DEVNET>",
    "payTo": "<DTU_TREASURY>",
    "resource": "http://localhost:8000/act_X/topup",
    "description": "Top up ad account X with 25 USDC",
    "mimeType": "application/json",
    "maxTimeoutSeconds": 60
  }]
}

# Retry with X-PAYMENT header (base64 PaymentPayload)
→ 200 {"new_balance_cents": 7500, "tx_signature": "5j7s..."}
   X-PAYMENT-RESPONSE: <base64 SettlementResponse>
```

### Image proxy

```
POST http://localhost:8001/image/generate
Body (JSON): {"prompt": "..."}

→ 402 (same x402 shape, $0.04 USDC per image)
→ 200 {"url": "http://localhost:8001/img/<sha256>.png", "cache_hit": false}
```

---

## 5. OWS contracts

### Wallet + key creation (build-time)

```bash
ows wallet create --name creative-roulette
# captures address: store in .env as DTU_TREASURY? No — DTU treasury is separate keypair.
# Actually: agent wallet = creative-roulette. DTU treasury = generated separately
# by `ows wallet create --name dtu-treasury`, its solana address goes in .env DTU_TREASURY.

ows wallet create --name dtu-treasury
ows wallet info dtu-treasury        # extract solana address → DTU_TREASURY

ows policy create --file ./policies/spending-cap.json
ows key create --name claude-agent \
  --wallet creative-roulette \
  --policy spending-cap \
  --expires-at 2026-05-16T08:00:00Z
# returns ows_key_... → store in .env OWS_KEY
```

### Policy file shape

`policies/spending-cap.json`:

```json
{
  "id": "spending-cap",
  "name": "Creative Roulette Spending Cap",
  "version": 1,
  "created_at": "2026-05-15T08:00:00Z",
  "rules": [
    {"type": "allowed_chains", "chain_ids": ["solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1"]},
    {"type": "expires_at", "timestamp": "2026-05-16T08:00:00Z"}
  ],
  "executable": "/abs/path/to/policies/spending-cap.py",
  "action": "deny"
}
```

The `executable` path MUST be absolute. Use `$(pwd)/policies/spending-cap.py` at install time.

### Executable policy I/O

Stdin JSON (OWS schema):

```json
{
  "chain_id": "solana:...",
  "wallet_id": "<uuid>",
  "api_key_id": "<uuid>",
  "transaction": {"to": "<base58 recipient>", "value": "<micro-USDC string>", "raw_hex": "..."},
  "timestamp": "ISO-8601"
}
```

Stdout JSON: `{"allow": true}` or `{"allow": false, "reason": "<text>"}`. Exit non-zero / >5s / invalid JSON → deny.

Ledger path: `~/.ows/ledgers/creative-roulette.jsonl` (one JSON object per line).

### Agent uses

```bash
# Paid HTTP call (agent does this for every external API hit):
ows pay request <url> --method POST --body '<json>' --headers 'X-Foo: bar' \
  --wallet creative-roulette --json
# Output: {"status": 200, "body": "...", "tx_signature": "..."}
```

`ows pay request` handles 402 → sign → retry transparently. Policy fires before each signing.

---

## 6. Pipeboard MCP fork patch

**Single override point**: `meta_ads_mcp/core/api.py` line ~35.

Patch (apply during C4):

```python
import os

DTU_MODE = os.environ.get("META_TARGET") == "DTU"
DTU_BASE_URL = os.environ.get("DTU_BASE_URL", "http://localhost:8000")
META_GRAPH_API_VERSION = "v24.0"
META_GRAPH_API_BASE = DTU_BASE_URL if DTU_MODE else f"https://graph.facebook.com/{META_GRAPH_API_VERSION}"
```

In `make_api_request`:
- If `DTU_MODE` and no `access_token`: set `access_token = os.environ.get("DTU_TOKEN", "dtu-dev")`.
- If `DTU_MODE`: skip `appsecret_proof` computation.

Tools to keep registered (all under `meta_ads_mcp/core/`): `create_campaign`, `create_adset`, `create_ad_creative`, `create_ad`, `update_ad`, `get_insights`. All other tools may remain registered; DTU returns 404 cleanly.

Run as: `python -m meta_ads_mcp` (FastMCP stdio).

---

## 7. seed_ads.json shape

```json
[
  {
    "id": "seed_001",
    "page_name": "Otherland",
    "body_text": "Stop apologizing for your living room.",
    "hook_category": "transformation",
    "visual_style": "lifestyle",
    "image_path": "seed/images/seed_001.jpg",
    "approx_ctr": 2.4,
    "approx_roas": 3.1,
    "source_url": "https://www.facebook.com/ads/library/?id=..."
  }
]
```

`hook_category` ∈ {FOMO, social-proof, save-time, premium, transformation, problem-aware, problem-unaware}.
`visual_style` ∈ {flat-lay, lifestyle, before-after, UGC-style, animation}.

Nearest-neighbor lookup: embed `body_text` via sentence-transformers (or hash-bag for speed), find closest seed → seed.approx_ctr ± noise drives the beta-distribution mean for sampler.

---

## 8. Sim time

- `sim_state` table holds `epoch_real` (UNIX seconds at t=0) and `multiplier`.
- `sim_now()` = epoch_real + (real_now - epoch_real_unix_marker) * multiplier. Implementation in `dtu/lifecycle.py:sim_now()`.
- Lifecycle transition cadence (sim-time):
  - PENDING_REVIEW → ACTIVE: 30 sim-min (or 1-in-5 → REJECTED with `review_feedback`)
  - ACTIVE → LEARNING: instant
  - LEARNING → STEADY: after 24 sim-hours
  - STEADY → FATIGUING: after 4 sim-days
- Insights generated per ad on every state-transition AND on every `GET /insights` call (cached if within last 60 sim-sec).

---

## 9. Agent ↔ tools surface

Agent invokes (via MCP or Bash):
1. **Pipeboard MCP tools** (stdio MCP server `python -m meta_ads_mcp`) — campaign/adset/ad/insights CRUD
2. **Bash subprocess `ows pay request`** — paid HTTP to image proxy, Claude proxy (skip if using direct Anthropic SDK), DTU /topup
3. **Bash subprocess `curl http://localhost:8000/insights`** — unpaid sim/state queries
4. **Direct Anthropic SDK** for hook generation (no payment gate; PRD says "paid TX per call" but unpaid is simpler — count as scorecard cost only if image+topup TXs already prove payment-works)

Decision: **image gen + topup are the paid TXs** that prove scorecard axis 4. Inference and seed query stay unpaid for time budget. Demo narration claims "$0.10 USDC per inference" optionally.

---

## 10. Conventions

- All log lines: `[YYYY-MM-DD HH:MM:SS sim+Nd] <component> <message>` (sim-time in header).
- SQLite file: `dtu/dtu.sqlite` (gitignored).
- Image cache: `image_proxy/cache/<sha256>.png`.
- OWS ledger: `~/.ows/ledgers/creative-roulette.jsonl` (created on first signing).
- All Python: 3.11+. Pin in `requirements.txt`.
- All money: integer cents in code, micro-USDC strings on the wire.
- All IDs returned: strings, never integers.

## 11. Canonical decisions (post-review patches — supersede any conflicting plan text)

These resolve contract drift detected by the cross-plan review. **Every plan and implementation MUST follow these. Where a plan file says otherwise, this section wins.**

### 11.1 DB connection shape

`dtu/db.py` exposes TWO functions:

```python
from contextlib import contextmanager
from typing import Iterator
import sqlite3, os

DB_PATH = os.environ.get("DTU_DB_PATH", "dtu/dtu.sqlite")  # CANONICAL env name

@contextmanager
def db() -> Iterator[sqlite3.Connection]:
    """Context-manager form. Use everywhere except FastAPI Depends()."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()

def get_conn() -> Iterator[sqlite3.Connection]:
    """FastAPI dependency form. Use ONLY with Depends(get_conn)."""
    with db() as conn:
        yield conn
```

**Usage rule:**
- FastAPI route handlers: `conn = Depends(get_conn)`
- Background tasks, scripts, lifecycle loop: `with db() as conn:`
- **Never** `with get_conn() as c:` — generators do not implement `__enter__`.

### 11.2 DB env var name

**Canonical: `DTU_DB_PATH`**. Any plan referencing `DTU_SQLITE_PATH` or `CREATIVE_ROULETTE_DB` must rename. `dtu/db.py` reads `DTU_DB_PATH`; every other module reads the path via `dtu.db.DB_PATH` (not env directly).

### 11.3 ISO timestamp format

Internal-only: `iso_now()` returns `datetime.now(timezone.utc).isoformat()` (yields `2026-05-15T12:34:56.789012+00:00`). All DB columns store this. All `datetime.fromisoformat()` calls work on this.

Wire format on Meta-shaped responses: same string, NOT converted to `+0000`. The PRD's `+0000` example is reference-only — Pipeboard MCP and the agent prompt do not parse this field. If a tool insists on Meta's exact `+0000`, format only at the route boundary using `iso_now().replace('+00:00', '+0000')`.

### 11.4 FastAPI router registration order

`dtu/main.py` MUST call `register_routes(app)` once, in this order, after all routers are imported:

```python
def register_routes(app: FastAPI) -> None:
    from dtu.routes import sim, decision_log, seed_peek, campaigns, adsets, ads, adcreatives, insights, topup
    app.include_router(sim.router)
    app.include_router(decision_log.router)
    app.include_router(seed_peek.router)
    app.include_router(campaigns.router)
    app.include_router(adsets.router)
    app.include_router(ads.router)
    app.include_router(adcreatives.router)
    app.include_router(insights.router)
    app.include_router(topup.router)
    # Bundle 9 stretch routers go HERE (before catchall):
    try:
        from dtu.stretch import youtube, tiktok
        app.include_router(youtube.router)
        app.include_router(tiktok.router)
    except ImportError:
        pass
    # Catchall LAST:
    from dtu.routes import updates
    app.include_router(updates.router)
```

Bundle 2 plan's Task 12 (`main.py` wiring) must use this exact function. Bundles 3, 4, 9 do NOT re-register the catchall; they only add their routers to the imports list inside `register_routes()`.

### 11.5 Ad update field whitelist

`dtu/routes/updates.py` catchall update for ads MUST accept:

```python
AD_FIELDS = {"name", "status", "creative_id", "creative"}
ADSET_FIELDS = {"name", "status", "daily_budget"}
CAMPAIGN_FIELDS = {"name", "status"}
CREATIVE_FIELDS = {"name"}
```

When `creative_id` (or `creative.creative_id` JSON-string) lands on an ad update, also reset `review_status` to `PENDING_REVIEW`, clear `review_feedback`, and set `lifecycle_state = 'PENDING_REVIEW'`, `state_entered_at = iso_now()`. This is the hook Bundle 3's `reset_review_on_creative_change` provides — Bundle 2 calls it. Function lives in `dtu/lifecycle.py`; Bundle 2's `updates.py` imports it inside the request handler (deferred import to avoid Bundle 3 prereq at Bundle 2 build time — handle ImportError by skipping the reset).

### 11.6 OWS policy constants

```python
# policies/spending-cap.py
CAP_PER_DAY = 50_000_000          # micro-USDC, 50 USDC
CAP_PER_HOUR = 10_000_000          # micro-USDC, 10 USDC
```

Bundle 9 stretch policy:

```python
# policies/spending-cap-tight.py
CAP_PER_DAY = 50_000_000
CAP_PER_HOUR = 1_000_000           # 1 USDC — for live-deny demo
```

Any plan referencing `CAP_PER_HOUR_MICRO_USDC` must use `CAP_PER_HOUR`.

### 11.7 OWS ALLOWLIST membership

Single entry: `{DTU_TREASURY}` (Solana base58 address from `ows wallet info dtu-treasury`). Both `/topup` (Bundle 4 DTU) and image proxy (Bundle 4) send to the same treasury per design. The x402 facilitator does not receive funds — it's a verifier, not a recipient. Drop `FACILITATOR_ADDR` and `IMAGE_PROXY_ADDR` placeholders from any plan.

### 11.8 setup_ows.sh idempotency

Use template files: `policies/spending-cap.json.template` and `policies/spending-cap.py.template` checked into git with sentinels (`@@DTU_TREASURY@@`, `@@POLICY_ABS_PATH@@`). `scripts/setup_ows.sh` renders to `policies/spending-cap.json` and `policies/spending-cap.py` (gitignored). Re-running is safe.

### 11.9 x402 Python SDK uncertainty

Bundle 4 plan invents specific imports for `x402` Python SDK (`PaymentMiddlewareASGI`, `ExactSvmServerScheme`, etc.). The actual installed package may use different names. **Bundle 4's first build-time task is a 5-min spike**: `pip install x402 && python -c "import x402; help(x402)"`. Adjust imports based on real SDK. The wire-format tests (asserting 402 body shape) are SDK-agnostic and stay.

### 11.10 Agent prompt fix

Bundle 7's prompt references a balance check via `curl /act_X/balance-or-state`. Replace with `curl http://localhost:8000/dashboard/state` (provide simple read endpoint in Bundle 2 that returns aggregated state) OR direct SQLite read via Bash `sqlite3 dtu/dtu.sqlite "SELECT balance_cents FROM account_balance WHERE account_id='act_X'"`. Pick the sqlite3 path — fewer routes to add.

### 11.11 Bundle 3 module-attribute monkeypatch

When `dtu/lifecycle.py` calls `maybe_reject` from `dtu.review_feedback`, it MUST use module attribute lookup, not bound import:

```python
# dtu/lifecycle.py
from dtu import review_feedback  # module import
# ... later:
feedback = review_feedback.maybe_reject(ad_row)
```

Not `from dtu.review_feedback import maybe_reject` — that binds the name and breaks pytest monkeypatch.

### 11.12 Path correction for catchall updates

Bundle 3 Task 12 references `dtu/routes/ads.py` for the creative-change reset hook. **Wrong path.** The catchall update handler lives in `dtu/routes/updates.py` (Bundle 2). Bundle 3 modifies `dtu/routes/updates.py` to import and call `lifecycle.reset_review_on_creative_change`.
