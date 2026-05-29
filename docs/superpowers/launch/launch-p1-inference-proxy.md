# Launch — P1 inference_proxy

You are implementing **Phase P1** of the Creative Roulette hackathon project. **Parallel group A** — start only AFTER P0 is merged to `main`. Branch off latest `main`.

Repo root: `/Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/meta_ads` (default branch: `main`).

## Read first (in order)
1. `docs/superpowers/specs/2026-05-29-creative-roulette-cleaned-design.md` — master design (skim; §2 money flows, §4 surfaces).
2. `docs/superpowers/specs/2026-05-29-shared-contracts.md` — FROZEN interfaces. **P1 OWNS §2, reuses §1 (x402 wire).** Conform exactly.
3. `docs/superpowers/specs/2026-05-29-phase-p1-inference-proxy-spec.md` — this phase's spec.
4. `docs/superpowers/plans/2026-05-29-phase-p1-inference-proxy-plan.md` — the TDD plan. Execute task-by-task.

## Skills to use
- `superpowers:using-git-worktrees` — worktree on branch **`feat/p1-inference-proxy`** off latest `main` BEFORE coding.
- `superpowers:subagent-driven-development` — execute the plan task-by-task.
- `superpowers:test-driven-development` — honor red → green → commit.
- `superpowers:systematic-debugging` — root-cause failing tests before patching.
- `superpowers:requesting-code-review` — before merge.
- `superpowers:finishing-a-development-branch` — merge to `main` when green + reviewed.

## Rules + caveats
- Refactor `image_proxy/` → `inference_proxy/` on **:8001**; add `POST /v1/images/generate` x402-gated at $0.039 (39000 micro) reusing the **canonical `dtu/x402_asgi.py` wire pattern** (do not re-derive: PAYMENT-SIGNATURE + X-PAYMENT headers, `extra.feePayer`, `maxAmountRequired→amount` translation to facilitator, x402Version 2). Response shape per **§2** `{url, cache_hit, cost_usdc:0.039, prompt_sha256}`. Images only — no video, no text proxy.
- **Baseline caveat:** `tests/image_proxy/test_image_cache.py` is RED on `main` (middleware calls the real facilitator on a fake header). **Plan Task 4 fixes this** by monkeypatching `dtu.x402_asgi.httpx.AsyncClient` (no network) + a base64-JSON header. Tests must mock the facilitator — never hit the network.
- `INFERENCE_TREASURY` env falls back to `DTU_TREASURY` (only `DTU_TREASURY` exists in `.env` today).
- Update `scripts/start_all.sh` + `scripts/smoke.sh` for the rename. Stay in scope (inference_proxy + its tests + those two scripts).
- **Before merge:** rebase on latest `main` and re-run tests (other group-A phases may have merged; watch `scripts/start_all.sh`).

## Done when
Plan tasks checked, `pytest tests/inference_proxy` (or renamed path) + the fixed image cache tests green, review addressed, merged to `main`. Report summary.
