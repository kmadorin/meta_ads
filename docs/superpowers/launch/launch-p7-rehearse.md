# Launch — P7 Rehearse + Live Config

Final prep, after **P6 is merged**. No worktree needed (work on `main`, or a short-lived `chore/p7-rehearse` branch for any fixes). Goal: a reliable end-to-end demo.

Repo root: `/Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/meta_ads`.

## Read first
1. `docs/superpowers/specs/2026-05-29-creative-roulette-cleaned-design.md` — §6 demo arc + autonomy proofs + backup plan.
2. `docs/superpowers/launch/00-sequence-guide.md` — the live-config checklist.

## 1. Fill devnet config (`.env`)
- `SHOPIFY_OWNER_WALLET` ← `shopify_owner` pubkey from `~/.config/pay/accounts.yml` (devnet block).
- `DTU_ACCOUNT_ID` ← your Meta `act_##########` (else default `act_1029384756`).
- `INFERENCE_TREASURY` ← treasury whose USDC ATA exists on devnet (else falls back to `DTU_TREASURY`).
- Confirm `~/.config/pay/accounts.yml` has a `devnet:` block mirroring `shopify_owner`.
- Pre-fund `shopify_owner` with ≥ $5 USDC + ≥ 0.05 SOL on devnet.

## 2. Bring up the stack
- `bash scripts/start_all.sh` — DTU (:8000 + /manager), inference_proxy (:8001), shopify_dtu (:8002), cockpit (:8501).
- `bash scripts/smoke.sh` — expect all health checks green.
- `pay --debugger --account shopify_owner curl http://127.0.0.1:8000/` — confirm PDB UI at `:1402`.

## 3. Three-tab dry run (use the `run` / `browse` skills to drive + screenshot)
- Tab 1 storefront `:8002` · Tab 2 Ads Manager `:8000/manager` · Tab 3 cockpit `:8501`.
- Launch the agent loop (`agent_sdk/`), watch: creatives generate (wallet drops on x402 image settles) → ads ship + topup → lifecycle plays (one Meta reject → regen; loser → kill; winner → scale) → buy honey via Solflare/QR (wallet rises) → agent attributes + scales → profit card + surplus return.

## 4. Verify the 5 autonomy proofs (§6)
live reasoning · wallet drops/rises · two reject sources → regen · real purchase → reaction · volume + kill/scale.

## 5. Record backup
- Do **3 full runs** minimum. Record one clean run to `demo/backup.mp4`.
- Wipe state between rehearsals (DTU sqlite + inference_proxy cache + shopify_dtu sqlite).
- Confirm backup-plan fallbacks: confederate wallet for the live purchase; Surfpool local validator if RPC flakes; `agent/run.sh` Claude Code fallback if the SDK loop hangs.

## Done when
3 clean runs, backup recorded, all 5 proofs fire on stage, fallbacks rehearsed.
