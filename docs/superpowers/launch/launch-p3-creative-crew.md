# Launch — P3 Creative Crew + Skills

You are implementing **Phase P3** of the Creative Roulette hackathon project. **Parallel group A** — start only AFTER P0 is merged to `main`. Branch off latest `main`.

Repo root: `/Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/meta_ads` (default branch: `main`).

## Read first (in order)
1. `docs/superpowers/specs/2026-05-29-creative-roulette-cleaned-design.md` — master design (focus §3.2 creative crew).
2. `docs/superpowers/specs/2026-05-29-shared-contracts.md` — FROZEN interfaces. **P3 OWNS §6, consumes §2 (inference_proxy).** Conform exactly.
3. `docs/superpowers/specs/2026-05-29-phase-p3-creative-crew-spec.md` — this phase's spec.
4. `docs/superpowers/plans/2026-05-29-phase-p3-creative-crew-plan.md` — the TDD plan. The **full content of the 3 skill files** (Strategist/Creator/Editor, packed from ad-craft videos) is embedded in the plan tasks. Execute task-by-task.

## Skills to use
- `superpowers:using-git-worktrees` — worktree on branch **`feat/p3-creative-crew`** off latest `main` BEFORE coding.
- `superpowers:subagent-driven-development` — execute the plan task-by-task.
- `superpowers:test-driven-development` — honor red → green → commit.
- `claude-api` — if you need current Claude Agent SDK / Anthropic SDK usage details while wiring `claude_agent_sdk`.
- `superpowers:systematic-debugging`, `superpowers:requesting-code-review`, `superpowers:finishing-a-development-branch`.

## Rules + caveats
- Build `creative_crew/` exposing the exact §6 entrypoint `generate_creative(brand, hook=None, derivative_of=None, fix_hint=None) -> Creative` via a Strategist → Creator → Editor pipeline of `claude_agent_sdk.query()` sub-agents, each loading its skill file (`creative_crew/skills/ads-{strategist,creator,editor}.md`).
- **`claude_agent_sdk` is NOT installed** — plan Task 1 adds + pins it in `requirements.txt`.
- Creator pays per image via the **pay MCP `curl` tool** against inference_proxy `/v1/images/generate`. Since real wiring is P5, **build against a stub** (monkeypatched `proxy.generate_image` / `agents._query_json`) so all tests are deterministic — never call the live LLM or network in tests.
- The regenerate loop lives in P5; P3 only ensures `generate_creative` accepts `fix_hint` and returns a valid `Creative` (with `approved`/`reject_reason`).
- Shared file you touch: `requirements.txt` — **rebase on latest `main` before merge** and re-run tests.

## Done when
Plan tasks checked, `pytest tests/creative_crew` green, the 3 skill files exist with full content, review addressed, merged to `main`. Report summary.
