# Hackathon Finale PRD — Creative Roulette × Hivebits

> **Creative Roulette is an autonomous Facebook-ads engine for Shopify store owners.** Hand it your store URL + $50 USDC budget. It reads your products, generates creatives, ships ads, optimizes, and earns back more than it spent. Every brain cycle, every image, every ad dollar on-chain. Demo uses Shopify DTU + Meta DTU as stand-ins so we can show 5 sim-days of agent work in 90 seconds without burning real money during the pitch. Real-mode flip: same agent, same MCP tools, point env at real Shopify + real Meta. The DTUs are the *stage*; the agent is the *product*.

**Date:** 2026-05-29 (build day)
**Pitch:** Money Agent Hackathon — Finale, Startit, Belgrade
**Repo root:** `/Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/meta_ads`
**Companion repos:** `../../ows`, `meta_ads_mcp_fork/`

---

## 1. North star

**Thesis:** Owner hands the agent a wallet and a brand. Within 90 seconds, agent reads the brand, stands up a checkout, ships ads on Meta, and earns more USDC than it spent — every cent on-chain, every brain cycle paid for via x402 from the same wallet.

**Scorecard targets (Round 4):**

| Axis | Target | How we hit it |
|---|---|---|
| Autonomous enough | 9–10 | Owner writes no scripts. Agent picks audience, generates creatives, ships, kills, scales, rotates, reinvests. |
| Impossible without AI | 9–10 | LLM judgment at every step: brand voice inference, hook selection, learning-vs-fatigue discrimination, creative regeneration on rejection, LLM-as-judge gate. |
| Give it your money | 9–10 | OWS executable policy on every TX. Live policy-tighten denial moment. Per-action x402 settlement visible. Surplus returned to owner wallet at end. |
| Payment works (pass/fail) | Pass | x402 challenges on inference proxy + ad-budget topup + Solana Pay checkout for conversions. All on Solana devnet via Surfpool. |
| **NEW: Agent earns money** | Live | Real audience scans QR, buys honey jar with USDC testnet during pitch. ROAS lifts on stage. Agent reacts in real time. |

---

## 1.5 Round 4 findings — OWS dropped, pay.sh adopted (2026-05-28)

**Verified end-to-end on Solana devnet. This section supersedes any conflicting earlier language about OWS.**

### TL;DR

- **OWS is cut.** `pay` (Solana Foundation, https://github.com/solana-foundation/pay) replaces ows for wallet, signing, MCP, balance reads, and direct transfers. `ows pay request` is EVM-only on `main` (Rust `match scheme {"exact" => build_evm_exact, ...}` — no Solana branch), so it could never have settled our Solana DTU 402 challenges.
- **Devnet path:** no top-level `--devnet` flag in pay. Use **no network flag** + hand-edit `~/.config/pay/accounts.yml` with a `devnet:` block reusing the same keypair as `mainnet:`. Pay reads the CAIP from the 402 challenge, routes to `https://api.devnet.solana.com`, and uses the `devnet` account. Verified working.
- **x402 settlement is real.** `x402.org/facilitator` supports the Solana devnet CAIP and sponsors fees via `feePayer = CKPKJWNdJEqa81x7CkZ14BVPiY6y16Sxs7owznqtWYp5`. Our DTU middleware calls `/verify` + `/settle` against it. Confirmed tx: `KqzjgRehW6x7ZJBf63LHJP4NBRFbCFPAAUhe9rMBVipjUEFZHeqhYCyasprUY1B23Mmca4fSQwUwc3Q3NCJ6Udb`.

### x402 wire corrections (HARD requirements — without these, 402 loops or facilitator rejects)

1. **v2 client header is `PAYMENT-SIGNATURE`, NOT `X-PAYMENT`.** pay-kit `constants.rs`: `pub const X402_V2_PAYMENT_HEADER: &str = "PAYMENT-SIGNATURE";`. v1 header `X-PAYMENT` is for legacy. Middleware must accept both.
2. **Facilitator `/verify` + `/settle` body uses `amount`, not `maxAmountRequired`.** Wire to client uses `maxAmountRequired` (per SHARED_CONTRACTS §4); facilitator body uses `amount`. Middleware must translate when forwarding.
3. **`extra.feePayer` REQUIRED in PaymentRequirements.** Without it, pay builds tx with signer as fee payer; facilitator rejects with `invalid_exact_svm_payload_missing_fee_payer`. Hardcode `CKPKJWNdJEqa81x7CkZ14BVPiY6y16Sxs7owznqtWYp5` (fetched from `/supported` once; stable).
4. **Treasury USDC ATA must exist on devnet.** SPL transfer ix fails simulation with `InstructionError: [2, InvalidAccountData]` if recipient ATA missing. Either pre-create ATA or use a recipient whose ATA already exists.
5. **DTU sends `"x402Version": 2` already.** Keep — v2 is what pay defaults to.

### Pay CLI capabilities (verified by running them)

| Flag / cmd | Effect | Verified |
|---|---|---|
| `pay --account <name> curl <url>` | x402 client, retries with `PAYMENT-SIGNATURE` header | yes |
| `pay mcp` | MCP server with tools `curl`, `get_balance`, `topup`, `search_catalog`, `create_skill` | yes (installed in `.mcp.json`) |
| `pay --yolo-upto $X curl <url>` | Per-call cap. Rejects with `Payment rejected: x402 payment requires <Y> ..., above the automatic payment cap of $X stablecoins` | yes |
| `pay --debugger ...` | Spawns Payment Debugger proxy at `http://127.0.0.1:1402/`; MCP curl routes through it for live trace | yes |
| `pay --sandbox` | Forces `localnet` + surfpool RPC `https://402.surfnet.dev:8899` with auto-funded ephemeral wallet | not used (devnet better fit) |
| `pay --local` | Forces `localnet` + `http://localhost:8899` | not used |
| `pay --mainnet` | Forces `mainnet` + biometric Touch ID gate | n/a for demo |
| `pay send <amount> <recipient>` | Direct SPL/SOL transfer (no x402) — used for surplus return | available |
| `pay account new <name>` | Creates pay account, stores keypair in Apple Keychain | yes |
| **Session-total budget** | **NOT IMPLEMENTED.** Source comment: `TODO: session budget TUI — skipped for now, not ready.` | confirmed gap |

### Spending control strategy (replaces OWS policy)

| Layer | Mechanism | Drama |
|---|---|---|
| Per-call cap | `pay --yolo-upto $X` | rejection message visible |
| Session total | wallet balance (pre-fund $50 USDC devnet) | ticker depletes; empty = stops |
| Audit trail | `pay --debugger` PDB UI on `:1402` | judges see every settle live |
| Allowlist + mid-demo tighten | **optional `guard` MCP** (~1h, ~80 LOC FastMCP intercepting `pay curl`) | mid-demo `curl /guard/cap_per_hour 1` → next inference call denied → dashboard toast |

The ows-policy denial story is replaced by a combination of `--yolo-upto` (per-call), wallet hard cap (session), and optional guard MCP for the cap-tighten dramatic moment. **§3 decisions 16, 17 + §5.OWS integration table + §7.4 `x402_client.py` are superseded by this.**

### Inference upstream — OAuth via local CLIs

Earlier plan: inference proxy upstreams to Anthropic / OpenRouter using API keys. **Replaced:** proxy shells to user's already-authenticated CLI sessions.

| Endpoint | Upstream | Cost to us |
|---|---|---|
| `POST /v1/messages` (Anthropic shape) | `claude -p` subprocess, reads prompt from stdin, returns stdout | $0 (your OAuth) |
| `POST /v1/chat/completions` (OpenAI shape) | `codex exec --json` subprocess | $0 (your OAuth) |
| `POST /v1/images/generate` | OpenAI / OpenRouter API key OR placeholder PNG fallback | low (OR Gemini Flash ~$0.039/img) |

Verified: `echo "what's 2+2 give just number" \| claude -p` → `4`. Clean. Suitable for proxy upstream.

This eliminates §3 decision 17 entirely (Claude Agent SDK billing brainstorm is moot — agent never imports anthropic SDK; all paid HTTP goes through pay MCP `curl` to our inference proxy).

### Updated wallet topology

For demo simplicity, collapse `shopify-treasury` into the agent wallet (revenue boosts agent balance directly, cleaner surplus narrative):

| Wallet | Role | Pre-funded |
|---|---|---|
| `shopify_owner` (pay account, devnet) | spends, signs all x402, ALSO receives customer USDC checkout for demo | $50 USDC + 0.1 SOL devnet |
| `dtu-treasury` (`FrXc3UxtbYkcA5jQeBQXSzDSJ77yzXMbK56zQxrD1HyJ` for now) | receives `/topup` settles | n/a |
| `inference-treasury` | receives inference_proxy settles | n/a |
| `owner-pocket` | surplus return destination | n/a |

`DTU_TREASURY` env updated to `FrXc3UxtbY...` because the previous treasury (`58EBr6...`) had no devnet USDC ATA and facilitator settle simulation failed.

### DTU `/topup` endpoint updates (already shipped 2026-05-28)

- Default top-up: **$5 USDC** (was $25, then $0.1). Configurable via request body `amount_usdc` field, clamped to `MAX_TOPUP_USDC = 50.0`.
- Middleware reads body before resolving challenge → dynamic `maxAmountRequired`. Body is replayed to handler via `replay_receive`.
- Handler credits the **on-chain settled amount** (`scope["x402_settled_micro"]`), not the body field — settled amount is authoritative. Response includes `credited_cents`.
- Image proxy (`/image/generate`) stays at fixed $0.04.

### Files changed 2026-05-28 (all under `/Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/meta_ads`)

- `dtu/x402_asgi.py` — facilitator integration, dual header support (`PAYMENT-SIGNATURE` + `X-PAYMENT`), `extra.feePayer`, `maxAmountRequired→amount` translation, body buffer + replay, dynamic topup amount, default $5
- `dtu/routes/topup.py` — reads `scope["x402_settled_micro"]` for crediting, returns `credited_cents`
- `.env` — `DTU_TREASURY=FrXc3UxtbYkcA5jQeBQXSzDSJ77yzXMbK56zQxrD1HyJ`
- `~/.config/pay/accounts.yml` — added `devnet:` block mirroring `mainnet:` shopify_owner keypair

### Verified payment flows (devnet)

| Endpoint | Amount | tx_signature | Status |
|---|---|---|---|
| `POST /act_12345/topup` | $0.1 USDC | `KqzjgRehW6x7ZJBf63LHJP4NBRFbCFPAAUhe9rMBVipjUEFZHeqhYCyasprUY1B23Mmca4fSQwUwc3Q3NCJ6Udb` | Finalized |
| `POST /image/generate` | $0.04 USDC | (separate tx, verified balance Δ) | Finalized |
| `POST /act_12345/topup` (dynamic) | $2 USDC | `4ZYxFts7zpM6hh1ySFDBtrAPHKx3ZSEdBtxZGCPCx33tsUtydkM2acEDxgJQxLTLhWwq135pLYcc8a1cSSPpAsPk` | Confirmed |

### Pre-flight checklist deltas (supersedes §12)

Replace OWS-related items with:

- [ ] `pay --version` shows ≥ v1.3.2
- [ ] `pay account list` shows `shopify_owner` on both `mainnet:` and `devnet:`
- [ ] Agent wallet `7qySs7EQpPBdztRrdRHz9pRYfZBes4X83Hew1vPsvyxE` has ≥ $5 USDC + ≥ 0.05 SOL on devnet (run a few `pay curl` settles to warm up; faucet/manual transfer as needed)
- [ ] `~/.config/pay/accounts.yml` has `devnet:` block (idempotent — once set, persists)
- [ ] `.env` has `DTU_TREASURY=FrXc3UxtbY...` (or other treasury whose USDC ATA exists on devnet)
- [ ] `pay --debugger --account shopify_owner curl http://127.0.0.1:8000/` returns ok and PDB UI is reachable at `http://127.0.0.1:1402/`
- [ ] `.claude/skills/pay/SKILL.md` present (project-local skill installed 2026-05-28)
- [ ] `.mcp.json` registers `pay` MCP server
- [ ] (optional) `OPENAI_API_KEY` / `OPENROUTER_API_KEY` present for image gen; placeholder fallback ok if absent
- [ ] `claude -p "hi"` returns text on stdout (OAuth alive for inference proxy upstream)
- [ ] `codex exec "hi"` returns text (OpenAI OAuth alive)

### Open questions resolved

| Original (§13) | Resolution |
|---|---|
| 16. OWS integration split (CLI vs Python SDK) | n/a — OWS dropped entirely |
| 17. Claude Agent SDK billing brainstorm | n/a — agent uses pay MCP `curl` for paid HTTP, never imports anthropic SDK directly |
| Does `--devnet` flag exist in pay? | No. Use no-flag + `accounts.yml` devnet block (verified). |
| Session total budget flag? | No (TODO in pay source). Wallet balance is hard cap; `--yolo-upto` per-call. |
| OAuth for inference upstream? | Yes — `claude -p` (Anthropic) and `codex exec` (OpenAI) both work non-interactive with user's OAuth. |
| Image gen OAuth path? | None — image gen still uses API key OR placeholder. |

### Phase plan deltas (supersedes pieces of §7)

- **Phase 1A inference_proxy**: simpler. Routes:
  - `POST /v1/messages` → shell `claude -p` (stdin = last user message), wrap response in Anthropic shape
  - `POST /v1/chat/completions` → shell `codex exec --json`, transform to OpenAI shape
  - `POST /v1/images/generate` → OpenAI/OR API key OR placeholder PNG
  - All x402-gated with the same wire shape as DTU (PAYMENT-SIGNATURE header, `extra.feePayer`, `maxAmountRequired→amount` translation forwarded to facilitator)
  - Cache by SHA256 `(model, prompt_hash)`
- **Phase 1D `x402_client.py` shell-subprocess middleware**: **CUT**. Replaced by `pay mcp curl` tool. Agent code calls `await mcp.pay.curl(url=..., method=..., body=...)` directly. No httpx middleware, no subprocess from agent code.
- **NEW Phase 1G (optional, ~1h): guard MCP** for allowlist + cap-tighten drama. Intercepts agent paid HTTP, probes 402, checks allowlist + ledger, then forwards to `pay curl`. Emits dashboard events for `denied` and `settled`. Lives at `guard_mcp/server.py`, registered in `.mcp.json`.

### Demo arc deltas (supersedes §6 Demo A wallet beats)

- **0:00 cold open:** `pay --account shopify_owner --debugger claude` already running. PDB UI on `:1402` visible on second monitor for judges. Dashboard shows wallet at $50.00.
- **0:25–0:48 creative generation:** every Strategist/Creator/Editor call settles ~$0.005-$0.039. PDB UI logs each one as it lands. Wallet ticker drops in real time. Total ~$0.225 across 5 creatives.
- **0:48 ship + topup:** single `pay curl POST /act_X/topup` body `{"amount_usdc": 5}` → $5 settle to dtu-treasury. (Was $25; lowered for devnet faucet realism + visible-but-not-overwhelming budget.)
- **1:00 customer purchase:** Phantom or Solana Pay QR → USDC arrives at shopify_owner (revenue side). Balance ticker reverses for the first time on stage.
- **1:25 (optional) guard MCP cap-tighten:** owner runs `curl -X POST http://localhost:8503/guard/cap_per_hour -d '{"usdc":0.01}'`. Next inference call > $0.01 → guard denies → dashboard toast: "BLOCKED — exceeds policy cap." Replaces ows policy denial moment.
- **1:30 surplus return:** `pay send <surplus_usdc> owner-pocket`. Direct SPL transfer. PDB UI shows the final settle.

---

## 2. What's already shipped (DO NOT REBUILD)

Verified DEMO-READY for Round 3, 111 pytest pass, all bundles merged. Build atop this base.

### Backend services
- `dtu/` — Meta DTU. FastAPI on :8000. Routes: campaigns / adsets / ads / adcreatives / insights / updates (catchall) / topup (x402-gated) / sim/{time,clock,seed,tick} / decision_log / stretch/{youtube,tiktok}/health. SQLite at `dtu/dtu.sqlite`. **Lifecycle FSM** (PENDING_REVIEW → ACTIVE → LEARNING → STEADY → FATIGUING) running async background loop. **Beta-distribution CTR sampler** (`insights_sampler.py`).
- `image_proxy/` — x402-gated `/image/generate`. FastAPI on :8001. SHA256 prompt cache. Returns 67-byte placeholder PNG when OPENAI_API_KEY missing. **Will be refactored to `inference_proxy/` in Phase 1A.**
- `policies/spending-cap.py` — OWS executable policy. Hourly + daily caps, allowlist, ledger append-only. Wired via `setup_ows.sh`.

### Agent
- `agent/system_prompt.md` — 249 lines. KILL / SCALE / FATIGUE-ROTATE / REGENERATE-ON-REJECT / TOP-UP rules. 30-turn budget. Phase 0–7 loop.
- `agent/run.sh` — sources `.env`, launches `claude --mcp-config .mcp.json`.
- `.mcp.json` — Pipeboard MCP fork wired with `META_TARGET=DTU`, `DTU_BASE_URL`, `DTU_TOKEN`.

### MCP
- `meta_ads_mcp_fork/` (gitignored, cloned by `scripts/install_mcp.sh`) — Pipeboard meta-ads-mcp fork. 37 tools. **Patched** for DTU mode (env-flip swap of base URL + skip appsecret_proof + DTU_TOKEN fallback in `make_api_request`). **Known gotcha:** decorator wrapper requires `access_token` kwarg explicitly — see separate patch task.

### x402
- `dtu/x402_asgi.py` — hand-rolled middleware (SDK 2.10 incompatible with our wire shape). Returns canonical v2 challenge: `{x402Version, accepts:[{scheme:"exact", network:"solana:<chain>", maxAmountRequired, asset, payTo, resource, description, mimeType, maxTimeoutSeconds}]}`.
- DTU `/topup` and image proxy `/image/generate` both gated.
- OWS-signed settle flow: `ows pay request --wallet creative-roulette ...` documented in `scripts/smoke_payment.sh`.

### Frontend
- `dashboard/` — Streamlit on :8501. Auto-refresh SQLite poll. Shows sim clock, wallet gauge, ad cards, TX feed, decision log. **Verdict: scrap and rebuild in Phase 1C** (judge feedback: looks like debug panel).
- `dashboard-prototype/index.html` — single-file HTML/CSS/JS, 5 screens, gorgeous warm palette (Crimson Pro serif, IBM Plex sans+mono, oklch warm accents). Onboard → Plan → Review → Monitor → Done. **Reuse this for Phase 1C migration.**

### Tests
- 111 passed, 1 skipped, 0 failed.

### Demo material
- `demo/script.md` (90s beat sheet), `demo/RECORDING.md`, `demo/backup.mp4` (0-byte placeholder)
- `seed/seed_ads.json` (30 curated candle ads) — to be **replaced/augmented with apitherapy seed**

---

## 3. Locked decisions

1. **Product positioning: autonomous Facebook-ads agent for *existing* Shopify store owners.** NOT a store-creation tool. Agent reads store, ships ads, optimizes. Store is input, not output. Demo uses DTU because real merchant (Apitherapy) isn't on Shopify yet — but the agent's surface treats it as a real Shopify store.
2. **Brand: Hivebits / Apitherapy.rs.** Real Serbian beekeeper. Owner is friend, Superteam Balkan member. Judges include Superteam Balkan + Solflare. Solana sponsor. Permission obtained (verbal).
3. **Shopify DTU is the demo stand-in, not the product.** Same role Meta DTU plays for the ad network — testnet-safe replay surface. Real-mode flip: `SHOPIFY_TARGET=REAL` env var → MCP tools hit real Shopify Storefront/Admin API. Same agent loop, same tools.
4. **No real Shopify OAuth.** For Apitherapy demo, hand-curate 4–6 SKUs from site scrape into Shopify DTU seed. Onboarding *simulates* the OAuth-and-import dance.
5. **Solana Pay testnet** for conversion checkout. Real on-chain TX as proof of revenue.
6. **Inference proxy = unified x402 gateway.** Anthropic + OpenRouter upstreams, **pass-through pricing** (or_unit_cost × 1.0). User's OAuth absorbs Anthropic cost.
7. **Both ads-manager + creative-gen subagent use Claude Agent SDK Python.** Both billed via same OWS wallet via inference proxy.
8. **No POAP, no NFT minting.** Cut from scope.
9. **No video generation.** Image-only ads via Gemini 2.5 Flash Image (Nano Banana) via OpenRouter.
10. **Dashboard = resurrect HTML prototype with live data.** NOT a Streamlit rebuild from scratch. Prototype already has the agent timeline panel (Activity), wallet card, ad grid, day-tracker — wire to live backend (Phase 1C). Apply `claude-design-system-prompt/skills/polish-pass.md` for polish.
11. **Two demos: A (90s, with live audience purchase) + B (30s, pure sim time-lapse).**
12. **Surplus return at end of run.** Separate owner-pocket wallet allowlisted in policy.
13. **Self-funding flywheel narrative.** Agent reinvests fee from sale into next batch — visible on stage.
14. **Dual payment paths on customer checkout only.** Shopify DTU `/checkout` offers BOTH (a) "Connect wallet" browser flow (Phantom/Solflare via wallet-standard) AND (b) Solana Pay QR for mobile.
15. **Owner top-up flow CUT.** Agent wallet is pre-provisioned before pitch (`ows wallet create` + devnet USDC airdrop). Dashboard shows live balance via Python SDK read. Narrative: "Wallet pre-loaded with $50 USDC. Watch the agent spend it."
16. **OWS integration split.** Agent spend (policy-enforced) → shell out to `ows pay request` CLI. Read-only ops (balance, address, list) → `pip install open-wallet-standard` Python SDK in-process. Customer browser actions → wallet-standard adapter (NOT OWS — personal wallet). Python SDK with owner credential bypasses policy per OWS §Credential Semantics, so we DO NOT use it for agent signing.
17. **Claude Agent SDK billing via wallet — NEEDS SEPARATE BRAINSTORM** before Phase 1D starts. Open issues: (a) does SDK respect `ANTHROPIC_BASE_URL`? (b) streaming SSE + 402 dance interaction? (c) token estimation pre-call for x402 quote? (d) prompt caching pricing? (e) does SDK retry 402 natively or do we wrap its httpx transport?
18. **Langfuse observability — P1, include if time.** Captures Claude calls, MCP calls, x402 settles, costs as traces. Cloud free tier or self-host. Side-panel link in dashboard. Fallback if missing: built-in Activity panel IS the trace.
19. **Time-simulation controls in dashboard.** Owner can switch sim multiplier (1x / 100x / 4800x / 14400x) via UI dropdown. Lets owner pause to read agent reasoning, or speed up for time-lapse demo. Agent loop is sim-clock-driven (reads `/sim/time`, reacts on day-change).
20. **Agent timeline panel = live trace.** Extends existing prototype Activity panel. Each agent action emits an event with `{ts, action, tool_call, args, result, cost_usdc, tx_sig, asset_preview}` → dashboard SSE channel + Langfuse span + decision_log row.

---

## 4. Brand inputs (Apitherapy / Hivebits)

### Source
- Site: https://www.apitherapy.rs/en
- Shop: https://www.apitherapy.rs/en/shop
- Brand name: **Apitherapy** ("Agricultural holding Šćepanović"). Tagline: "Nature in service of health."
- Location: Sviloš, Serbia (rural estate).
- Domain pun: friend's nickname "Hivebits" (Solana community handle) — can use either as demo brand. Recommend **Apitherapy** for site URL paste credibility, with "Hivebits" as informal Solana-community shoutout in narration.

### Products (from real shop, RSD→USDC at ~110 RSD/$1)

| SKU | RSD | ~USDC | Description | Category |
|---|---|---|---|---|
| Propolis Tincture 30% 10ml | 300 | ~$2.80 | "Nature's most powerful shield against infections" | Propolis |
| Bee Pollen 1000g | 2,000 | ~$18.20 | "Nature's ultimate energy source, one of the most complete superfoods" | Pollen |
| Bee Bread (Perga) 10g | 1,200 | ~$10.90 | "Premium, potent bee product consisting of fermented pollen" | Perga |
| Linden Honey Fruška Gora 500g | 600 | ~$5.50 | "Serbia's prestigious monofloral honey, PDO status" | Honey |
| Linden Honey Fruška Gora 1000g | 1,200 (est) | ~$10.90 | (variable pricing) | Honey |

### Services (for narration / future expansion — NOT in demo SKU list)
- Bee-inhalation therapy (inhale beehive air, propolis/royal jelly/beeswax vapors)
- Hive therapy (lie on hives for vibration + heat + venom exposure)
- Wellness accommodation (two guest apartments on estate)

### Brand voice
- Nature-centered, scientifically-framed alternative wellness
- "Discovery", "healing power", "natural"
- Premium, artisan, local, Serbian heritage
- Target: health-conscious 35–60, alternative medicine seekers, wellness tourists, chronic-condition sufferers (arthritis, respiratory)

### Missing assets (request from friend)
- 6–8 high-res product photos (raw shots OK, AI-clean if needed)
- Confirmed SKU list + EUR/USD prices
- Brand owner's real Solana wallet address (optional, for theatre — purchases land in actual beekeeper wallet on testnet)
- 1–2 sentence brand origin story for system prompt
- Permission confirmation in writing (text/email — verbal already given)

### Live demo SKU
**1 jar of Linden Honey Fruška Gora 500g for $3.00 USDC testnet.** Price rounded for narrative.

---

## 5. Architecture

### Service map (post-finale build)

```
┌──────────────────────────────────────────────────────────────┐
│ OWNER                                                         │
│  Funds: 50 USDC → creative-roulette OWS wallet                │
│  Policy: $50/day, $10/hr, allowlist: dtu-treasury,            │
│          shopify-treasury, owner-pocket, inference-treasury   │
└──────────┬───────────────────────────────────────────────────┘
           │ provisions ows_key + .env
           ▼
┌──────────────────────────────────────────────────────────────┐
│ ADS-MANAGER AGENT (Claude Agent SDK Python)                  │
│   - HTTPX with x402 retry middleware                         │
│   - ANTHROPIC_BASE_URL = http://localhost:8001               │
│   - Decision policies: KILL/SCALE/FATIGUE/REGEN/TOPUP        │
│   - MCP tools registered: meta-ads, shopify, creative-mcp    │
└─┬──────────────┬──────────────┬──────────────┬───────────────┘
  │              │              │              │
  │ MCP          │ MCP          │ MCP          │ HTTP (x402)
  ▼              ▼              ▼              ▼
┌────────┐  ┌──────────┐   ┌──────────┐   ┌────────────────────┐
│meta-ads│  │shopify   │   │creative- │   │ inference_proxy    │
│(fork)  │  │mcp       │   │mcp       │   │ :8001              │
│37 tools│  │6 tools   │   │1 tool:   │   │ POST /v1/messages  │
└───┬────┘  └────┬─────┘   │ generate │   │ POST /v1/chat/     │
    │            │          │ _creative│   │      completions   │
    ▼            ▼          └────┬─────┘   │ POST /v1/images/   │
┌────────┐  ┌──────────┐         │         │      generate      │
│Meta DTU│  │Shopify   │         │         │ GET  /v1/models    │
│:8000   │  │DTU :8002 │         │ subagent│   ALL x402-gated   │
│        │  │+ Solana  │         │ (Claude │   pass-through     │
│SQLite  │  │  Pay     │         │  SDK)   │   pricing          │
└────────┘  └──────────┘         │         └──────┬─────────────┘
                                 │                │
                                 │  forwards to   │
                                 ▼                ▼
                          Anthropic API + OpenRouter API
                          (your OAuth / keys absorbed)

  All x402 settlements signed by SAME ows_key.
  All visible in HTML/JS dashboard wallet ticker + Solana devnet TX feed.

┌──────────────────────────────────────────────────────────────┐
│ HTML/JS DASHBOARD :8501 (replaces Streamlit)                 │
│  - Owner view: cozy serif, Hivebits palette                  │
│  - FB-Ads-Manager view: Meta-blue, columns, sparklines       │
│  - Wallet ticker: per-category spend (inference / image /    │
│    ad-spend) + balance + caps                                │
│  - Activity feed: decisions + TX + agent narration           │
└──────────────────────────────────────────────────────────────┘
```

### Port allocation

| Service | Port | Status |
|---|---|---|
| Meta DTU | 8000 | shipped |
| Inference proxy (was image_proxy) | 8001 | refactor Phase 1A |
| Shopify DTU | 8002 | new Phase 1B |
| Dashboard (HTML/JS) | 8501 | rebuild Phase 1C |
| (Streamlit, deprecated) | 8501 | replace |

### Wallet topology

| Wallet | Role | Allowlisted? |
|---|---|---|
| `creative-roulette` (agent) | source of all spend | n/a (it's the signer) |
| `dtu-treasury` | receives ad-budget topup | yes |
| `inference-treasury` (new) | receives x402 settles for Claude/OR | yes — add to policy |
| `shopify-treasury` (new) | receives Solana Pay checkout payments | yes |
| `owner-pocket` (new) | surplus return destination | yes — add to policy |

### Agent loop algorithm (pseudocode)

```python
async def agent_loop(brief, budget_cap_usdc=50):
    # PHASE 0 — read brand
    products = await mcp.shopify.list_products()             # 4 SKUs
    seed_ads = await dtu.seed_peek(category="wellness", n=10)
    emit_action("read_brand", products=len(products), competitors=len(seed_ads))

    # PHASE 1 — initial creatives (Strategist → Creator → Editor per hook)
    hooks = await llm.strategist(brand, products, seed_ads)  # x402: Haiku
    creatives = []
    for hook in hooks:                                       # 5 hooks
        c = await mcp.creative.generate_creative(hook=hook, brand=brand, voice=brand.voice)
        # internally x402-settles ×3 (Strategist + Creator-image + Editor-judge)
        emit_action("creative_generated", hook=hook, image_url=c.image_url, cost=c.cost)
        creatives.append(c)

    # PHASE 2 — ship to Meta DTU via Pipeboard MCP
    campaign = await mcp.meta.create_campaign(name=f"{brand.name} Q4", objective="OUTCOME_SALES")
    shipped_ads = []
    for c in creatives:
        adset = await mcp.meta.create_adset(campaign_id=campaign.id, ...)
        ad = await mcp.meta.create_ad(adset_id=adset.id, creative_id=c.creative_id, status="ACTIVE")
        emit_action("shipped", ad_id=ad.id, hook=c.hook, image_url=c.image_url)
        shipped_ads.append({"ad": ad, "adset": adset, "creative": c})

    # PHASE 3 — monitor loop (sim-clock driven)
    last_day = 0
    while True:
        sim = await dtu.sim_time()
        if sim.sim_day == last_day:
            await asyncio.sleep(0.5)
            continue
        last_day = sim.sim_day
        emit_action("sim_advanced", to_day=last_day)

        insights = await mcp.meta.get_insights(account_id="X")          # x402 settle (small)
        orders = await mcp.shopify.list_orders(since=last_day - 1)      # free read

        for ad in active(shipped_ads):
            decision = apply_policy(ad, insights, orders)
            if decision == "KILL":
                await mcp.meta.update_ad(ad.id, status="PAUSED")
                emit_action("killed", ad_id=ad.id, reason=decision.why, saved_usdc=decision.saved)
            elif decision == "SCALE":
                await mcp.meta.update_adset(ad.adset.id, daily_budget=ad.budget * 2)
                emit_action("scaled", ad_id=ad.id, new_budget=...)
            elif decision == "FATIGUE":
                new_c = await mcp.creative.generate_creative(
                    hook=ad.creative.hook, brand=brand,
                    derivative_of=ad.creative.creative_id
                )
                await mcp.meta.update_ad(ad.id, creative_id=new_c.creative_id)
                emit_action("rotated", ad_id=ad.id, new_creative_url=new_c.image_url, cost=new_c.cost)

        balance_usdc = ows.balance("creative-roulette")   # python SDK read
        if balance_usdc < 1.0:
            emit_action("budget_depleted", balance=balance_usdc)
            break

        if last_day >= 5:
            emit_action("run_complete", days=last_day)
            break

    # PHASE 4 — surplus return
    final_balance = ows.balance("creative-roulette")
    revenue = await mcp.shopify.get_revenue_summary()
    surplus = final_balance + revenue.total - initial_budget
    if surplus > 0:
        tx_sig = await ows_pay_request(
            recipient="owner-pocket",
            amount_usdc=surplus,
            body={"reason": "campaign_surplus_return"}
        )
        emit_action("surplus_returned", amount=surplus, tx_sig=tx_sig)
```

Every `emit_action(...)` writes to three sinks:
1. Dashboard SSE channel `/api/timeline` (live UI feed)
2. Langfuse span (if enabled) with cost + duration + tool args
3. DTU `decision_log` row (durable, queryable)

`mcp.creative.generate_creative` and `mcp.meta.*` are Pipeboard MCP + new MCP wrappers. `llm.strategist` is internal Claude Agent SDK call routed through inference proxy.

Policy function (pure, no I/O):
```python
def apply_policy(ad, insights, orders) -> Decision:
    metrics = insights.for_ad(ad.id)
    if metrics.lifecycle == "REJECTED":
        return Decision.REGEN(reason=metrics.review_feedback)
    if metrics.ctr < 0.005 and metrics.days_in_state("LEARNING") >= 2:
        return Decision.KILL(reason=f"CTR {metrics.ctr:.2%} < 0.5% after 2d learning")
    if metrics.lifecycle == "STEADY" and metrics.roas > 2.0 and metrics.ctr >= 0.015:
        return Decision.SCALE(reason=f"STEADY · ROAS {metrics.roas:.2f}x > 2.0 · CTR {metrics.ctr:.2%}")
    if metrics.lifecycle == "FATIGUING" or metrics.ctr_decay_24h < -0.15:
        return Decision.FATIGUE(reason=f"CTR decay {metrics.ctr_decay_24h:.1%} d/d")
    return Decision.HOLD()
```

### Simulation contents (what the world does, what agent reacts to)

Pure-random sim sometimes produces boring demos (no kill, no scale, no fatigue). Solution: **deterministic destiny per ad, sampled noise around it.** Destinies guarantee every agent decision type fires exactly once during a 5-day run.

**Reuse from Round 3:** lifecycle FSM (PENDING_REVIEW → ACTIVE → LEARNING → STEADY → FATIGUING / REJECTED), beta-CTR sampler, log-normal ROAS, Poisson conversions, 20% rejection rate with `review_feedback`.

**New:** `destiny` column on `ads` table, set at create-time. Sampler reads destiny to bias beta-distribution + control CTR drift.

```python
DESTINIES = {
    "WINNER":     {"base_ctr": 0.025, "ctr_drift": +0.003,  "roas_mean": 3.4},
    "WINNER_2":   {"base_ctr": 0.020, "ctr_drift": +0.002,  "roas_mean": 2.7},
    "LOSER":      {"base_ctr": 0.004, "ctr_drift": -0.0005, "roas_mean": 0.6},
    "FATIGUE":    {"base_ctr": 0.022, "ctr_drift": -0.005,  "roas_mean": 2.4},
    "REJECT":     {"force_review": "text_overlay_too_high"},
    "DERIVATIVE": {"base_ctr": 0.019, "ctr_drift": 0.0,     "roas_mean": 2.2},
    "ORGANIC":    None,  # pure beta-sampled, no script
}
```

When Phase-2 ships 5 ads, scaffold (a test fixture or `seed/destiny_schedule.json`) assigns `[WINNER, WINNER_2, LOSER, FATIGUE, REJECT]` in randomized order. Agent doesn't know destinies — sees only insights. Reactions look autonomous because they are: destinies just guarantee the world produces signals to react to.

Regenerated ads (after REJECT) get destiny `ORGANIC`. Rotated derivatives get destiny `DERIVATIVE`.

### Sim event timeline (60s real after ship at 4800x)

| Sim day | Real-time | World event | Agent reaction |
|---|---|---|---|
| 0 (ship) | 0s | Ship 5 ads. 1 immediately REJECTED (force_review). | **REGENERATE-ON-REJECT** — reads `review_feedback`, calls `creative-mcp.generate_creative(derivative_of=..., hint="less text")`, ships #6 (ORGANIC) |
| 1 | 18s | All ACTIVE → LEARNING. CTRs sampling. | HOLD (learning) |
| 2 | 36s | Ad #3 (LOSER) CTR < 0.5% confirmed over 2d. #1, #2 trending up. | **KILL** ad #3 |
| 3 | 54s | #1, #2 STEADY @ ROAS > 2.0. #4 (FATIGUE) CTR-decay > 15%/24h. | **SCALE** #1 + #2 (×2 budget). **FATIGUE-ROTATE** #4 → derivative #4b (DERIVATIVE) |
| 3.5 | 63s | **Audience scans QR, real Solana tx**. Order row written with `ad_id=#1` (highest-ROAS). | (optional) further **SCALE** #1 |
| 4 | 72s | #4b ACTIVE. Others STEADY. | HOLD or minor scale |
| 5 (end) | 90s | Sim terminates. | **SURPLUS-RETURN** TX to owner-pocket. Summary card. |

### Shopify DTU order trickle (revenue side)

New background task in `shopify_dtu/`:

```python
async def order_trickle():
    while sim_running:
        await asyncio.sleep(1)
        for ad in active_winning_ads():
            metrics = dtu.insights_for(ad.id)
            # Poisson rate = clicks_24h × conversion_rate / 86400 per real-second
            rate = metrics.clicks_24h * 0.012 / 86400
            if random() < rate:
                write_order(
                    ad_id=ad.id,
                    click_id=metrics.last_click_id_or_synthetic(),
                    sku=pick_product_matching_audience(ad),
                    amount_usdc=sku.price,
                    tx_sig=f"sim_{uuid4().hex[:16]}",  # synthetic sig for sim orders
                )
                emit_webhook("order_paid", order_id=...)
```

Sim orders carry `tx_sig` prefixed `sim_` so dashboard can distinguish. Real audience purchase via Solana Pay = real `tx_sig`, no prefix.

### Live audience override

When `/checkout` reference-pubkey poll confirms a real on-chain tx, write the order tied to the **currently-highest-ROAS ad** (queried at confirmation time). Lets the audience purchase visibly lift the winning hook's metrics on stage.

```python
# shopify_dtu/routes/checkout.py
async def on_payment_confirmed(reference, tx_sig):
    ad_id = await dtu.get_top_performing_ad_id()
    write_order(ad_id=ad_id, click_id=session.click_id, sku=session.sku,
                amount_usdc=session.amount, tx_sig=tx_sig)
    emit_webhook("order_paid", ...)
```

Honest in narration: *"we tag your purchase to whichever ad is winning right now — what every real e-com agent does"*.

### Out-of-scope (deliberately cut from sim)

- External noise events (competitor campaign launch, weekend dip, holiday boost)
- Audience saturation curves
- Multi-creative-per-adset A/B testing within an adset
- Bid auction simulation, frequency caps
- Pixel attribution windows, view-through conversions
- Dynamic Creative Optimization (DCO)
- Multi-platform reallocation (Round 3 stretch — stays a stub)
- Customer LTV, repeat purchase, cohort tracking

If demo crashes for lack of these, the framing is "DTU mirrors what Meta + Shopify already do — we don't simulate those; the real surfaces handle them at scale."

### OWS integration

| Operation | Path | Why |
|---|---|---|
| Agent x402 settle (any inference, image, ad topup) | shell `ows pay request --wallet creative-roulette ...` via subprocess | Api-token + policy enforced at signing layer; this is the demo's trust story |
| Read agent balance, address, wallet list | `open-wallet-standard` Python SDK (`from ows import list_wallets, get_wallet, ...`) in-process | Fast, no subprocess; read-only so no policy concern |
| Owner top-up to agent wallet | **CUT.** Wallet pre-funded via `ows wallet create` + devnet USDC airdrop before pitch. | Saves ~2h scope; replaced by "wallet shown live, watch agent spend it" narrative |
| Customer checkout on Shopify DTU | Dual path: browser connect (Phantom/Solflare) OR Solana Pay QR (mobile) | Customer's personal wallet |
| Surplus return: agent → owner-pocket | shell `ows pay request` with policy allowing owner-pocket recipient | Closes trust loop; final on-chain TX visible |
| Claude Agent SDK inference billing from wallet | **TBD — needs brainstorm.** See PRD §3 decision 16. | Open: SDK ANTHROPIC_BASE_URL support, SSE+402, token estimation, prompt caching pricing |

**Hard rule:** never use Python SDK signing functions in agent code paths. SDK signs with owner credential which bypasses policy per OWS §Credential Semantics. Only the CLI api-token path enforces caps + allowlist.

### Wallet connector implementation pattern (from wishd)

Reference: `/Users/kirillmadorin/Projects/hackathons/open_agents_solana_collosseum/wishd/apps/web/app/providers.tsx`

wishd uses `@solana/react-hooks` 1.4.1 (Solana Foundation's official React hooks library) wrapped in `<SolanaProvider config={getSolanaClientConfig()} walletPersistence={{ autoConnect: true, storageKey: "wishd-solana" }}>`. Exposes `useWallet`, `useWalletSession`, `useSolTransfer`, `useSplToken` via `@solana/react-hooks`.

For our HTML/JS dashboard (Phase 1C): decide during build:
- **Option A (recommended for polish):** ship a tiny React island inside dashboard_web/ that mounts only the wallet button + sign-transaction modal. Rest of dashboard stays vanilla JS. ~3h.
- **Option B (faster):** detect `window.solana` (Phantom) and `window.solflare` directly, call their `signAndSendTransaction({transaction, network: "devnet"})` methods. No React, no build chain. ~1h, less polished. Wallet-standard library can also be loaded via CDN for unified detection.

Both flows write the resulting `tx_sig` to the dashboard's `/api/topup` or `/api/checkout` endpoint, which polls the reference pubkey to confirm.

---

## 6. Demo arcs

### Demo A — full money loop (90s, primary)

| t | Beat | Surface | Tech that fires |
|---|---|---|---|
| 0:00 | Owner hands laptop. "Apitherapy sells honey. They want more customers. Watch what the agent does with $50 USDC." | Screen 1 onboard | Dashboard shows wallet balance via OWS Python SDK read |
| 0:05 | Owner pastes `apitherapy.rs`. Hit Go. | Loader streams ✓ lines: ✓ Read store · 4 SKUs · ✓ Inferred audience · ✓ Found 10 competitor ads · ✓ Drafted plan | `/onboard` POST → scrape (or fallback bundled seed) → seed Shopify DTU |
| 0:18 | Plan screen: 4 honey SKUs, audience inferred, $50/day proposed. Owner clicks "Run." | Screen 2 plan | — |
| 0:25 | Agent generates 6 ads. Strategist → Creator → Editor visible per ad. Wallet ticker decreases per call ($0.005 strategist, $0.039 creator, $0.001 editor). | Screen 3 review (typing dots → ✓) | `creative-mcp` subagent loop, x402 settles inference_proxy per call via `ows pay request` shell |
| 0:48 | Owner approves 4 ads, ships. Sim multiplier ticks up to 4800x. | Screen 4 monitor — agent timeline panel scrolls live: SHIPPED ad #1, #2, #3, #4 with thumbnails | MCP create_campaign/adset/creative/ad to Meta DTU |
| 0:55 | Lifecycle plays: PENDING → ACTIVE → LEARNING. One ad rejected for text-heavy image. | Monitor ad cards flip states; agent panel: "FIXED — Meta rejected, regenerated with less text" | DTU lifecycle FSM emits review_feedback, agent picks up + calls creative-mcp.generate_creative(derivative_of=...) |
| 1:00 | **Two payment paths shown.** Audience can either (a) scan QR on phone (Solana Pay), OR (b) click "Connect wallet" on a laptop browser — both buy 1 jar honey for $3 USDC testnet. | Shopify DTU `/checkout` returns dual `{solana_pay_uri, reference_pubkey, recipient_address}` | Real Solana devnet TX, reference-pubkey poll detects either path |
| 1:08 | Dashboard reacts: ROAS jump on Hook B, attribution shown (`Order #421 ← Hook B ← tx_5j7s...`) | Monitor + attribution panel | DTU /insights joins click + order rows |
| 1:15 | Agent autonomously: SCALE Hook B, KILL 2 losers, FATIGUE-ROTATE 1 winner | Decision log streaming | Agent SDK loop reads insights, calls MCP update_ad |
| 1:25 | OWS policy tighten live (`scripts/tighten_policy.sh`). Next agent top-up DENIED at signing layer. | Terminal pop-up + dashboard toast | OWS executable policy denial |
| 1:30 | Agent emits surplus-return TX: $50 → owner-pocket + $7.20 profit. Final summary card. | Screen 5 done | OWS-signed TX, allowlist check |

### Demo B — pure sim teaser (30s, secondary)

| t | Beat | Surface |
|---|---|---|
| 0:00 | Reset state. Same onboard → ship (8s, condensed). | Screen 1 → 4 fast |
| 0:08 | Owner picks 14400x from sim speed dropdown. Time-lapse begins. | Sim clock racing visibly |
| 0:10–0:25 | 5 sim-days play out in 15 real-sec. Agent panel scrolling: SHIPPED → ACTIVE → KILLED → SCALED → ROTATED → FIXED → KILLED. Wallet ticker dropping. | Activity panel = the show |
| 0:25 | Auto-stop at sim-day 5. Summary card: spend, sim-revenue, 38 decisions, all tx_sigs. | Screen 5 |
| 0:30 | "All of that — autonomous. Real customers next." End. | — |

Demo B is the **time-lapse credibility shot** — proves the agent really decides, not just on-stage theatrics. Show this after Demo A if time, OR cut it.

### Backup plan
- Live audience purchase fails → confederate with pre-funded testnet wallet scans QR + buys.
- Solana RPC down → local validator (Surfpool) already in stack.
- Agent SDK loop hangs → fall back to existing Claude Code agent at `agent/run.sh`.

---

## 7. Phase plan

Naming: `1A` through `1E` are parallel. `P2` integration sequential. `P3` polish.

### 7.0 Pre-flight (30 min, sequential, this session OR Cursor)

Goal: quick fixes that make existing build look 2x better, plus write all phase specs.

Tasks:
1. **Fix `insights_snapshots` write.** Add INSERT in `/insights` route — write computed insights to `insights_snapshots` table on every poll. Dashboard immediately shows real CTR/ROAS instead of "n/a".
2. **Fix ad-card label.** `dashboard/components.py` — replace `...{id[-4:]}` with `{name}` in ad card title.
3. **Fix `unsettled` tx_sig display.** Either mark visibly as `(devnet-mock)` or generate fake-but-real-looking sig until real x402 client lands.
4. **Allowlist additions to OWS policy.** Add `inference-treasury`, `shopify-treasury`, `owner-pocket` to `policies/spending-cap.py`.
5. **Add `destiny` column to `ads` table** and wire `insights_sampler.py` to honor it (see PRD §5.5 simulation contents). Migration in `dtu/db.py`.
6. **Add helper `get_top_performing_ad_id()`** to DTU for live-purchase override (Shopify DTU calls this on real-tx confirm).
7. **Add `/sim/destiny_schedule` POST endpoint** that ads-manager calls during ship phase to assign destinies. Body: `[{ad_id, destiny}, ...]`.
8. **Write Phase 1A–1F specs** in `docs/superpowers/specs/2026-05-29-phase-{1A,1B,1C,1D,1E,1F}-{slug}-spec.md`.

Acceptance:
- `pytest -x` still green.
- Dashboard cards now show "Cozy Evening — CTR 2.18 ROAS 1.11" instead of "...2000 — CTR n/a".

Tool: **Cursor Composer 2.5** (or main session if Cursor unavailable).

---

### 7.1 Phase 1A — Inference Proxy

**Tool:** Claude Code. **Worktree:** `../meta_ads-1A` branch `feat/phase-1a-inference-proxy`. **Hrs:** 5.

**Goal:** Single FastAPI service on :8001 that x402-gates a unified inference surface backed by Anthropic and OpenRouter upstreams. Replaces existing `image_proxy/`.

**Inputs:**
- Existing `image_proxy/main.py`, `image_proxy/cache/` (SHA256 cache pattern)
- Existing `dtu/x402_asgi.py` (canonical 402 wire shape)
- `OPENAI_API_KEY`, `OPENROUTER_API_KEY`, `ANTHROPIC_API_KEY` from `.env`

**Outputs:**
- New directory: `inference_proxy/` (replace `image_proxy/` in-place — keep name `image_proxy/` to avoid touching too many files? **Decision: rename to `inference_proxy/`** for narrative clarity, update `start_all.sh` + `.env` accordingly)
- Routes:
  - `POST /v1/messages` — Anthropic-shape passthrough (forward to `https://api.anthropic.com/v1/messages`)
  - `POST /v1/chat/completions` — OpenRouter passthrough (forward to `https://openrouter.ai/api/v1/chat/completions`)
  - `POST /v1/images/generate` — OpenRouter Gemini Flash Image (`google/gemini-2.5-flash-image` aka Nano Banana)
  - `GET /v1/models` — cached list with USDC pricing per request type
  - `GET /v1/usage?wallet=...` — spend ledger by category
- x402 challenge per-request: `maxAmountRequired = ceil(upstream_unit_cost × tokens_est × 1.0)` (pass-through, no margin)
- SHA256 cache by `(model, prompt_hash)` — cache hits still emit 402 → on settle, return cached body (cheaper for audience)
- Optional: client-side `x402_client/` Python module — httpx middleware that catches HTTP 402, shells `ows pay request --wallet creative-roulette --body <body>`, retries with `X-PAYMENT` header

**Cross-phase contract:**
```python
# Pricing model (frozen)
{
  "anthropic/claude-sonnet-4-6": {"input_per_1k": 0.003, "output_per_1k": 0.015, "currency": "USDC"},
  "anthropic/claude-haiku-4-5": {"input_per_1k": 0.001, "output_per_1k": 0.005, "currency": "USDC"},
  "google/gemini-2.5-flash-image": {"per_image": 0.039, "currency": "USDC"},
}
# Pricing fetched live from OpenRouter /models. Anthropic priced from hardcoded table.
```

**Acceptance:**
- `pytest tests/inference_proxy/` green (add: `test_402_challenge.py`, `test_anthropic_passthrough.py`, `test_or_image.py`, `test_cache.py`, `test_pricing_quote.py`).
- Smoke: `curl -X POST localhost:8001/v1/messages` returns 402 with correct wire shape; with `X-PAYMENT: mock`, returns Anthropic-shape response (mocked upstream for test).
- `ows pay request http://localhost:8001/v1/messages --method POST --body '{...}'` returns 200 with model output.

**Non-goals:**
- Video generation
- Streaming responses (SSE) — both Anthropic + OR support; if simple to passthrough, fine, else SKIP
- Token usage tracking returned to client beyond what upstream returns

**Open questions:**
- Token-count estimation for x402 quote: use Anthropic's count-tokens endpoint pre-flight? Or estimate via tiktoken? **Decision needed.** Recommend: estimate input via `len(prompt.split()) * 1.3`, post-settle reconcile (if actual cost > quote, log debt — not critical for demo).
- Cache eviction policy: none for demo (filesystem fills up over rehearsals, manual `rm -rf inference_proxy/cache/*`).

---

### Phase 1B extension: dual payment paths

Shopify DTU `/checkout` MUST return both: (a) `solana_pay_uri` for QR rendering, AND (b) `reference_pubkey` for browser-wallet path. Dashboard renders BOTH paths side-by-side on checkout screen. Reference pubkey is shared — both paths land in the same Solana RPC poll. Top-up flow REMOVED from finale scope (wallet pre-funded). Dashboard does still render wallet address + balance via Python SDK read for transparency.

### 7.2 Phase 1B — Shopify DTU + Solana Pay testnet

**Tool:** Codex CLI (adversarial perspective). **Worktree:** `../meta_ads-1B` branch `feat/phase-1b-shopify-dtu`. **Hrs:** 5.

**Goal:** Standalone FastAPI service on :8002 that mimics Shopify Storefront + Admin API for the SKUs Apitherapy DTU needs. Includes Solana Pay testnet checkout that emits real on-chain TX upon scan.

**Inputs:**
- Apitherapy product list (PRD §4)
- Apitherapy product photos (delivered by friend overnight; AI-augmented if missing)
- Solana devnet config from `.env` (USDC mint, RPC URL)
- Existing OWS spending-cap policy

**Outputs:**
- New directory: `shopify_dtu/`
  - `main.py` — FastAPI app + `order_trickle` background task (see PRD §5.5 Simulation contents)
  - `db.py` — SQLite schema: `products`, `orders`, `webhooks`, `attribution_clicks`
  - `order_sim.py` — background Poisson trickle, ties orders to currently-active winning ads via `dtu.get_top_performing_ad_id()` for live-purchase override
  - `routes/products.py` — GET /storefront/products, GET /storefront/products/{id}
  - `routes/checkout.py` — POST /storefront/checkout → returns `{solana_pay_uri, reference_pubkey, recipient_address, amount_usdc, mint}`; GET /storefront/checkout/{ref}/status (poll); POST /storefront/checkout/{ref}/submit_tx (browser-wallet path: client posts tx_sig after wallet signs, server still verifies via reference-pubkey poll)
  - `routes/orders.py` — GET /admin/orders, GET /admin/orders/{id}
  - `routes/webhooks.py` — POST /admin/webhooks (stub), receive POST when checkout confirmed
  - `routes/attribution.py` — POST /attribution/click (called by ad creative click), GET /attribution/{ad_id}
  - `solana_pay.py` — URI builder, reference-pubkey poller
  - `seed/apitherapy.json` — 4–6 SKUs + image refs
- New MCP server: `shopify_mcp/` exposing 6 tools:
  - `list_products()` 
  - `get_product(id)`
  - `list_orders(since?, ad_id?)`
  - `get_order(id)`
  - `get_revenue_summary(window=7d)`
  - `get_attribution(ad_id)` → joins clicks + orders, returns ROAS-ready rows
- Updates to `start_all.sh` to launch Shopify DTU on :8002
- Updates to `.mcp.json` to register `shopify` MCP

**Cross-phase contract:**
```
Solana Pay URI format:
solana:<MERCHANT_WALLET>?amount=<USDC>&spl-token=<USDC_MINT>&reference=<REF_PUBKEY>&label=<BRAND>&message=<DESC>&memo=ad_<AD_ID>

Reference pubkey is freshly generated per checkout.
Server polls `getSignaturesForAddress(REF_PUBKEY)` on Solana devnet RPC.
On confirmation: write `orders` row + emit webhook + return success.

Ad creative `link` field will be set by ads-manager to:
  http://localhost:8002/storefront/products/<sku>?click_id=<UUID>&ad_id=<AD_ID>
Storefront landing records click in attribution_clicks table.
On checkout, click_id is captured → joined to order at confirmation.
```

**Acceptance:**
- `pytest tests/shopify_dtu/` green: `test_products_list.py`, `test_checkout_solana_pay_uri.py`, `test_attribution_join.py`, `test_order_status_poll.py`, `test_webhook_signature.py`.
- Live smoke: 
  - `curl localhost:8002/storefront/products` returns Apitherapy SKUs
  - `curl -X POST localhost:8002/storefront/checkout -d '{"sku":"linden_500g","click_id":"abc"}'` returns Solana Pay URI
  - Pay via `ows pay request` from a separate wallet → reference detected → order row written
  - `curl localhost:8002/attribution/<ad_id>` returns the linked order
- MCP smoke: `python -m shopify_mcp` JSON-RPC handshake returns serverInfo, `tools/list` returns 6 tools, each callable end-to-end.

**Non-goals:**
- Real Shopify OAuth
- Cart / multi-item checkouts (single-SKU only for demo)
- Webhook HMAC verification (stub it)
- Refund flow

**Open questions:**
- Which Solana devnet RPC? Surfpool (`https://402.surfnet.dev`) or stock devnet? **Decision:** Surfpool (consistent with existing `.env`).
- Merchant wallet: friend's real Solana address OR derive one for demo? **Decision:** if friend provides address, use his (theatre boost); else generate.

---

### 7.3 Phase 1C — Dashboard re-design

**Tool:** Antigravity CLI (Gemini 2.5, large context, frontend strength). **Worktree:** `../meta_ads-1C` branch `feat/phase-1c-dashboard-html`. **Hrs:** 5.

**Goal:** Replace Streamlit dashboard with an HTML/JS app that judges + owner recognize as a real product. Two views: cozy Owner Monitor + Meta-blue Ads Manager.

**Inputs:**
- Existing `dashboard-prototype/index.html` (palette + components — REUSE)
- `claude-design-system-prompt/` — load as system prompt (Antigravity equivalent: `--system-prompt-file`)
- Existing DTU read endpoints (`/insights`, `/decision`, `/sim/time`, etc.)
- New endpoints from Phases 1A (proxy `/v1/usage`) and 1B (Shopify DTU `/admin/orders`)

**Outputs:**
- New directory: `dashboard_web/`
  - `index.html` — owner view
  - `ads_manager.html` — FB-style view
  - `style.css` — extracted from prototype's inline `<style>` + design-system tokens
  - `app.js` — vanilla JS poller (every 500ms), event-stream feed renderer
  - `server.py` — FastAPI on :8501 serving static + thin proxy endpoints `/api/state` (aggregates DTU + Shopify DTU + inference_proxy data)
**Approach: resurrect prototype with live backend, don't rebuild.** Prototype already has 5 screens, Activity panel, ad grid, stat cards, day tracker, palette. Job is wiring + extension.

- **Screen 1 onboard** (existing) — wire Go button to `/onboard` endpoint. Stream real ✓ lines from response.
- **Screen 2 plan** (existing) — populate from real Shopify DTU products + agent's inferred audience. Remove payment block (wallet pre-funded). Add "Launch" button.
- **Screen 3 review** (existing) — populate ad grid with real creatives from creative-mcp. Each card shows real image + hook + cost. Approve/reject toggles status.
- **Screen 4 monitor** (existing, MAJOR EXTENSION) — see below.
- **Screen 5 summary** (existing) — real numbers, real tx_sigs, surplus return shown.

### Screen 4 extensions (the demo's main stage)

- **Top bar:** brand chip (Apitherapy) + wallet ticker (3 lines: ad spend / inference / image gen) + balance + cap progress + **sim speed dropdown** (1x / 100x / 4800x / 14400x) + pause button
- **Ad tile grid** (existing): real photos, lifecycle badges, hook category, CTR/ROAS, sparkline. Smooth animation on state changes.
- **Agent timeline panel** (extend existing Activity panel):
  - Each row = one agent action with `[ts] [icon] [verb] [target] [outcome] [cost] [tx_sig]`
  - Inline thumbnail preview when action is `creative_generated` or `rotated` (16:9 image, 80px wide)
  - Reasoning line under verb (`why` field)
  - Filter tabs: All / Shipped / Decisions / Cost
  - Click row → expand to show tool_call + args + result
  - Color-code per action verb (shipped=accent, killed=bad, scaled=ok, rotated=warn, fixed=neutral, blocked=bad)
  - **Live SSE stream** from `/api/timeline` — animate new rows in from top
- **Guardrails panel** (existing): keep, show live cap usage from OWS policy ledger
- **Tab toggle:** "Owner view" (default, cozy serif, this layout) ↔ "Ads Manager view" (Meta-blue, dense table, columns: Status / Name / Budget / Reach / Impr / CTR / Spend / ROAS / Actions). Same data, two skins.
- **Optional Langfuse link/iframe** (if Phase 1F shipped): button "Open trace in Langfuse" → deep-links current run.
- **Owner attribution panel** (new small card): orders linked to ads, e.g. "Order #421 ← Hook B `Day 4 of feeling like you live in a spa` ← tx `5j7s...pQrK`"
- Wallet connector module: minimal React island (`dashboard_web/wallet/`) OR vanilla `window.solana/solflare` detector, mounted on:
  - **Checkout screen ONLY** (Shopify DTU): two cards side-by-side — left "Connect wallet" (browser sign) + right "Solana Pay QR" (mobile); both share the same `reference_pubkey` so server detects either path
  - Wallet detection: support Phantom + Solflare (devnet). Optionally Backpack.
  - On sign success → POST tx_sig to backend → backend confirms via reference-pubkey RPC poll (browser tx_sig is convenience hint; reference poll is source of truth)
- Wallet balance display (top of dashboard): live read via Python SDK `get_wallet("creative-roulette")` + Solana devnet RPC `getTokenAccountsByOwner` for USDC SPL balance. No top-up UI — wallet is pre-funded before pitch.
- Streamlit deprecation: `dashboard/` directory kept but `start_all.sh` swaps to `dashboard_web/`

**Cross-phase contract:**
```
GET /api/state returns:
{
  "sim": {"now": "...", "sim_day": int, "multiplier": int},
  "wallet": {"balance_cents": int, "cap_day_cents": int, "cap_hour_cents": int,
             "spent_today_cents": int, "by_category": {"inference": int, "image": int, "ad_spend": int}},
  "ads": [{"id": str, "name": str, "status": str, "hook": str, "image_url": str,
           "ctr": float, "roas": float, "spend_usdc": float, "lifecycle": str,
           "sparkline": [float, float, ...]}],
  "decisions": [{"ts": str, "action": str, "ad_id": str, "reasoning": str, "cost_usdc": float}],
  "tx_feed": [{"ts": str, "type": str, "amount_usdc": float, "tx_sig": str, "to": str}],
  "orders": [{"ts": str, "ad_id": str, "click_id": str, "sku": str, "amount_usdc": float, "tx_sig": str}]
}
```

**Acceptance:**
- `claude-design-system-prompt`'s `polish-pass` skill returns "PASS" or only minor findings.
- `ai-slop-check` skill returns clean.
- `accessibility-audit` skill: WCAG AA on color contrast, all interactive elements keyboard-reachable.
- Visual diff vs `dashboard-prototype/_s4.png` (monitor screen) within 80% structural similarity.
- Owner view renders in <1s, polls without flicker.
- Ads Manager view: 3 columns visible, sparklines drawn, lifecycle badges colored correctly.

**Non-goals:**
- WebSocket streaming (polling is fine for demo)
- React / framework (vanilla JS only, single-file deps via CDN OK)
- Editing controls (agent owns the state; read-only UI except for sim controls)
- Login / multi-tenant

**Open questions:**
- Sparkline library: `chartjs` CDN or inline SVG generator? **Decision:** inline SVG (smaller, no deps).
- Streamlit `/` route conflict on :8501? **Decision:** decommission Streamlit before launch; same port, new server.
- Wallet connector: React island (build chain via Vite, ~3h, polished) OR vanilla `window.solana` detection (~1h, less polished)? **Decision:** start vanilla; upgrade to React island if time permits during 1C. Reference pattern: `wishd/apps/web/app/providers.tsx` + `@solana/react-hooks` 1.4.1 with `<SolanaProvider walletPersistence>`.

---

### 7.4 Phase 1D — Agent SDK + Creative subagent

**Tool:** Claude Code. **Worktree:** `../meta_ads-1D` branch `feat/phase-1d-agent-sdk`. **Hrs:** 4.

**Goal:** Replace Claude-Code-based ads-manager with Claude Agent SDK Python loop. Add Creative subagent as Strategist→Creator→Editor MCP server. Both billed via inference proxy.

**Inputs:**
- Existing `agent/system_prompt.md` (KILL/SCALE/FATIGUE-ROTATE rules — port to SDK)
- Inference proxy contract from Phase 1A
- Motion video insights (in this conversation):
  - Strategist→Creator→Editor split
  - 5-axis 0–10 LLM-judge rubric: hook / emotion / social-proof / feature / surprise
  - First 3–5s visual must differ between variants (Andromeda rule)
  - Winner threshold: ≥10× account-avg ROAS
- Claude Agent SDK Python (latest, check `pip show claude-agent-sdk` or fall back to direct Anthropic SDK + custom tool-loop)

**Outputs:**
- New directory: `agent_sdk/`
  - `ads_manager.py` — main agent loop using Anthropic SDK or claude-agent-sdk, `ANTHROPIC_BASE_URL=http://localhost:8001`
  - `decision_policy.py` — KILL/SCALE/FATIGUE/REGEN rules as pure functions
  - `tools/` — wraps MCP tools (meta-ads, shopify, creative-mcp) as SDK tools
  - `x402_client.py` — httpx transport middleware: catch 402, shell `ows pay request --wallet creative-roulette --key $OWS_KEY --method POST --body '<JSON>'` via subprocess (api-token + policy enforced); parse stdout for tx_sig; retry with `X-PAYMENT` header. **DO NOT** use `open-wallet-standard` Python SDK signing here — SDK with owner credential bypasses policy. Subprocess shell to CLI is the only policy-compliant path.
  - `run.sh` — equivalent of `agent/run.sh` but invokes `python -m agent_sdk.ads_manager`
- New MCP server: `creative_mcp/`
  - `server.py` — FastMCP exposing tool `generate_creative(brand, hook_angle, voice, brief)`
  - Internal: Claude Agent SDK loop with three internal calls:
    - **Strategist**: Claude Haiku 4.5 (cheap) — picks audience, persona, value driver
    - **Creator**: OR Gemini 2.5 Flash Image — generates image (via inference_proxy)
    - **Editor**: Claude Haiku 4.5 — LLM-as-judge using 5-axis rubric; if below threshold, retry up to 2x
  - Returns `{creative_id, image_url, hook_text, cost_usdc, score}`
- `.mcp.json` updated to register `creative-mcp`
- Migration: existing `agent/` directory kept untouched until merge — rollback friendly

**Cross-phase contract:**
```python
# creative-mcp tool signature
generate_creative(
  brand: str,           # "Apitherapy / Hivebits"
  hook_angle: str,      # "transformation" | "social-proof" | "premium" | "save-time" | "FOMO"
  voice: str,           # "Cozy, premium, slow-living. Serbian heritage."
  brief: str,           # short prompt context
  ad_target: dict,      # {"product_sku": "linden_500g", "audience": "..."}
) -> dict
# returns: {
#   "creative_id": str,        # to pass to meta-ads create_ad_creative
#   "image_url": str,          # x402-cached image url
#   "hook_text": str,          # primary text
#   "headline": str,           # ad headline
#   "cost_usdc": float,        # rolled-up: Strategist + Creator + Editor
#   "score": float,            # 0-10 from Editor
#   "subagent_log": [...]      # for dashboard narration
# }
```

**Acceptance:**
- `pytest tests/agent_sdk/` green: `test_decision_policy.py`, `test_x402_client.py`, `test_ads_manager_cold_run.py` (mocked DTU + proxy).
- `pytest tests/creative_mcp/` green: `test_generate_creative.py` (mocked proxy).
- Live cold-run: `bash agent_sdk/run.sh` with brief.example.json runs 3 sim-days end-to-end, ships at least 3 ads, kills at least 1, scales at least 1, all visible in dashboard.
- Wallet ticker after cold-run shows non-zero inference + image categories.
- Decision log includes Strategist/Creator/Editor sub-steps with cost lines.

**Non-goals:**
- Multi-agent parallelism (creative-mcp spawns serial subagent steps for demo clarity; parallelize post-hackathon)
- Hot reload of system prompt
- Self-modifying agent
- Long-term memory beyond decision_log

**Open questions:**
- Claude Agent SDK Python — is the latest stable? Check `pip install claude-agent-sdk`. If not stable, fall back to direct Anthropic SDK + manual tool-use loop with same architecture. **Decision: probe at start of phase, choose lower-risk path.**
- Strategist+Editor can share single Claude call if scope is tight; recommend separate for narration clarity.
- Image cache: when Editor rejects, retry generates new image_hash → cache miss → new x402 settle. **Acceptable** (story: "Editor rejected, paid for a new variant").

---

### 7.5 Phase 1E — Bootstrap onboarding backend

**Tool:** Cursor Composer 2.5 (or main session if Cursor unavailable). **Worktree:** main. **Hrs:** 2.

**Goal:** Wire the existing `dashboard-prototype/index.html` Screen 1 onboarding loader to a real backend that seeds the Shopify DTU and configures Meta DTU for the brand.

**Inputs:**
- Existing `dashboard-prototype/index.html` (Screen 1 already has loader UI)
- Shopify DTU from Phase 1B
- Apitherapy data from PRD §4

**Outputs:**
- New endpoint on Meta DTU (`dtu/routes/onboard.py`): `POST /onboard {url}`
  - Fetch `<url>/products.json` (Shopify public endpoint) — if 200, parse + seed
  - If 404 / not Shopify: fallback to bundled `seed/apitherapy_brand.json`
  - Forward seed to Shopify DTU `/admin/products/bulk_create`
  - Return `{products: [...], brand: {name, voice, audience}}`
- `dashboard-prototype/index.html` JS updated: on "Go" button, fetch `/onboard` and stream ✓ lines based on real response
- Fallback console lines for Apitherapy (since they're not Shopify): hand-baked stream that matches the real seed loading

**Acceptance:**
- Paste `apitherapy.rs` → loader streams real product count from response (4 products / 1 category) within 2s.
- Paste arbitrary URL → fallback to demo brand, loader still completes.
- Shopify DTU receives seeded products via bulk_create — verify via `curl localhost:8002/storefront/products`.

**Non-goals:**
- Real Shopify OAuth
- LLM-based brand voice inference (use bundled voice for Apitherapy)
- Multi-step wizard (single Go → loader → Connect FB → Screen 2)

**Open questions:** None — light wiring task.

---

### 7.5b Phase 1F — Langfuse observability (optional, P1, ~1.5h)

**Tool:** Cursor or Claude Code. **Worktree:** main (light touch). **Hrs:** 1.5.

**Goal:** Pipe every Claude call + MCP tool call + x402 settle into Langfuse for production-grade observability. Show side-panel link in dashboard.

**Approach:**
- Langfuse Cloud free tier (`https://cloud.langfuse.com`) for zero setup, or self-host via Docker compose if offline.
- `pip install langfuse`, set `LANGFUSE_PUBLIC_KEY` + `LANGFUSE_SECRET_KEY` + `LANGFUSE_HOST` in `.env`.
- Wrap agent functions with `@observe()` decorator OR use Claude Agent SDK OTel exporter pointed at Langfuse OTel endpoint.
- Each `emit_action(...)` ALSO logs to Langfuse via `langfuse_context.update_current_observation(input=..., output=..., metadata={"cost_usdc":...})`.
- Dashboard top bar: "Open in Langfuse" button → deep-link `https://cloud.langfuse.com/project/<id>/traces/<run_id>`.

**Acceptance:**
- Cold-run agent for 1 sim-day → Langfuse trace tree shows: agent_loop → 5x creative_generate → strategist/creator/editor spans → meta-ads tool calls → cost rolled up.
- Dashboard link opens correct trace.

**Non-goals:**
- Custom Langfuse dashboards
- Scoring / evaluation pipelines
- Production Langfuse self-host

**Cuts cleanly if behind:** built-in Activity panel is the trace; Langfuse is bonus credibility.

### 7.6 Phase 2 — Integration (sequential, ~3h)

**Tool:** Claude Code (main session). **Worktree:** main. **Hrs:** 3.

Sequence:
1. Merge `feat/phase-1a-inference-proxy` → main. Run `pytest -x`. Smoke `/v1/messages` and `/v1/images/generate`.
2. Merge `feat/phase-1b-shopify-dtu` → main. Run `pytest -x`. Smoke `/checkout` flow.
3. Merge `feat/phase-1c-dashboard-html` → main. Replace Streamlit in `start_all.sh`. Run dashboard via browser, verify all 3 panels populate.
4. Merge `feat/phase-1d-agent-sdk` → main. Update `.mcp.json` to include `creative-mcp` and `shopify-mcp`. Run cold-run of `agent_sdk/run.sh`.
5. Merge 1E changes (already on main).
6. End-to-end live smoke: 
   - `bash scripts/start_all.sh` (5 services: meta DTU, inference proxy, shopify DTU, dashboard server, creative MCP via agent SDK)
   - Curl through entire Demo A arc programmatically: onboard → fund → ship → buy → confirm → scale → return surplus
   - Verify all on-chain TX visible in dashboard
7. Allowlist update merge: add `inference-treasury`, `shopify-treasury`, `owner-pocket` to `spending-cap.py`.
8. Tag `v0.4.0-finale-ready`.

Acceptance: 
- All previous pytest still green (111+ baseline)
- New pytest green (phases 1A+1B+1C+1D contribute ~50 more tests)
- 5-service `start_all.sh` brings up cleanly
- Manual Demo A run through full arc in <120s

---

### 7.7 Phase 3 — Polish + rehearsal (~2h)

**Tool:** Cursor Composer 2.5 (visual tweaks) + Claude Code (narration). **Worktree:** main. **Hrs:** 2.

Tasks:
1. Visual polish pass on dashboard via `claude-design-system-prompt/skills/polish-pass.md`
2. Update `demo/script.md` with new arc (Demo A 90s + Demo B 30s)
3. Update `demo/RECORDING.md` for 2-screen setup (laptop + projector for QR)
4. Record `demo/backup.mp4` — 3 full rehearsals, keep best
5. Tighten narration cues — agent's spoken cues during loader, fund, ship, scale beats
6. Final pre-flight checklist (services, ports, wallets, balance, env)
7. Confirm Hivebits assets received from friend, photos integrated

Acceptance:
- 3 successful rehearsals (no service crash, no manual interventions beyond audience-purchase QR)
- `demo/backup.mp4` ≥80s duration with audio
- Owner test: hand laptop to a non-engineer, can they follow the demo without explanation? Capture feedback.

---

## 8. Cross-phase contracts (frozen)

These contracts MUST be honored by every phase. Changes require PRD update + propagation.

### Pricing model
See §7.1.

### Solana Pay URI
See §7.2.

### Ad-link URL format
```
https://shopify-dtu/storefront/products/<sku>?click_id=<UUID>&ad_id=<META_AD_ID>
```

### Wallet topology
See §5.

### MCP server list (registered in `.mcp.json`)
- `meta-ads` (existing, fork)
- `shopify` (new, from Phase 1B)
- `creative-mcp` (new, from Phase 1D)

### x402 wire shape (frozen, do not change)
```json
{
  "x402Version": 2,
  "error": "X-PAYMENT required",
  "accepts": [{
    "scheme": "exact",
    "network": "solana:<chain>",
    "maxAmountRequired": "<cents-string>",
    "asset": "<usdc-mint>",
    "payTo": "<recipient>",
    "resource": "<url>",
    "description": "<text>",
    "mimeType": "application/json",
    "maxTimeoutSeconds": 60
  }]
}
```

### Dashboard state API
See §7.3 cross-phase contract.

---

## 9. Tool assignment & style discipline

### Assignments (justification recap)

| Phase | Tool | Reason |
|---|---|---|
| Pre-flight | Cursor or main | Trivial edits, IDE-fast |
| 1A | Claude Code | x402 + MCP + Anthropic SDK familiar terrain |
| 1B | Codex CLI | Isolated module, adversarial Python, Solana Pay |
| 1C | Antigravity CLI | Large-context HTML/CSS frontend, design system load |
| 1D | Claude Code | Anthropic SDK + creative subagent + MCP wrapper |
| 1E | Cursor | Light wiring on existing HTML + new endpoint |
| 2 | Claude Code main | Sequential integration needs taste |
| 3 | Cursor + Claude | Tweaks + narration |

### Style discipline (enforced across all tools)

- Python 3.13, `ruff` defaults
- Conventional commits: `feat(scope): ...`, `fix(scope): ...`, `test(scope): ...`
- No emojis in code or commit messages (unless prior commit pattern uses them)
- No Co-Authored-By trailers
- One commit per task in phase plan
- Pytest must pass before each commit
- Snake_case module names; CamelCase classes
- Docstrings only on public functions, ≤1 line unless behavior is non-obvious
- No premature abstraction — finale build, not platform code

---

## 10. Risk register

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Hivebits assets late | Med | High | Bundle minimal seed JSON tonight; AI-generate placeholder honey images via OR Gemini Flash Image as backup |
| Solana Pay testnet RPC flaky | Med | High | Surfpool fallback; pre-record audience purchase moment; confederate wallet ready |
| Multi-tool style drift | High | Med | Tight contracts, pytest gates, conventional commits enforced, integration phase 2 reviewer |
| Antigravity CLI unfamiliar | Med | Med | Fall back to Claude Code for 1C; design-system-prompt was Claude-native |
| Cursor 2.5 unfamiliar | Med | Low | Fall back to Claude Code; phases 1E + P3 polish work |
| Claude Agent SDK API drift | Med | Med | Probe at start of 1D; fall back to direct Anthropic SDK + tool-use loop |
| x402 client middleware shells too slow per call | Low | Med | Cache successful settlements per session; pre-warm common prompts during rehearsal |
| OpenRouter rate-limit mid-demo | Low | High | Cache responses by hash; pre-warm during rehearsal |
| Surplus-return TX requires policy update mid-demo | Med | Low | Pre-add `owner-pocket` to allowlist; smoke test before pitch |
| Live audience won't scan QR | Low | High | Confederate (you, or me, or trusted friend) with pre-funded wallet stand by |
| Service-orchestration bug from 5 services | Med | High | `start_all.sh` rehearsed 3 times; tmux pane logs visible during pitch |
| HTML/JS dashboard FOUC on load | Low | Low | Inline critical CSS; preload Hivebits hero image |

---

## 11. Cuts hierarchy (if behind)

In order of acceptable loss:

1. ❌ Phase 1F Langfuse — save 1.5h. Built-in Activity panel is fallback trace.
2. ❌ Demo B (pure sim teaser) — save 0 hrs but reduce pitch by 30s
3. ❌ FB Ads Manager view toggle (Phase 1C) — keep only Owner view, save ~1.5h
4. ❌ Surplus-return TX — save 0.5h (story weaker but live)
5. ❌ Sparklines in ad cards — save 0.5h
6. ❌ Attribution panel in dashboard — keep aggregated ROAS only, save 1h
7. ❌ Real Apitherapy site fetch in 1E — hard-code seed, save 1h
8. ❌ Time-simulation speed dropdown — fix at 4800x, save 0.5h (Demo B becomes harder)
9. ❌ Phase 1D — keep current Claude Code agent loop, image gen + ad spend settled via x402 but Claude calls not. Save 4h. STORY MUCH WEAKER but viable.
10. ❌ Phase 1C agent timeline panel extensions — keep static Activity rows from prototype. Save 2h. Demo less visceral.
11. ❌ Phase 1C dashboard entirely — keep Streamlit + apply quick fixes only. Save 5h. STORY WEAK but viable.

**Never cut:**
- Phase 1A inference proxy (story spine)
- Phase 1B Shopify DTU + Solana Pay (revenue proof)
- Live audience purchase moment (the climax)
- OWS policy denial moment (trust proof)
- Existing OWS + x402 + Pipeboard MCP stack (already shipped)

---

## 12. Pre-flight checklist (morning of build day)

- [ ] `git pull` clean, on main
- [ ] `pytest -x` green (111 baseline)
- [ ] `.env` exists, `OWS_KEY` populated
- [ ] **Wallet pre-funded.** `ows wallet info creative-roulette` shows ≥ $50 USDC on Solana devnet (airdrop via faucet before pitch — see https://faucet.solana.com or Surfpool's built-in)
- [ ] `pip install open-wallet-standard` succeeded; `python -c "from ows import get_wallet; print(get_wallet('creative-roulette'))"` returns address
- [ ] Langfuse keys in `.env` (if Phase 1F included): `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST=https://cloud.langfuse.com`
- [ ] Sim multiplier sanity check: `curl localhost:8000/sim/time` returns `multiplier`; `POST /sim/clock {multiplier: 14400}` accepted; dashboard speed dropdown reflects change
- [ ] Agent dry-run at 4800x for 1 sim-day passes — observe agent panel emits actions in real time
- [ ] Surfpool reachable: `curl https://402.surfnet.dev/health`
- [ ] Hivebits assets received (4–6 photos in `seed/apitherapy/images/`, prices in PRD §4 confirmed)
- [ ] OpenRouter API key in `.env` (`OPENROUTER_API_KEY=sk-or-...`)
- [ ] Anthropic API key OR OAuth in `.env`
- [ ] Cursor IDE open at repo root (if using Phase 1E + P3)
- [ ] Antigravity CLI installed: `antigravity --version` (if using Phase 1C)
- [ ] Codex CLI installed: `codex --version` (if using Phase 1B)
- [ ] Worktrees clean: `git worktree list` shows main only
- [ ] All 5 phase spec files present in `docs/superpowers/specs/`
- [ ] Phone or second device ready with Phantom/Solflare on devnet (for QR scan demo)

---

## 13. Open questions for owner (resolve before build day)

1. **Hivebits real Solana wallet for theatre purchase recipient?** Yes/no/which address.
2. **Cursor Composer 2.5 available?** Yes → assign Phase 1E + P3. No → main session covers.
3. **Antigravity CLI installed and tested?** Yes → assign Phase 1C. No → Claude Code covers 1C.
4. **Codex CLI working with current Python env?** Yes → assign Phase 1B. No → Claude Code covers.
5. **Owner wallet recipient address** for surplus return.
6. **Demo length budget at the pitch:** strict 5 min, or flexible? Affects Demo B inclusion.
7. **Recording fallback acceptable on stage?** Or live-only attempt regardless of risk?
8. **Brand name pronunciation: "Apitherapy" or "Hivebits"** primary on stage?
9. **Claude Agent SDK billing brainstorm** — needs dedicated session BEFORE Phase 1D starts. Open issues per §3 decision 16. Probe `claude-agent-sdk` Python package internals: does it honor `ANTHROPIC_BASE_URL` env var, does it use streaming, can we wrap its httpx transport.

---

## 14. References

### In-repo
- `docs/superpowers/specs/2026-05-15-creative-roulette-design.md` — original PRD
- `docs/superpowers/specs/2026-05-15-light-onboarding-redesign.md` — onboarding HTML prototype spec
- `docs/superpowers/specs/SHARED_CONTRACTS.md` — §11 canonical decisions (x402 wire format)
- `docs/superpowers/plans/ERRATA.md` — per-bundle patches
- `HANDOFF_STATUS.md` — Round 3 demo-ready report
- `dashboard-prototype/index.html` — 5-screen HTML reference

### External
- Apitherapy site: https://www.apitherapy.rs/en
- Apitherapy shop: https://www.apitherapy.rs/en/shop
- Claude Design System Prompt: `/Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/claude-design-system-prompt`
- OpenWallet Standard: https://docs.openwallet.sh/
- x402 protocol: https://x402.org/
- Solana Pay docs: https://docs.solanapay.com
- Solana Pay × Shopify: https://shopifydocs.solanapay.com/
- StrongDM Factory (DTU technique): https://factory.strongdm.ai/techniques/dtu
- Pipeboard meta-ads-mcp: https://github.com/pipeboard-co/meta-ads-mcp
- Anthropic Claude Agent SDK (Python): probe at build time
- OpenRouter models endpoint: https://openrouter.ai/api/v1/models
- Antigravity CLI: https://antigravity.google/product/antigravity-cli
- Cursor Composer 2.5: https://cursor.com/blog/composer-2-5

### Domain (Motion ads videos — relevant rules)
- Winner threshold: ≥10× account-avg ROAS
- Track winners-per-week (not hit-rate)
- Strategist → Creator → Editor split (hard-separate)
- First 3–5s visual must differ between variants (Andromeda)
- 5-axis LLM-judge rubric: hook / emotion / social-proof / feature / surprise
- Aggressive culling — 50% are losers, kill fast
- Volume > per-ad precision

---

## End

This PRD is the single source of truth for finale build (2026-05-29).
Fresh sessions read this first, then invoke `superpowers:brainstorming` or `superpowers:writing-plans` per phase to produce per-phase plans, then hand to assigned tool in assigned worktree.
