# Launch — Demo Readiness / Dress Rehearsal + Fixes

The full build (P0–P7) is up and the dry-run loop works. This pass takes it from "plumbing works (mocked)" to "clean keeper recording": a **real end-to-end run** (real Claude calls via OAuth + real ad images + real x402 settles + a real on-chain purchase), fixing anything that breaks.

Repo root: `/Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/meta_ads` (default branch `main`).

## Read first
- `docs/superpowers/specs/2026-05-29-creative-roulette-cleaned-design.md` — §6 demo arc, autonomy proofs, backup plan.
- `docs/superpowers/launch/launch-p7-rehearse.md` — the stack bring-up + config checklist.
- `agent_sdk/model_client.py`, `agent_sdk/run.py`, `agent_sdk/loop.py` — how the agent authenticates + runs.

## Skills to use
- `superpowers:systematic-debugging` / `/investigate` — for ANY break; root-cause before patching. Iron law: no fix without root cause.
- `/verify` — confirm each fix actually works in the running app.
- `/browse` (gstack) — open the 3 tabs, screenshot each surface, watch the loop, capture bug evidence.
- `/careful` — you're touching a working demo; warn before anything destructive (state wipes, etc.).
- Keep all fixes minimal and on a branch (`chore/demo-readiness`); commit per fix.

## Tasks

### 1. Confirm OAuth for real Claude calls
```bash
set -a; source .env; set +a; unset ANTHROPIC_API_KEY
.venv/bin/python -c "import asyncio; from agent_sdk.model_client import reason; print(asyncio.run(reason('be terse','reply READY')))"
```
Must print text. If it errors: run `claude setup-token`, export `CLAUDE_CODE_OAUTH_TOKEN`, keep `ANTHROPIC_API_KEY` unset; or set `AGENT_MODEL_MODE=subprocess` (the `claude -p` fallback). Document what worked.

### 2. Real ad creatives (not placeholder PNGs)
- Set `OPENROUTER_API_KEY` (Gemini `google/gemini-2.5-flash-image`, ~$0.039/img) or `OPENAI_API_KEY` in `.env`.
- Smoke inference_proxy returns a real image (not the 67-byte placeholder):
```bash
curl -s -o /tmp/ad.png -w "%{http_code} %{size_download}\n" \
  -X POST http://localhost:8001/v1/images/generate \
  -H 'PAYMENT-SIGNATURE: <use pay or a test settle>' \
  -d '{"prompt":"warm honey jar on rustic wood, soft daylight, UGC style","size":"1024x1024"}'
```
Size ≫ 67 bytes = real image. If no key available: pre-generate 4–6 honey-ad images and wire them as the creative fallback so the UIs don't show grey boxes. Wipe `inference_proxy` cache after switching keys.

### 3. Bring up the full stack + Pay Debugger
```bash
bash scripts/start_all.sh && bash scripts/smoke.sh   # expect all 200
pay --debugger --account shopify_owner curl http://127.0.0.1:8000/   # PDB UI at :1402
```

### 4. One full REAL run, watched on all tabs
```bash
set -a; source .env; set +a; unset ANTHROPIC_API_KEY
.venv/bin/python -m agent_sdk.run
```
Open + screenshot via `/browse`: `:8002` storefront · `:8000/manager` Ads Manager · `:8501` cockpit · `:1402` debugger. Confirm the §6 beats fire: creatives generate (wallet drops on image settles) → ship + topup → one Meta-reject → regen → kill loser → scale winner → profit/surplus card. Fix anything that stalls (systematic-debugging).

### 5. Rehearse the live purchase (the "earns money" climax)
From a SECOND wallet (confederate/phone), buy Linden Honey 500g ($3 USDC) on the storefront via BOTH paths once: Solflare browser sign AND Solana Pay QR. Confirm: real devnet tx → owner wallet balance **rises** → agent's next poll attributes the order to the top ad and scales it. This is the riskiest live beat — make it reliable. Verify the reference-pubkey poll + `/submit_tx` path both confirm.

### 6. Repeatability + backup
- Find the state-wipe (DTU sqlite + inference_proxy cache + shopify_dtu sqlite); wipe between takes.
- Do the full run **3×** clean.
- Record one clean run to `demo/backup.mp4`.
- Confirm fallbacks: confederate wallet for the purchase; Surfpool local validator if devnet RPC flakes; `AGENT_MODEL_MODE=subprocess` if native SDK hangs.

## Done when
OAuth confirmed on a real run, real creatives render, a real purchase lifts the wallet and the agent reacts, 3 clean full runs, backup recorded, fallbacks rehearsed. Report a go/no-go with screenshots.
