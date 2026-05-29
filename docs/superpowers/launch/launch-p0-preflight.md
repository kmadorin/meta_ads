# Launch — P0 Pre-flight (DTU extensions)

You are implementing **Phase P0** of the Creative Roulette hackathon project. This is the **blocking first phase** — it runs alone, before any other phase. P1-P4 branch off `main` only after P0 is merged.

Repo root: `/Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/meta_ads` (default branch: `main`).

## Read first (in order)
1. `docs/superpowers/specs/2026-05-29-creative-roulette-cleaned-design.md` — master design (skim; focus §3.3 KPI signals).
2. `docs/superpowers/specs/2026-05-29-shared-contracts.md` — FROZEN interfaces. **P0 OWNS §3.** Conform exactly.
3. `docs/superpowers/specs/2026-05-29-phase-p0-preflight-spec.md` — this phase's spec.
4. `docs/superpowers/plans/2026-05-29-phase-p0-preflight-plan.md` — the TDD plan. Execute task-by-task.

## Skills to use
- `superpowers:using-git-worktrees` — create an isolated worktree on branch **`feat/p0-preflight`** off latest `main` BEFORE writing code.
- `superpowers:subagent-driven-development` — execute the plan task-by-task (fresh subagent per task, review between). (Or `superpowers:executing-plans` if you prefer inline batches.)
- `superpowers:test-driven-development` — plan is already TDD; honor red → green → commit per step.
- `superpowers:systematic-debugging` — if a test won't pass, root-cause before patching.
- `superpowers:requesting-code-review` — run BEFORE merging.
- `superpowers:finishing-a-development-branch` — merge to `main` when green + reviewed.

## Rules
- Conform to shared-contracts **§3** exactly (hook_rate/hold_rate fields, `destiny` column + enum, `POST /sim/destiny_schedule`, `GET /top_ad`). Do NOT change a contract; if you believe one is wrong, STOP and flag it.
- All changes are **additive** — existing routes, lifecycle FSM, `review_feedback`, `decision_log` stay unchanged. NULL-destiny ads keep original random behavior.
- Scope target: the **DTU-scoped pytest suite must be green** (`pytest tests/dtu -p no:randomly`). The `tests/image_proxy/test_image_cache.py` failures are OUT OF SCOPE (P1 fixes them) — do not touch image_proxy.

## Done when
All plan tasks checked, DTU tests green, code review addressed, branch merged to `main`. Then report: "P0 merged — group A (P1-P4) cleared to start."
