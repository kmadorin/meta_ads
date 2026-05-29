# Launch — P2 Shopify DTU + Storefront + Checkout

You are implementing **Phase P2** of the Creative Roulette hackathon project. **Parallel group A** — start only AFTER P0 is merged to `main`. Branch off latest `main`. This is the **largest phase** (backend + storefront UI + checkout + MCP).

Repo root: `/Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/meta_ads` (default branch: `main`).

## Read first (in order)
1. `docs/superpowers/specs/2026-05-29-creative-roulette-cleaned-design.md` — master design (focus §4.1 storefront).
2. `docs/superpowers/specs/2026-05-29-shared-contracts.md` — FROZEN interfaces. **P2 OWNS §5.** Conform exactly. (Checkout is NOT x402-gated — customer pays via Solflare/QR.)
3. `docs/superpowers/specs/2026-05-29-phase-p2-shopify-storefront-spec.md` — this phase's spec.
4. `docs/superpowers/plans/2026-05-29-phase-p2-shopify-storefront-plan.md` — the TDD plan (Apitherapy catalog, Dawn UI tells, all endpoints embedded). Execute task-by-task.

## Skills to use
- `superpowers:using-git-worktrees` — worktree on branch **`feat/p2-shopify-storefront`** off latest `main` BEFORE coding.
- `superpowers:subagent-driven-development` — execute the plan task-by-task.
- `superpowers:test-driven-development` — honor red → green → commit.
- `document-skills:frontend-design` — for the storefront HTML/CSS (Dawn-theme look, Apitherapy amber-on-cream). Use when building the UI tasks.
- `superpowers:systematic-debugging`, `superpowers:requesting-code-review`, `superpowers:finishing-a-development-branch`.

## Rules + caveats
- New service `shopify_dtu/` on **:8002** mirroring `dtu/` conventions; storefront UI (server-rendered HTML + vanilla JS); `shopify_mcp/` with the **6 tools** from §5; register it in `.mcp.json`.
- Checkout returns BOTH paths: Solflare browser (`window.solflare` sign → `/submit_tx`) AND Solana Pay QR (`solana:` URI). Mock the Solana RPC in tests.
- **Config caveat:** P2 adds `SHOPIFY_OWNER_WALLET` to `.env`/`.env.example`. The real devnet pubkey comes from `~/.config/pay/accounts.yml` (`shopify_owner`); a `REPLACE_WITH_...` placeholder is fine for build/tests — flag it for the human to fill before the live run.
- Real catalog seed (exact SKUs/prices) is in the plan. Live demo SKU = Linden Honey 500g at $3.00 USDC.
- Shared files you touch: `.mcp.json`, `requirements.txt`, `scripts/start_all.sh` — **rebase on latest `main` before merge** (P1/P3 may have edited these) and re-run tests.

## Done when
Plan tasks checked, `pytest tests/shopify_dtu` green, MCP `tools/list` returns 6 tools, storefront serves 200, review addressed, merged to `main`. Report summary.
