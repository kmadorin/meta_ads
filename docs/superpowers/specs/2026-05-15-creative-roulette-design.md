---
name: creative-roulette-design
description: Hackathon design spec for Creative Roulette — autonomous Meta-ads marketing agent with OWS policy-gated spending on Solana devnet
metadata:
  type: spec
  hackathon: Money Agent Hackathon Round 3 (Startit, Belgrade)
  build_window: 2026-05-15 14:30–19:30 CET
---

# Creative Roulette — Design Spec

> Autonomous marketing agent. Brief + USDC budget in → 5 sim-day creative-test loop out, end-to-end. Every decision and every dollar logged on-chain inside an OWS policy envelope.

**Companion docs:**
- [[SHARED_CONTRACTS]] — canonical schemas, paths, wire formats. Every bundle reads this first.
- [[roulette_prd]] (`r3/roulette_prd.md`) — full product framing, demo script, judge Q&A.

---

## 1. Goals & non-goals

### Goals

1. Pass hackathon's pass/fail gate: **functioning on-chain Solana+USDC payment** during live demo.
2. Hit 9-10 on all four scorecard axes: autonomous, AI-required, trustable-with-money, payments-work.
3. Single 90-second demo that runs the full loop reliably 3 times in a row.
4. Live policy-deny moment (tighten OWS cap mid-demo → next TX blocked at signing layer).

### Non-goals

1. Real Meta integration (`META_TARGET=REAL` is a one-env-var flip, not a build task).
2. Real ad spend, real production keys.
3. Polish beyond what the 90-second demo shows.
4. Cross-platform reallocation (YouTube/TikTok = stubs only, see [[bundle-9]]).
5. Multi-tenant, fiat bridge, policy marketplace (post-hackathon roadmap).

---

## 2. Top-level architecture

```
┌────────────────────────────────────────────────────────────────┐
│ OWNER                                                            │
│ - writes brief                                                   │
│ - funds wallet                                                   │
│ - installs policy                                                │
└──────────────────┬─────────────────────────────────────────────┘
                   │ provisions ows_key_… and .env
                   ▼
┌────────────────────────────────────────────────────────────────┐
│ AGENT (Claude Code with MCP tools)                              │
│                                                                  │
│  MCP servers loaded:                                            │
│    - meta-ads-mcp (Pipeboard fork, META_TARGET=DTU)              │
│    - filesystem (optional, for reading seed_ads.json)            │
│                                                                  │
│  Bash subprocess calls (per turn):                              │
│    - `ows pay request <url>` for paid HTTP (image proxy, topup) │
│    - `curl http://localhost:8000/insights` for unpaid sim reads │
└──┬────────────────┬──────────────────┬────────────────┬────────┘
   │ MCP            │ Bash             │ Bash            │ Anthropic
   │ stdio          │ ows pay request   │ curl            │ SDK
   ▼                ▼                  ▼                ▼ direct
┌──────────┐  ┌──────────────┐  ┌──────────────┐   (hook gen)
│Pipeboard │  │ OWS          │  │ DTU FastAPI  │
│MCP fork  │──┤ signing +    │  │ (port 8000)  │
│(stdio)   │  │ policy gate  │  │              │
└────┬─────┘  │              │  │ - CRUD       │
     │HTTP    │ executable   │  │ - lifecycle  │
     │POST    │ policy fires │  │ - insights   │
     ▼        │ each sign    │  │ - /topup     │
┌──────────┐  └──────┬───────┘  │   (x402)     │
│DTU       │◄────────┼──────────┤ - /sim       │
│FastAPI   │         │          └─────┬────────┘
└──────────┘         │                │
                     │ submits        │ writes events
                     ▼                ▼
              ┌────────────┐    ┌──────────────────┐
              │ Surfpool   │    │ Streamlit        │
              │ devnet     │    │ dashboard        │
              │ 127.0.0.1  │    │ (port 8501)      │
              │ :8899      │    │ - ad cards       │
              │ :18488 UI  │    │ - wallet gauge   │
              └────────────┘    │ - tx feed        │
                                │ - decision log   │
                                └──────────────────┘

External (also reached via `ows pay request`):
  - Image proxy (port 8001) → OpenAI gpt-image-1
```

**Why this shape:**
- DTU as central simulator means every agent action lands in observable state.
- OWS sits in front of every Solana TX — policy demo is universal, not endpoint-specific.
- Pipeboard MCP fork means agent's tool surface IS production-grade Meta — judges can verify the swap is one env var.
- Streamlit dashboard polls SQLite, not the agent — decoupled, visible, fast.

---

## 3. Bundles overview

Nine bundles. Each owns disjoint files. Each has scope / contract / acceptance / fallback / time-budget. Build order in §4.

| Bundle | Owner area | Time | Critical? |
|---|---|---|---|
| [[bundle-1]] Repo scaffold | Foundation | 10m | Yes |
| [[bundle-2]] DTU core + CRUD | DTU server | 65m | Yes |
| [[bundle-3]] DTU lifecycle + insights + review-feedback | DTU server | 75m | Yes |
| [[bundle-4]] x402 + image proxy + ows-pay integration | Payment | 70m | Yes |
| [[bundle-5]] OWS wallet + policy + audit | Trust | 30m | Yes |
| [[bundle-6]] Pipeboard MCP fork | Agent surface | 30m | Yes |
| [[bundle-7]] Agent prompt + decision policies + wiring | Agent | 60m | Yes |
| [[bundle-8]] Dashboard | Visibility | 40m | Solo-cuttable |
| [[bundle-9]] Seed data + demo + stretch | Polish | 50m | Mixed |

Total feature-time: 430m (7h10m) one-owner serial. Critical path ≤ 165m. Team of 2 covers in ~4h with parallel.

---

## 4. Build timeline

Recipe assumes team of 2-4. Solo cut list in §6.

```
T+0:00   B1 scaffold [lead]                  B9-seed: hand-curate ads [owner E]
T+0:10   B2 DTU core [lead]                  B5 OWS [owner A]
T+0:35   B2 CRUD [lead]                      B3 lifecycle [owner B]
T+1:15   B6 Pipeboard fork [lead]            B3 insights [owner B]
                                              B4 x402 mw + image proxy [owner C]
                                              B8 dashboard scaffold [owner D]
T+1:45   B7 agent wiring [lead]              B3 review-feedback [owner B]
                                              B4 ows-pay integration [owner C]
T+2:15   B7 cold-run [lead]                  B7 decision policies [owner A]
T+2:45   Bug-bash + integration              B8 dashboard polish [owner D]
T+4:00   HARD STOP add features
T+4:00   B9 stretch (S1 live-policy demo) if green
T+4:30   B9 rehearsal × 3
T+5:00   Submit / pitch
```

---

## 5. Bundles in detail

---

### Bundle 1 — Repo scaffold

**Scope:** Bootstrap repo per [[SHARED_CONTRACTS#1]]. Stubs only.

**Files created:**
- `.gitignore` (`.env`, `*.sqlite`, `__pycache__`, `image_proxy/cache/`)
- `.env.example` — exactly the file in SHARED_CONTRACTS §2
- `requirements.txt`: `fastapi`, `uvicorn[standard]`, `pydantic>=2`, `python-multipart`, `httpx`, `x402`, `anthropic`, `openai`, `streamlit`, `numpy`, `sentence-transformers` (or omit if hashing fallback), `python-dotenv`
- `README.md` — pitch + start command + env table
- `dtu/__init__.py`, `dtu/main.py` (FastAPI hello at `/`)
- `dtu/routes/__init__.py`
- `image_proxy/__init__.py`, `image_proxy/main.py` (hello)
- `dashboard/app.py` (Streamlit "Creative Roulette" placeholder)
- `agent/system_prompt.md` (TODO marker)
- `agent/brief.example.json` — ZenWick brief, exact content:
  ```json
  {
    "brand": "ZenWick Candles",
    "product": "Hand-poured soy candles, $34 each, 60-hour burn",
    "differentiator": "Small-batch scents inspired by hotel lobbies — Aman, Soho House, Park Hyatt",
    "audience": "US women 28-45, home decor interest, household income $75k+",
    "budget_usdc_per_day": 50,
    "duration_days": 5,
    "objective": "OUTCOME_SALES",
    "landing_page": "https://zenwick.example.com/lp1",
    "brand_voice": "cozy, premium, no clichés, no 'self-care' jargon",
    "do_not": ["use 'treat yourself'", "use 'me time'", "religious symbolism", "celebrity references"],
    "must": ["evoke specific scenes (rain on window, tea steam, evening light)", "concrete sensory detail"]
  }
  ```
- `policies/spending-cap.json` (declarative-rules-only stub, no executable yet)
- `scripts/start_all.sh` — launches DTU + image proxy + dashboard in three tmux panes
- `scripts/smoke.sh` — curls `/` on each service

**Acceptance:**
1. `pip install -r requirements.txt` succeeds in fresh venv.
2. `bash scripts/start_all.sh` brings up all 3 services.
3. `bash scripts/smoke.sh` reports `200 200 200`.
4. `git init && git commit -am "scaffold"` works.

**Fallback if behind:** Skip image proxy + dashboard from scaffold. Add later when needed.

**Time:** 10m.

---

### Bundle 2 — DTU core + CRUD

**Scope:** FastAPI mock of Meta Marketing API write endpoints (campaigns, adsets, ad creatives, ads, single-object updates) + GET listing endpoints. Form-encoded body parser. SQLite persistence.

**Files:**
- `dtu/db.py` — schema from [[SHARED_CONTRACTS#3]], `init_db()`, `get_conn()`, snowflake ID generator
- `dtu/parsers.py` — `parse_meta_form(request) -> dict` that auto-JSON-decodes string-form fields starting with `{` or `[`
- `dtu/routes/campaigns.py` — POST + GET list + POST `/{campaign_id}` update
- `dtu/routes/adsets.py` — same shape
- `dtu/routes/ads.py` — POST creates with `review_status="PENDING_REVIEW"`, `lifecycle_state="PENDING_REVIEW"`
- `dtu/routes/adcreatives.py`
- `dtu/routes/sim.py` — `GET /sim/time`, `POST /sim/clock`, `POST /sim/seed`, `POST /sim/tick`
- `dtu/routes/decision_log.py` — `POST /decision` writer per [[SHARED_CONTRACTS#4]]
- `dtu/routes/seed_peek.py` — `GET /seed/peek` per [[SHARED_CONTRACTS#4]]
- `dtu/errors.py` — global FastAPI exception handler returning Meta-shaped `{"error": {...}}` for 404/422/500
- Catchall update router per [[SHARED_CONTRACTS#4]] routing rule
- `dtu/main.py` — wires routers, `init_db()` on startup

**Contract:** All wire formats per [[SHARED_CONTRACTS#4]].

**Acceptance:**
1. `curl -X POST -d "name=Test&objective=OUTCOME_SALES" http://localhost:8000/act_X/campaigns` returns `{"id":"<15-digit>"}`
2. `curl -X POST -F 'targeting={"geo_locations":{"countries":["US"]}}' -F "name=AS1" -F "campaign_id=<id>" -F "daily_budget=1000" -F "billing_event=IMPRESSIONS" -F "optimization_goal=OFFSITE_CONVERSIONS" http://localhost:8000/act_X/adsets` returns id, and DB row has `targeting_json` as proper JSON.
3. Round-trip: create campaign → create adset → create creative → create ad → all visible in SQLite.
4. `POST /sim/seed` loads `seed_ads.json` count and returns it. (Acceptance allows empty stub file at this stage; real 30-ad data lands in Bundle 9.)

**Fallback if behind:** Drop GET list endpoints (Pipeboard MCP only uses POSTs). Drop `/sim/tick` (use real clock only).

**Time:** 25m core + 40m CRUD = 65m.

---

### Bundle 3 — DTU lifecycle + insights + review-feedback

**Scope:** Background lifecycle FSM advancing ads through states. Beta-distribution insights sampler keyed by nearest-neighbor against seed_ads.json. Ad-review-feedback flow rejecting 1-in-5 ads with text feedback.

**Files:**
- `dtu/lifecycle.py` — `sim_now()`, `advance_lifecycle()` invoked by background asyncio task every 2s real-time. State transitions per [[SHARED_CONTRACTS#8]].
- `dtu/insights_sampler.py` — `sample_insights(ad_row, sim_day) -> dict`. Beta(α, β) for CTR seeded from nearest-neighbor seed.approx_ctr ± noise. ROAS = lognormal centered on seed.approx_roas. CPM ∈ [5, 15] uniform.
- `dtu/routes/insights.py` — `GET /act_X/insights`, `GET /{ad_id}/insights`. Cached 60 sim-sec.
- `dtu/review_feedback.py` — `maybe_reject(ad) -> str | None`. 20% chance, returns one of: `"text_overlay_too_high"`, `"low_quality_image"`, `"prohibited_claim"`.
- `dtu/lifecycle.py` calls `maybe_reject` on PENDING_REVIEW transition.

**Contract:**
- Beta-dist CTR: `α = max(1, seed.approx_ctr × 10)`, `β = 1000 - α` → mean ≈ seed.approx_ctr/100.
- Insights returned per [[SHARED_CONTRACTS#4]] — all numbers as strings, conversions as nested array.
- Review feedback string saved to `ads.review_feedback`; ad's `review_status` becomes `REJECTED`.
- On ad update with new `creative_id`, reset `review_status` → `PENDING_REVIEW`, clear `review_feedback`, re-roll.

**Acceptance:**
1. Start DTU, `POST /sim/clock {"multiplier":4800}`, create 5 ads. Wait 60s real. Verify 1 ad is `REJECTED` with feedback text, others have advanced to `ACTIVE` or `LEARNING`.
2. `GET /<ad_id>/insights` after ad is in STEADY returns CTR within ±50% of seed's `approx_ctr`.
3. Update a rejected ad with new creative_id → next poll shows `PENDING_REVIEW` again.

**Fallback if behind:** Drop nearest-neighbor (just use beta(2, 98) for all). Drop review_feedback (all ads auto-approve). Drop lifecycle cadence (single transition to ACTIVE).

**Time:** 30m lifecycle + 25m insights + 20m review = 75m.

---

### Bundle 4 — x402 + image proxy + ows-pay integration

**Scope:** x402 middleware on DTU `/topup` endpoint. Standalone image proxy service with x402-gated `/image/generate` calling OpenAI. Verify `ows pay request` round-trips correctly.

**Files:**
- `dtu/x402_middleware.py` — uses official `x402` Python SDK + `ExactSvmServerScheme`. Pointed at `X402_FACILITATOR_URL` env. Configured for `/topup` route only.
- `dtu/routes/topup.py` — `POST /act_X/topup` body `{amount_usdc}`. After x402 settles, increments `account_balance.balance_cents`, writes `tx_log` row, returns `{"new_balance_cents": …, "tx_signature": …}`.
- `dtu/main.py` — registers `PaymentMiddlewareASGI`.
- `image_proxy/main.py` — same x402 middleware on `/image/generate`. Body: `{"prompt": "..."}`. On success: SHA256 prompt → check `image_proxy/cache/<hash>.png`. If miss → call OpenAI `gpt-image-1` → save → return URL. Mounts `/img/<hash>.png` as static serve.
- `image_proxy/cache/.gitkeep`

**Contract:** Per [[SHARED_CONTRACTS#4]] `/topup` + image proxy responses. Network = `solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1`. Facilitator = `https://x402.org/facilitator`. Prices: `/topup` = `maxAmountRequired` from body; image = $0.04 USDC fixed.

**Acceptance:**
1. `curl -X POST -d '{"amount_usdc":"25"}' -H "Content-Type: application/json" http://localhost:8000/act_X/topup` returns 402 with valid x402 body shape.
2. `ows pay request http://localhost:8000/act_X/topup --method POST --body '{"amount_usdc":"25"}' --wallet creative-roulette --json` returns 200, balance incremented, tx_signature populated, OWS policy fired (visible in `~/.ows/ledgers/...jsonl`).
3. `ows pay request http://localhost:8001/image/generate --method POST --body '{"prompt":"cozy candle on coffee table"}' --wallet creative-roulette` returns 200, PNG saved to cache.
4. Second call with same prompt returns `cache_hit: true` with no x402 challenge? No — payment still required (otherwise no TX). Cache hit means no OpenAI call, but x402 still settles. Document this in tx_log note.

**Fallback if behind:**
- If `ows pay request` flakes: switch to `pay --sandbox curl` as transport. ~15m cutover.
- Drop OpenAI integration: image proxy serves random seed image from `seed/images/` per prompt-hash. Saves OpenAI key + faster.

**Time:** 25m x402 mw + 25m image proxy + 20m ows-pay integration = 70m.

---

### Bundle 5 — OWS wallet + policy + audit

**Scope:** Local OWS wallet, declarative + executable policy, agent API key. Manual allow + deny smoke tests.

**Files:**
- `policies/spending-cap.json` — full schema per [[SHARED_CONTRACTS#5]]. `executable` field points to absolute path of `spending-cap.py` (resolved by install script).
- `policies/spending-cap.py` — Python exec policy. Reads stdin JSON, checks recipient in `ALLOWLIST`, checks daily + hourly cap against `~/.ows/ledgers/creative-roulette.jsonl`, writes ledger entry on allow, prints `{"allow": ...}` to stdout. Per [[SHARED_CONTRACTS#5]].
- `scripts/setup_ows.sh` — runs `ows wallet create` (creative-roulette + dtu-treasury), reads dtu-treasury solana address, fills `DTU_TREASURY` in `.env`, fills `ALLOWLIST` in policy script, registers policy, creates key, writes `OWS_KEY` to `.env`.

**Contract:** Per [[SHARED_CONTRACTS#5]].

**Acceptance:**
1. `bash scripts/setup_ows.sh` end-to-end produces wallet, key, policy, populated .env.
2. `ows pay request <allowlisted recipient>` — policy returns `{"allow":true}`, sign succeeds.
3. `ows pay request <random recipient>` — policy returns `{"allow":false,"reason":"recipient not allowlisted"}`, sign fails cleanly.
4. After 11 sequential allowed sends totaling > hourly cap, next allowed-recipient call denies with `"hourly cap exceeded"`.
5. `~/.ows/ledgers/creative-roulette.jsonl` shows one entry per allowed send.

**Fallback if behind:** Drop executable policy; use declarative-only (`allowed_chains` + `expires_at`). Lose hourly cap demo, keep "policy at signing layer" narrative.

**Time:** 30m (15m policy script + 15m setup + smoke).

---

### Bundle 6 — Pipeboard MCP fork

**Scope:** Clone `pipeboard-co/meta-ads-mcp`, apply minimal patch to swap base URL to DTU under `META_TARGET=DTU`. Bypass appsecret_proof + token validation in DTU mode. Verify MCP stdio surface returns expected tools.

**Files (in clone, not committed to our repo — referenced via submodule or env-pointed path):**
- `meta_ads_mcp/core/api.py` — patched per [[SHARED_CONTRACTS#6]].
- `scripts/install_mcp.sh` — `git clone https://github.com/pipeboard-co/meta-ads-mcp.git && cd meta-ads-mcp && pip install -e .`, then apply patch via `sed` or `patch` file.
- `meta_ads_mcp.patch` — committed patch file in our repo.

**Contract:** MCP server runs as `python -m meta_ads_mcp` (stdio transport). When `META_TARGET=DTU`, every tool call lands at `http://localhost:8000/{endpoint}`.

**Acceptance:**
1. `bash scripts/install_mcp.sh` clones, patches, installs.
2. With DTU running and `META_TARGET=DTU` in env: invoke MCP `create_campaign` tool from a test stub (or `mcp-cli`) → DTU receives form-encoded POST, returns id, MCP returns id to caller.
3. MCP tools list includes at minimum: `create_campaign`, `create_adset`, `create_ad_creative`, `create_ad`, `update_ad`, `get_insights`.
4. Other tools (`get_account_info`, etc.) return Meta-shaped 404 (handled by DTU's global exception handler per [[SHARED_CONTRACTS#4]]) — Pipeboard's response parser swallows cleanly, no Python exceptions surface.

**Fallback if behind:**
- If patch is harder than 30m: bypass MCP entirely, give agent direct HTTP via Bash + `ows pay request`. Lose "production-grade MCP swap" pitch but agent still works.

**Time:** 30m.

---

### Bundle 7 — Agent prompt + decision policies + wiring

**Scope:** System prompt teaching agent to run the loop. Brief.json. Tool registration via Claude Code's MCP config. Decision logic: kill / scale / fatigue-rotate / regenerate-on-reject.

**Files:**
- `agent/system_prompt.md` — describes loop, tools available, decision rules, output format (decision_log entries via `POST /decision` to DTU? No — write via Bash: `curl -X POST http://localhost:8000/decision -d ...`). Define a `/decision` log endpoint in DTU (add to Bundle 2 or here — here is fine, small).
- `agent/brief.example.json` — ZenWick brief.
- `dtu/routes/decision_log.py` — `POST /decision` writes to `decision_log` table.
- `.mcp.json` (Claude Code MCP config) — registers `meta-ads-mcp` stdio server, env vars set.
- `agent/run.sh` — launch script: exports `.env`, `claude --mcp-config .mcp.json` (or equivalent).

**Decision rules in prompt:**
- Kill an ad iff: lifecycle ≥ LEARNING for ≥ 18 sim-hours AND CTR < 0.8% AND impressions ≥ 500. Reasoning written to decision_log.
- Scale an ad iff: lifecycle ≥ STEADY AND purchase_roas ≥ 2.5 AND CTR ≥ 1.5%. Action: doubles daily_budget (via MCP `update_adset`).
- Fatigue-rotate iff: lifecycle = FATIGUING. Generate 1 derivative (image gen + new adcreative + new ad on same adset), kill the fatiguing one.
- On REJECTED with `review_feedback`: rewrite hook prompt to address feedback, regenerate image, create new adcreative, update ad with new creative_id.
- Top-up trigger: when `account_balance.balance_cents` < $5 worth and there are running ads.

**Contract:**
- Agent reads brief, queries seed via `curl http://localhost:8000/seed/peek?n=5` (read-only).
- Agent generates hooks via direct Anthropic SDK (no payment gate, time budget).
- Agent generates images via `ows pay request http://localhost:8001/image/generate` (paid).
- Agent ships via MCP tools.
- Agent reads insights via MCP `get_insights` or `curl /insights` (unpaid).
- Agent writes decision_log on every kill/scale/rotate/regenerate.
- Loop ends when all winning derivatives have run 5 sim-days, or wallet balance below threshold + no winners.

**Acceptance:**
1. `bash agent/run.sh` launches Claude Code with MCP loaded.
2. Pasting the brief produces the loop: research → 5 hooks → 5 images → topup → ship 5 ads → wait → 1 rejected + regenerated → 2 winners → 3 killed → 5 derivatives → 1 fatigue-rotation → summary.
3. Total elapsed real-time: 90-120s.
4. Decision log shows ≥ 10 entries with reasoning fields.
5. TX log shows ≥ 8 distinct on-chain TXs (5 image gens + 1 topup + 5 budget changes + 5 ad creates… some unpaid).

**Fallback if behind:** Skip derivative generation. Skip fatigue rotation. Loop terminates at first-winners summary. Saves agent prompt complexity.

**Time:** 30m prompt+wiring + 30m decision rules = 60m.

---

### Bundle 8 — Streamlit dashboard

**Scope:** One-page Streamlit dashboard polling SQLite every 500ms. Shows: ad cards with state badges and current insights, wallet balance gauge, TX feed (last 20 from `tx_log`), decision log (last 10 from `decision_log`), sim-time clock.

**Files:**
- `dashboard/app.py` — Streamlit app. `st.autorefresh(interval=500)`. Reads `dtu/dtu.sqlite` directly (or via DTU `/dashboard/state` aggregated endpoint if SQLite locking is an issue — add to DTU).
- `dashboard/components.py` — `ad_card(row)`, `tx_row(row)`, `decision_row(row)`.

**Contract:**
- Layout: top row = sim clock + wallet balance gauge. Middle = grid of ad cards (5-10 cards visible). Bottom split = tx feed (left) + decision log (right).
- Ad card shows: ad_id (last 4), hook_category, lifecycle_state badge with color, current CTR, current ROAS, budget, fingerprint hash.
- Wallet balance gauge: 0 to initial cap, color shifts green→amber→red.

**Acceptance:**
1. `streamlit run dashboard/app.py` opens at :8501 with the layout populated.
2. While DTU runs and agent ships ads, cards animate state changes within 1s of DB write.
3. TX feed updates as `tx_log` rows append.

**Fallback if behind:** Drop the dashboard entirely. Demo uses terminal logs + Surfpool Studio :18488 for TX visibility. Saves 40m.

**Time:** 40m.

---

### Bundle 9 — Seed data + demo + stretch

**Scope:**
- **Seed data (P7):** 30 hand-curated candle ad entries in `seed_ads.json` + 30 JPGs.
- **Demo script (C6):** Rehearse 90s arc 3 times. Record fallback screencast.
- **Stretch (S1-S4):** Live policy-tighten demo. YouTube/TikTok stubs. Cross-platform log line.

**Files:**
- `seed/seed_ads.json` — array per [[SHARED_CONTRACTS#7]].
- `seed/images/seed_001.jpg` … `seed_030.jpg` — sourced from public Meta Ad Library UI (hand-saved, not scraped pre-event).
- `demo/script.md` — 90s beat sheet from PRD §8 with timing notes.
- `demo/backup.mp4` — recorded fallback.
- (Stretch) `scripts/tighten_policy.sh` — replaces spending-cap policy with `cap-per-hour=1` USDC equivalent, re-registers via `ows policy delete spending-cap && ows policy create --file ./policies/spending-cap-tight.json`.
- (Stretch) `dtu/stretch/youtube.py` + `dtu/stretch/tiktok.py` — 3 endpoints each returning `{"error":"not_implemented","roadmap":true,"platform":"youtube"}`.
- (Stretch) Agent prompt addendum: read `/stretch/youtube/health` once, log `"would_reallocate_to":["youtube","tiktok"]` to decision_log.

**Contract:**
- Seed data hand-curated AT EVENT (hackathon disqualifier: no pre-built assets). Bring browser bookmarks to Ad Library URLs, not pre-saved files.
- Demo script timing matches PRD §8 table.

**Acceptance:**
1. Seed file loads: `POST /sim/seed → {"loaded": 30}`.
2. Embeddings or fingerprint nearest-neighbor returns ≥ 5 distinct seed matches across 5 different hooks.
3. Demo rehearsal × 3 each completes in ≤ 100s, no manual recovery.
4. (Stretch) `bash scripts/tighten_policy.sh` runs in < 5s and next agent TX denies cleanly.
5. (Stretch) Agent prompt reads YouTube stub and logs roadmap mention.

**Fallback if behind:**
- Seed: reduce to 10 ads.
- Stretch: drop entirely. Critical-path demo is enough.

**Time:** 30m seed + 30m demo rehearsal = 60m (counted as 50m if seed is partly P7-overlap with earlier work).

---

## 6. Solo cut list

If 5h slips and you're alone, drop in this exact order:

1. Bundle 9 stretch (S1–S4) — saves 20m
2. Bundle 8 dashboard polish — saves 20m (keep scaffold only)
3. Bundle 4 image proxy → seed-image-router (no OpenAI) — saves 25m
4. Bundle 5 executable policy → declarative-only — saves 15m
5. Bundle 3 review-feedback flow → all auto-approve — saves 20m
6. Bundle 7 derivative-gen + fatigue-rotation → first-winners summary only — saves 15m
7. Bundle 6 Pipeboard fork → direct HTTP from agent via Bash — saves 15m (cost: lose MCP pitch)

Each cut leaves the 4 scorecard axes intact. Don't cut: Bundle 2 (DTU), Bundle 4 x402+topup, Bundle 5 wallet+policy (any form), Bundle 7 agent loop. Those are the load-bearing axes.

---

## 7. Smoke tests (continuous)

Run after each bundle finishes:

```bash
# scripts/smoke.sh
set -e
curl -fs http://localhost:8000/ >/dev/null && echo "DTU OK"
curl -fs http://localhost:8001/ >/dev/null && echo "image-proxy OK"
curl -fs http://localhost:8501/ >/dev/null && echo "dashboard OK"
curl -fs -X POST -d "name=Smoke&objective=OUTCOME_SALES" \
  http://localhost:8000/act_smoke/campaigns | grep -q '"id"' && echo "CRUD OK"
curl -fs -X POST -d '{"amount_usdc":"5"}' \
  -H "Content-Type: application/json" http://localhost:8000/act_smoke/topup \
  | grep -q '"x402Version"' && echo "x402 OK"
ows pay request http://localhost:8000/act_smoke/topup --method POST \
  --body '{"amount_usdc":"5"}' --wallet creative-roulette --json \
  | grep -q '"new_balance_cents"' && echo "ows-pay OK"
```

Hard rule: smoke fails → fix before adding feature.

---

## 8. Risks & live mitigations

| Risk | Trigger | Mitigation |
|---|---|---|
| `ows pay request` flakes on Solana sandbox | P4 smoke fails | Switch transport: `pay --sandbox curl` injected as wrapper. ~15m. |
| Pipeboard form-encoded parser mismatch | B6 smoke shows 422 from DTU | Inspect MCP `make_api_request` body construction; align `parsers.py` exactly. Worst case bypass MCP. |
| OWS executable policy 5s timeout | Hourly cap query slow on large ledger | Cache ledger in memory; rotate ledger files daily. |
| Surfpool RPC unreachable | x402 settlement fails | Local validator: `solana-test-validator` on :8899. Update `SOLANA_RPC`. |
| Streamlit SQLite locking | Dashboard slow under polling | Read-only connection + WAL mode. Or DTU `/dashboard/state` aggregator endpoint. |
| Agent burns tokens loop | LLM picks "research more" forever | Hard turn limit in system prompt. Decision log must reach summary in ≤ 30 turns. |
| Live demo network hiccup | Pitch room WiFi flakes | Local-only setup (Surfpool + cached images + hosted facilitator on local fallback). Have `demo/backup.mp4` queued. |

---

## 9. Out of scope (explicit)

- Real Meta API calls (env flip only, not built).
- Multi-tenant or per-customer wallets.
- Fiat bridge (MoonAgents Mastercard).
- Cross-platform reallocation logic (stubs only).
- OWS hardware-wallet path.
- Policy marketplace UI.
- Auth on DTU endpoints (open localhost).
- HTTPS on local services.
- Persistent agent memory across runs.

---

## 10. Acceptance — full demo

Pass = all of:
1. Live `bash scripts/start_all.sh` + `bash agent/run.sh` completes the 90-second arc.
2. Surfpool Studio at :18488 shows ≥ 5 distinct TX signatures.
3. Streamlit dashboard shows wallet balance ticking down.
4. Decision log shows ≥ 10 entries with reasoning.
5. At least one ad transitions REJECTED → regenerated → ACTIVE.
6. At least two ads reach STEADY; at least one FATIGUING + rotated.
7. Live policy-tighten demo (stretch): denies next agent TX with `cap-per-hour exceeded`.
8. README + spec docs in repo render cleanly.
9. 5-min pitch lands all four scorecard axes.

---

## 11. Open questions

None at spec time. Build-time questions handled by team in flight.
