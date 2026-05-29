# Launch — P6 Agent Cockpit (dashboard)

You are implementing **Phase P6** of the Creative Roulette hackathon project. **Sequential** — start only AFTER **P5 is merged** to `main`. Branch off latest `main`.

Repo root: `/Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/meta_ads` (default branch: `main`).

## Read first (in order)
1. `docs/superpowers/specs/2026-05-29-creative-roulette-cleaned-design.md` — master design (§4.3 cockpit).
2. `docs/superpowers/specs/2026-05-29-shared-contracts.md` — FROZEN interfaces. **P6 consumes §4 event schema; serves SSE `/api/timeline` on :8501.**
3. `docs/superpowers/specs/2026-05-29-phase-p6-cockpit-spec.md` — this phase's spec.
4. `docs/superpowers/plans/2026-05-29-phase-p6-cockpit-plan.md` — the TDD plan. Execute task-by-task.

## Skills to use
- `superpowers:using-git-worktrees` — worktree on branch **`feat/p6-cockpit`** off latest `main` BEFORE coding.
- `superpowers:subagent-driven-development` — execute the plan task-by-task.
- `document-skills:frontend-design` — for wiring the prototype Monitor screen (reuse its palette/classes).
- `superpowers:test-driven-development`, `superpowers:systematic-debugging`, `superpowers:requesting-code-review`, `superpowers:finishing-a-development-branch`.

## Rules + caveats
- Build `cockpit/` FastAPI on **:8501** serving the resurrected `dashboard-prototype/index.html` Monitor screen wired to live data, plus `GET/POST /api/timeline` (SSE), `GET /api/wallet`, `/healthz`.
- Wire panels by DOM id: wallet (balance + spend-by-category + revenue), crew status, current-thought ticker (type-on), ad grid with KILL/SCALE/REGEN/ROTATE badges, profit card (on `run_complete`/`surplus_returned`), Payment Debugger link (`:1402`). **The prototype Monitor has no element ids today — the plan adds them.**
- Wallet balance: `pay` CLI has no `balance` subcommand — parse `pay --account <acct> account list` output (per plan).
- Revenue is **SSE-driven** (`order_seen` events) — no hard dependency on Shopify DTU being up.
- Retire the old Streamlit `dashboard/` launch in `scripts/start_all.sh`; launch `uvicorn cockpit.main:app` instead.
- Tests: POST a §4 event → assert it reaches an open `text/event-stream`; mock the wallet read.

## Done when
Plan tasks checked, `pytest tests/cockpit` green, page loads 200 with the wired panel ids, review addressed, merged to `main`. Report summary.
