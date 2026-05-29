# Launch — P4 Meta Ads Manager UI (mimic)

You are implementing **Phase P4** of the Creative Roulette hackathon project. **Parallel group A** — start only AFTER P0 is merged to `main`. Branch off latest `main`.

Repo root: `/Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/meta_ads` (default branch: `main`).

## Read first (in order)
1. `docs/superpowers/specs/2026-05-29-creative-roulette-cleaned-design.md` — master design (focus §4.2 Ads Manager mimic).
2. `docs/superpowers/specs/2026-05-29-shared-contracts.md` — FROZEN interfaces. **P4 reads §3 DTU data, serves at :8000/manager (§0).** Read-only.
3. `docs/superpowers/specs/2026-05-29-phase-p4-ads-manager-ui-spec.md` — this phase's spec.
4. `docs/superpowers/plans/2026-05-29-phase-p4-ads-manager-ui-plan.md` — the TDD plan (exact markup/CSS/JS, Meta palette + labels embedded). Execute task-by-task.

## Skills to use
- `superpowers:using-git-worktrees` — worktree on branch **`feat/p4-ads-manager-ui`** off latest `main` BEFORE coding.
- `superpowers:subagent-driven-development` — execute the plan task-by-task.
- `document-skills:frontend-design` — for the Ads-Manager-styled HTML/CSS (recognizably Meta, not pixel-perfect).
- `superpowers:test-driven-development`, `superpowers:systematic-debugging`, `superpowers:requesting-code-review`, `superpowers:finishing-a-development-branch`.

## Rules + caveats
- Read-only view at **`:8000/manager`** (new `dtu/routes/manager.py` + static JS), polling DTU JSON ~1.5s. **No schema changes.**
- Nail the highest-signal trio: account selector `Apitherapy (act_##########)`, the `Campaigns | Ad sets | Ads` tabs (blue underline), the Delivery column status dots (🟢 Active/Learning, 🔴 Rejected, ⚪ Off). Plus metric columns (Results · Reach · Impressions · Cost per result · Amount spent · Purchase ROAS) and the Facebook-feed ad preview card. Exact hex/labels are in the plan.
- `act_` id resolves via `DTU_ACCOUNT_ID` → most-common `account_id` → fallback `act_1029384756`. `hook_rate`/`hold_rate` come from P0 (merged) — default 0.0 if absent.
- Shared file you touch: `dtu/main.py` (mount the route). Stay in scope (manager route + static + its test).
- **Before merge:** rebase on latest `main`, re-run tests.

## Done when
Plan tasks checked, `pytest tests/dtu/test_manager_ui.py` green, `curl :8000/manager` returns 200 with the trio present, review addressed, merged to `main`. Report summary.
