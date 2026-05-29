# Launch — P5 Outer Agent Loop (Claude Agent SDK)

You are implementing **Phase P5** of the Creative Roulette hackathon project. **Sequential** — start only AFTER **P1, P2, and P3 are merged** to `main`. Branch off latest `main`. (P4 not required — it's a read-only UI.)

Repo root: `/Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/meta_ads` (default branch: `main`).

## Read first (in order)
1. `docs/superpowers/specs/2026-05-29-creative-roulette-cleaned-design.md` — master design (§3.1 outer loop, §3.3 KPI signals, §6 demo).
2. `docs/superpowers/specs/2026-05-29-shared-contracts.md` — FROZEN interfaces. **P5 OWNS §4 events; consumes §2 inference_proxy, §3 DTU, §5 shopify, §6 creative_crew.**
3. `docs/superpowers/specs/2026-05-29-phase-p5-outer-loop-spec.md` — this phase's spec.
4. `docs/superpowers/plans/2026-05-29-phase-p5-outer-loop-plan.md` — the TDD plan. Task 1 = SDK OAuth probe. Execute task-by-task.

## Skills to use
- `superpowers:using-git-worktrees` — worktree on branch **`feat/p5-outer-loop`** off latest `main` BEFORE coding.
- `superpowers:subagent-driven-development` — execute the plan task-by-task.
- `claude-api` — for current Claude Agent SDK `query()` / `ClaudeAgentOptions` / `create_sdk_mcp_server` usage (and the OAuth probe).
- `superpowers:test-driven-development`, `superpowers:systematic-debugging`, `superpowers:requesting-code-review`, `superpowers:finishing-a-development-branch`.

## Rules + caveats
- Build `agent_sdk/` outer loop, sim-clock driven, integrating creative_crew + meta-ads/shopify/pay MCPs. **All paid HTTP via pay MCP `curl`.**
- **Task 1 = SDK OAuth probe**: test whether `claude_agent_sdk` honors Claude Code OAuth (run `env -u ANTHROPIC_API_KEY ...`); if not, fall back to a `claude -p` subprocess client in `model_client.py`. Document the branch taken.
- Keep `apply_policy(ad, insights, orders) -> Decision` **pure (no I/O)** — it is the key unit-tested piece. Thresholds (concrete) are in the plan: KILL on low hook_rate/hold_rate after 2 LEARNING days; SCALE on ROAS>2.0 + hold_rate≥0.30 + STEADY; ROTATE on FATIGUING; REGEN on REJECTED.
- `emit_action(...)` writes all THREE sinks per §4: dashboard SSE (`/api/timeline`, served by P6 — POST events to it, tolerate it being down), DTU `POST /decision` (reasoning must be non-empty), stdout plain-English line.
- The full-run integration test mocks all MCPs + creative_crew and must emit each decision type + `surplus_returned`.
- During wiring, confirm the live DTU create-routes used by `create_ad_full` and the `wallet_balance` read against `dtu/routes/` + the pay account.

## Done when
Plan tasks checked, `pytest tests/agent_sdk` green (full mocked 5-sim-day run passes), review addressed, merged to `main`. Report summary.
