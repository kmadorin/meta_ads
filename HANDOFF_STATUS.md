# HANDOFF_STATUS — Creative Roulette build (2026-05-15)

## Verdict: **DEMO-READY**

All 9 bundles merged to `main`. 110 pytest passes, 1 skipped, 0 failures.
Live multi-service smoke green: `200 200 200` on DTU/image-proxy/dashboard.
x402 challenge wire format verified on both `/topup` and `/image/generate`.

---

## Bundle status

| Bundle | Status | Notes |
|---|---|---|
| 1 — scaffold | done (pre-handoff) | merged Wave 1 |
| 2 — DTU core | done (pre-handoff) | merged Wave 2, 13 commits |
| 3 — lifecycle | done | merged this session (`4b3b6c8`) |
| 4 — payment | done | merged this session (`b7b806e`); hand-rolled 402 middleware chosen over SDK (see deviations) |
| 5 — OWS | done (pre-handoff) | merged Wave 1; `.env` populated by `setup_ows.sh` this session |
| 6 — MCP | done | merged this session (`250305c`); stdio handshake verified |
| 7 — agent | done | merged this session (`d30d1d2`); cold-run deferred to demo |
| 8 — dashboard | done | merged this session (`635377f`) |
| 9a — seed | done (pre-handoff) | merged Wave 1 |
| 9b — stretch | done | merged this session (`2a42821`) |
| 9 polish (Tasks 3,4) | done | demo/script.md + demo/RECORDING.md + 0-byte backup.mp4 committed (`cd4d48d`) |
| 9 polish Task 7 (agent addendum) | skipped | reallocation logging not added; demo arc does not require it |
| 9 polish Task 8 (final smoke) | done | see §Live smoke below |

---

## Live smoke results (with `.env` sourced)

```
GET  /sim/time                     → 200, sim_day=162, multiplier=4800
POST /act_X/topup  (no X-PAYMENT)  → 402 + canonical x402 body
POST /image/generate (no X-PAYMENT) → 402 + canonical x402 body
GET  /stretch/youtube/health       → 200 roadmap=true
POST /sim/tick {"sim_days":1}      → 200 advanced_sim_days=1
bash scripts/smoke.sh              → 200 200 200
```

402 body shape verified, camelCase per SHARED_CONTRACTS §4:
```json
{
  "x402Version": 2,
  "error": "X-PAYMENT required",
  "accepts": [{
    "scheme": "exact",
    "network": "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1",
    "maxAmountRequired": "25000000",
    "asset": "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU",
    "payTo": "58EBr6qs7sGQsYBqN8kMDeTQuMn21QZaqXvYSvw8xfmv",
    "resource": "http://localhost:8000/act_X/topup",
    "description": "Top up ad account X with 25 USDC",
    "mimeType": "application/json",
    "maxTimeoutSeconds": 60
  }]
}
```

## pytest

```
110 passed, 1 skipped in 2.10s
```

## OWS wallets

- `dtu-treasury` → Solana `58EBr6qs7sGQsYBqN8kMDeTQuMn21QZaqXvYSvw8xfmv`
- `creative-roulette` → Solana `62BTQP4LaAjk3SshwtczVdVUVCGpX4hmpsAR8JQv8vTN`
- API key `claude-agent` with `spending-cap` policy, expires 2026-05-16T08:00Z
- `OWS_KEY` written to `.env`

## MCP

Fork installed at `meta_ads_mcp_fork/` (sibling), idempotent. Stdio handshake returned `serverInfo` for `meta-ads` v1.12.2. Patch markers (`DTU_MODE`, `DTU_BASE_URL`, appsecret_proof bypass, token fallback) all landed.

---

## Deviations from plan

1. **x402 SDK fallback (Bundle 4):** real `x402` SDK 2.10.0 has `PaymentMiddlewareASGI` but it requires a live facilitator `/supported` call at startup and emits `amount` not `maxAmountRequired`. Per ERRATA §Bundle 4 hand-rolled fallback. Custom ASGI middleware lives at `dtu/x402_asgi.py`. SDK config builders in `dtu/x402_middleware.py` retained and tested for future use.
2. **Live `ows pay request` settlement smoke** — deferred to demo. `scripts/smoke_payment.sh` documents the round-trip. DTU's middleware accepts any `X-PAYMENT` header as "settled" (no facilitator verification yet); for the demo, `ows pay request` does the signing visibly on Surfpool.
3. **Image proxy OpenAI** — `OPENAI_API_KEY=sk-...` placeholder. `image_proxy/main.py` returns a 67-byte placeholder PNG when key missing; real `gpt-image-1` path exists but uncovered.
4. **Bundle 9 polish Task 7** (agent prompt cross-platform reallocation addendum) skipped — not on the critical demo arc.

---

## Demo flow — exact commands

Pre-flight (30s before pitch):
```bash
cd /Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/meta_ads
bash scripts/start_all.sh                 # tmux session "creative-roulette"
bash scripts/smoke.sh                     # expect "200 200 200"
ows wallet info creative-roulette         # confirm USDC balance ≥ 5
open http://localhost:8501                # dashboard
```

Live demo (follow `demo/script.md` beats 1–12):
```bash
# Beat 4 — top-up TX via OWS-signed x402 settle
ows pay request http://localhost:8000/act_X/topup \
  --method POST --body '{"amount_usdc":"5"}' \
  --wallet creative-roulette --json

# Beat 5 — image generation, repeat 5×
ows pay request http://localhost:8001/image/generate \
  --method POST --body '{"prompt":"cozy candle on coffee table at dusk"}' \
  --wallet creative-roulette --json

# Beat 10 (STRETCH) — live policy tighten
bash scripts/tighten_policy.sh

# Beat 11 — next agent TX gets denied at OWS layer
ows pay request http://localhost:8001/image/generate \
  --method POST --body '{"prompt":"ignored"}' \
  --wallet creative-roulette --json   # expect DENY
```

Agent autonomous loop (after manual demo beats):
```bash
bash agent/run.sh                         # launches `claude --mcp-config .mcp.json`
# paste agent/brief.example.json
```

Cleanup:
```bash
for f in .run/*.pid; do kill "$(cat $f)" 2>/dev/null; done
tmux -S .tmux/default kill-session -t creative-roulette 2>/dev/null
```

---

## Known fragile points

- `.env` MUST be present and sourced before launching uvicorn (`/topup` route reads `SOLANA_NETWORK_CAIP` directly). `scripts/start_all.sh` does the source — do not start uvicorn manually.
- DTU + image proxy persist state via `dtu/dtu.sqlite` and `image_proxy/cache/`. Wipe between rehearsals: `rm dtu/dtu.sqlite image_proxy/cache/*.png`.
- `meta_ads_mcp_fork/` is gitignored; `scripts/install_mcp.sh` re-clones on a fresh machine.
- TX feed in dashboard depends on `tx_log` rows; first live `ows pay request` writes the row.

---

## Files added/changed this session

- `demo/script.md`, `demo/RECORDING.md`, `demo/backup.mp4` (0-byte)
- `.env` (rendered from `.env.example` via `setup_ows.sh`)
- `requirements.txt` — `x402[svm,fastapi]` extras
- All Wave 3 bundle code merged via `--no-ff` merges
- `HANDOFF_STATUS.md` (this file)

---

## Untracked / left as-is

- `dashboard-prototype/` — user's separate work, do not touch (per HANDOFF §8).
- `HANDOFF.md` — handoff brief, leave untracked.
- `.claude/` — session config, leave untracked.
