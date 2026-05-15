# Handoff to Claude Code — Finish Creative Roulette Wave 3 → Wave 5

A previous Codex session ran out of credits mid-Wave-3. Your job is to assess the current state, finish the incomplete bundle, merge cleanly, run integration smoke, then execute Wave 4 (agent wiring) and Wave 5 (demo rehearsal). The hackathon demo is today.

---

## 1. Project context

- **Project**: Creative Roulette — autonomous Meta-ads marketing agent. Brief + USDC budget → 5 sim-day creative-test loop end-to-end. Every TX on-chain on Solana devnet inside an OWS policy envelope.
- **Hackathon**: Money Agent Hackathon Round 3 (Startit, Belgrade). Build window today, 2026-05-15. Pitch = 5 min live + 5 min Q&A. Pass/fail gate = working on-chain Solana+USDC payment in the live demo.
- **Repo root**: `/Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/meta_ads/`
- **Companion repo**: `/Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/ows/` (local OWS source, already installed system-wide; `ows --help` works on PATH)
- **Sibling dir for Pipeboard fork**: `../meta_ads_mcp_fork/` (created by Bundle 6 install script when run)
- **Bundle 6 dir to ignore from review**: `dashboard-prototype/` is a separate user-managed visual prototype. Do not touch it. Do not commit changes to it. Treat as if it does not exist.

---

## 2. Read these files BEFORE doing anything

Conflict resolution priority: SHARED_CONTRACTS §11 wins over ERRATA wins over plan files wins over spec.

1. `docs/superpowers/specs/SHARED_CONTRACTS.md` — especially §11 canonical decisions
2. `docs/superpowers/specs/2026-05-15-creative-roulette-design.md` — §5 per-bundle scopes
3. `docs/superpowers/plans/ERRATA.md` — per-bundle patches
4. `docs/superpowers/plans/PLAN_TEMPLATE.md`
5. The four plan files still relevant to finishing the build:
   - `docs/superpowers/plans/2026-05-15-bundle-4-payment.md` (incomplete — main gap)
   - `docs/superpowers/plans/2026-05-15-bundle-6-mcp.md` (needs MCP stdio smoke verification)
   - `docs/superpowers/plans/2026-05-15-bundle-7-agent.md` (Wave 4 — not started)
   - `docs/superpowers/plans/2026-05-15-bundle-9-polish.md` (Tasks 3, 4, 7, 8 — Wave 5)

---

## 3. Current state (verified at handoff time)

### Main branch (merged Wave 1 + Wave 2)
Per `git log --oneline`:
- Bundle 1 scaffold ✅
- Bundle 5 OWS ✅
- Bundle 9a seed data (Tasks 1–2) ✅
- Bundle 2 DTU core ✅ (13 commits, merged as `c71d691`)
- Plus one mid-flight commit `3a04fe5 feat(dashboard): add prototype mockups` (the user's separate dashboard-prototype work — leave alone)

Wave 2 live smoke ran successfully (per Codex log): DTU on :8000 served `/sim/time`, `/act_smoke/campaigns`, etc. against the merged Bundle 2 code.

### Wave 3 worktrees (NOT yet merged)
Five branches with work, varying completeness:

| Worktree | Branch | Commits | State | Risk |
|---|---|---|---|---|
| `../meta_ads-b3` | feat/bundle-3-lifecycle | 12 | Likely complete (~710 insertions, full tests). No final report captured. | Low |
| `../meta_ads-b4` | feat/bundle-4-payment | **2** | **INCOMPLETE.** Only x402 middleware + settle_topup helper. Missing: `/topup` route registration into `register_routes()`, entire image proxy implementation, OpenAI integration with cache, smoke script. Untracked: `tests/dtu/test_topup_402.py`. No x402 SDK spike outcome captured. | **HIGH — payment is the pass/fail gate** |
| `../meta_ads-b6` | feat/bundle-6-mcp | 4 | Has patch file + install_mcp.sh + tests. Pipeboard MCP stdio smoke (`python -m meta_ads_mcp` handshake) never run. | Medium |
| `../meta_ads-b8` | feat/bundle-8-dashboard | 5 | Complete per Codex subagent. Live verification blocked because `dtu/dtu.sqlite` was absent in worktree. | Low |
| `../meta_ads-b9b` | feat/bundle-9b-stretch | 2 | Complete except Task 7 (system_prompt.md addendum — skipped because out of worktree scope). Task 5 used template+render pattern instead of materialized policy file. | Low |

### What never happened
- Combined Wave 3 integration smoke (multi-service curl test)
- Any of the Wave 3 merges to main
- Wave 4: Bundle 7 (agent prompt + decision policies + run.sh + .mcp.json + cold-run)
- Wave 5: Bundle 9 demo rehearsal + screencast (Tasks 3, 4, 8 of bundle-9-polish)
- `.env` file generation from `.env.example` (file is missing — `setup_ows.sh` is meant to populate it, may or may not have run on main)

---

## 4. Step-by-step path forward

You have probably ≤ 90 minutes of build budget left before pitch. Move fast.

### Step 0 — orient and verify (5 min)

Use Bash:

```bash
cd /Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/meta_ads
git status
git log --oneline -20
git worktree list
git branch -a
ls .env 2>/dev/null || echo ".env missing"
ls policies/ seed/ scripts/ dtu/ tests/
pytest -x 2>&1 | tail -20
```

If `.env` is missing, you'll need to run `bash scripts/setup_ows.sh` (Bundle 5) to populate it before any payment work. The script creates two OWS wallets (creative-roulette + dtu-treasury), registers the executable policy, issues an API key, and writes DTU_TREASURY + OWS_KEY into `.env`. It needs your interactive approval for OWS prompts.

### Step 1 — finish Bundle 4 payment (30 min, CRITICAL)

This is the pass/fail gate. Cannot skip.

Switch to the B4 worktree:
```bash
cd /Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/meta_ads-b4
git log --oneline main..HEAD
git status
```

Read the plan: `../meta_ads/docs/superpowers/plans/2026-05-15-bundle-4-payment.md`. Identify which tasks are done (2 commits = roughly Tasks 1 and 2). Resume from the next task.

**Mandatory first move — x402 SDK spike** (5 min, ERRATA §Bundle 4):
```bash
pip show x402 || pip install x402
python -c "import x402, pkgutil; print(sorted(m.name for m in pkgutil.iter_modules(x402.__path__)))"
python -c "from x402.http.middleware.fastapi import PaymentMiddlewareASGI; print('ok')" 2>&1 || \
  python -c "import x402.http.middleware.fastapi as m; print(dir(m))" 2>&1 || \
  python -c "import x402; print(dir(x402))"
```
Adjust imports in `dtu/x402_middleware.py` and any new middleware code based on the real module surface. Wire-format assertions (camelCase keys per SHARED_CONTRACTS §4: `maxAmountRequired`, `payTo`, `mimeType`, `maxTimeoutSeconds`) stay SDK-agnostic.

**Remaining Bundle 4 tasks to finish** (per plan, after Tasks 1-2):
- Register `topup.router` inside `dtu/main.py:register_routes()` — single-line edit only, do NOT rewrite the function. Per SHARED_CONTRACTS §11.4 the catchall must remain last.
- Wire `PaymentMiddlewareASGI` onto `/topup` route in `dtu/main.py`.
- Build `image_proxy/main.py` (port 8001): FastAPI app, x402-gated `POST /image/generate`, SHA256 prompt-hash cache at `image_proxy/cache/<hash>.png`, OpenAI `gpt-image-1` call, static mount `/img/<hash>.png`. Cache hits still settle x402.
- Add `scripts/smoke_payment.sh` documenting the `ows pay request` round-trip.
- The untracked `tests/dtu/test_topup_402.py` is half-written — finish or rewrite.
- Run plan's final acceptance section. Document any deferred items (live `ows pay request` smoke may need Surfpool running — if no Surfpool, document the fallback per plan).

If you cannot get `x402` SDK working in ≤ 20 min, use the fallback in the plan: hand-roll the 402 challenge response per SHARED_CONTRACTS §4 wire format (literal JSON dict, no SDK), and document that the live x402 settlement is "client-side via `ows pay request`" — DTU only emits the 402 challenge and accepts a subsequent settled request marked by an `X-PAYMENT` header.

Hard rule: do NOT skip the payment scorecard axis. A 402 response that returns valid wire shape + a 200 response after a settled retry IS the pass-fail demo. If actual on-chain settlement is brittle on the day, recording a successful `ows pay request` once and replaying the visible Surfpool TX sig is acceptable.

Commit each step. When the bundle's acceptance section passes (or fallback paths are documented), proceed.

### Step 2 — verify Bundle 6 MCP stdio smoke (10 min)

```bash
cd /Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/meta_ads-b6
git log --oneline main..HEAD
bash scripts/install_mcp.sh    # clones + patches + pip install -e
```

Confirm `../meta_ads_mcp_fork/` exists and the patch markers are present:
```bash
grep -n "DTU_MODE" ../meta_ads_mcp_fork/meta_ads_mcp/core/api.py
```

Bring DTU up on :8000 (must be on a branch with Bundle 2 + Bundle 4 merged — for the smoke, easiest is to temporarily merge into a scratch branch, OR run a Bundle 2-only DTU which is sufficient for the campaign-create smoke):

```bash
# from main (Wave 1+2 only) is fine for B6 smoke
cd /Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/meta_ads
.venv/bin/uvicorn dtu.main:app --port 8000 &
sleep 2
DTU_PID=$!

cd /Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/meta_ads-b6
META_TARGET=DTU DTU_BASE_URL=http://localhost:8000 DTU_TOKEN=dtu-dev \
  python -m meta_ads_mcp <<'EOF'
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"smoke","version":"1.0"}}}
EOF
# Expect handshake response with serverInfo

kill $DTU_PID
```

If the MCP stdio handshake responds with serverInfo, B6 is good. If not, debug the patch — most likely the appsecret_proof bypass or token default did not apply.

### Step 3 — merge Wave 3 in safe order (10 min)

Lowest-risk first. From `/Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/meta_ads`:

```bash
git checkout main

# B6 — new files only, no main.py touches
git merge --no-ff feat/bundle-6-mcp

# B9b — new files under dtu/stretch/ and policies/, no main.py touches if register_routes was already set up by Bundle 2 to import via try/except
git merge --no-ff feat/bundle-9b-stretch

# B8 — read-only on dtu/, new files under dashboard/
git merge --no-ff feat/bundle-8-dashboard

# B3 — touches dtu/main.py (lifecycle startup hook) and dtu/routes/updates.py (creative-change reset). HIGHER conflict risk.
git merge --no-ff feat/bundle-3-lifecycle

# B4 — touches dtu/main.py (middleware) and adds dtu/routes/topup.py registration
git merge --no-ff feat/bundle-4-payment
```

Resolve conflicts per SHARED_CONTRACTS §11.4: `register_routes()` is the single mounting site, catchall last. If both B3 and B4 mutated `dtu/main.py` independently, hand-merge so both startup hooks AND the middleware land. Run `pytest -x` after each merge — STOP if a merge breaks tests.

If a merge produces conflicts you cannot resolve in 5 min, cherry-pick just the new files from the branch (`git checkout <branch> -- path/to/new_file`) and re-apply main.py edits manually.

After all merges, remove worktrees:
```bash
for b in 3 4 6 8 9b; do
  git worktree remove ../meta_ads-b$b 2>/dev/null || true
done
```

### Step 4 — combined integration smoke (10 min)

From main:

```bash
pytest -x 2>&1 | tail -30
bash scripts/smoke.sh   # Bundle 1 smoke script
```

Live multi-service smoke:

```bash
.venv/bin/uvicorn dtu.main:app --port 8000 &
DTU_PID=$!
.venv/bin/uvicorn image_proxy.main:app --port 8001 &
IMG_PID=$!
sleep 2

curl -sf http://localhost:8000/sim/time | jq .
curl -sf -X POST -d '{"amount_usdc":"5"}' -H "Content-Type: application/json" \
  http://localhost:8000/act_smoke/topup -o /tmp/topup_402.json -w "%{http_code}\n"
# Expect HTTP 402, body has x402Version, accepts[0].network=solana:..., maxAmountRequired

curl -sf -X POST -d '{"prompt":"cozy candle on coffee table at dusk"}' \
  -H "Content-Type: application/json" \
  http://localhost:8001/image/generate -o /tmp/img_402.json -w "%{http_code}\n"
# Expect HTTP 402

curl -sf http://localhost:8000/stretch/youtube/health | jq .
curl -sf -X POST http://localhost:8000/sim/tick -d '{"sim_days":1}' -H "Content-Type: application/json" | jq .

kill $DTU_PID $IMG_PID
```

If `ows pay request` actually works in this environment (Surfpool running, treasury funded):
```bash
ows pay request http://localhost:8000/act_smoke/topup --method POST \
  --body '{"amount_usdc":"5"}' --wallet creative-roulette --json
# Expect 200 with new_balance_cents incremented and tx_signature populated
cat ~/.ows/ledgers/creative-roulette.jsonl | tail -3
```

### Step 5 — Wave 4: Bundle 7 agent (30 min)

Single bundle, serial. Plan: `docs/superpowers/plans/2026-05-15-bundle-7-agent.md`.

Files to create (all in `agent/` plus root config):
- `agent/system_prompt.md` — full system prompt with decision rules (KILL, SCALE, FATIGUE-ROTATE, REGENERATE-ON-REJECT, TOP-UP). Plan task 1 has the full prompt body inlined.
- `agent/brief.example.json` — already exists from Bundle 1 (ZenWick brief). Verify it matches spec §5 Bundle 1.
- `.mcp.json` — Claude Code MCP server config registering `meta-ads-mcp` stdio with `META_TARGET=DTU`, `DTU_BASE_URL=http://localhost:8000`, `DTU_TOKEN=dtu-dev`.
- `agent/run.sh` — sources `.env`, launches `claude --mcp-config .mcp.json` (verify the exact Claude Code flag with `claude --help | grep -i mcp`).

ERRATA constraints to apply:
- Phase 4 balance check uses `sqlite3 dtu/dtu.sqlite "SELECT balance_cents FROM account_balance WHERE account_id='act_X'"`, NOT a curl. See SHARED_CONTRACTS §11.10.
- REGENERATE-ON-REJECT works because Bundle 2's catchall accepts `creative_id`. Verify `AD_FIELDS` includes `creative_id` after the Wave 3 merges.
- SCALE rule via MCP `update_ad` — if MCP tool rejects adset IDs, fall back to `ows pay request` Bash + form POST.

After writing the prompt + config, run a cold-run smoke:
```bash
# DTU + image proxy still running from Step 4, or restart them
bash agent/run.sh   # launches Claude Code with MCP loaded, paste the brief
```

If you (Claude Code) cannot literally launch another Claude Code instance, dry-run instead: lint the system_prompt.md against required tokens (decision rule names, tool names, termination conditions), validate `.mcp.json` JSON shape, and `bash -n agent/run.sh` for syntax. Mark live agent smoke as deferred to the demo itself.

### Step 6 — Wave 5: demo prep (20 min)

Plan: `docs/superpowers/plans/2026-05-15-bundle-9-polish.md` Tasks 3, 4, 7 (stretch), 8.

- Task 3: `demo/script.md` — 90s beat sheet (already may exist; verify and polish).
- Task 4: `demo/RECORDING.md` — recording procedure. Skip actually recording the screencast unless you have a UI session. Print the procedure for the user.
- Task 7 STRETCH: agent prompt addendum for would_reallocate_to logging (cross-platform stub mention). Append to `agent/system_prompt.md` after Step 5 finishes.
- Task 8: final integration smoke from main with all services up. Same as Step 4.

Final commit:
```bash
git checkout main
git status
git add demo/ agent/
git commit -m "polish: demo script + recording procedure"
```

---

## 5. Workflow discipline — superpowers + subagents + worktrees (MANDATORY)

This project has been executed end-to-end using the superpowers workflow. **Continue the pattern.** Do NOT switch to ad-hoc edits from the main session.

### Required superpowers skills

Invoke these in order:

1. `superpowers:using-superpowers` — invoke at session start before any other action
2. `superpowers:using-git-worktrees` — for any remaining parallel work
3. `superpowers:executing-plans` — when finishing a single bundle inline (Bundle 4, Bundle 7)
4. `superpowers:subagent-driven-development` — when dispatching subagents for bundle work
5. `superpowers:dispatching-parallel-agents` — for fanning out parallel subagents
6. `superpowers:verification-before-completion` — before declaring any wave done

Even if a step seems obvious, invoke the skill to follow the discipline. The previous Codex session did this for Waves 1–2; you must continue it.

### Subagent strategy for what remains

Parallel-friendly:
- **Bundle 4 finish** — dispatch one subagent inside the `../meta_ads-b4` worktree to complete the remaining tasks. While it works, you (main session) run Step 2 (B6 MCP smoke) in foreground.
- **Bundle 7 agent** — once Wave 3 is merged, dispatch one subagent inside a fresh worktree `../meta_ads-b7` on branch `feat/bundle-7-agent`. Main session prepares Wave 5 demo materials in parallel.

Serial-only:
- Wave 3 merging — single owner, main branch, must be sequential.
- Combined integration smoke — single owner, runs after all merges.
- Final demo rehearsal — single owner.

### Worktrees in play

Five worktrees already exist from the Codex session:
- `../meta_ads-b3` (feat/bundle-3-lifecycle)
- `../meta_ads-b4` (feat/bundle-4-payment) — **resume work here**
- `../meta_ads-b6` (feat/bundle-6-mcp)
- `../meta_ads-b8` (feat/bundle-8-dashboard)
- `../meta_ads-b9b` (feat/bundle-9b-stretch)

Verify with `git worktree list`. Don't delete any until after merge. For Bundle 7, create a fresh worktree:
```bash
git worktree add ../meta_ads-b7 -b feat/bundle-7-agent main
```
(Create it AFTER Wave 3 is merged, so Bundle 7 sees the full DTU + payment + MCP surface.)

### Subagent dispatch prompt template

When you dispatch a subagent for Bundle 4 finish or Bundle 7, use this shape (parameterized):

```
You are the implementation agent for Bundle [N] of Creative Roulette.

Working directory: [absolute worktree path]

Read in this order:
  1. ../meta_ads/docs/superpowers/specs/SHARED_CONTRACTS.md (especially §11)
  2. ../meta_ads/docs/superpowers/plans/ERRATA.md (find Bundle [N] section)
  3. ../meta_ads/docs/superpowers/plans/2026-05-15-bundle-[N]-<slug>.md

For Bundle 4 specifically: check `git log main..HEAD --oneline` to see which
tasks are already done (2 commits = roughly Tasks 1-2). Resume from the next
task. Run the x402 SDK spike from ERRATA §Bundle 4 first — adjust imports
based on the real SDK surface.

Execute each remaining task in order using TDD:
  Step 1: write the failing test
  Step 2: run pytest, confirm FAIL
  Step 3: write the minimal implementation
  Step 4: run pytest, confirm PASS
  Step 5: git commit with the message from the plan

Hard rules:
- Stay inside your worktree. Do not touch other bundles or main.
- Apply ERRATA patches inline. ERRATA wins over plan text.
  SHARED_CONTRACTS §11 wins over both.
- Use superpowers:subagent-driven-development discipline.
- If a smoke fails and you cannot fix in one retry, stop and report blocker.
- Track progress via TaskCreate/TaskUpdate per task.

Return when done with:
  - List of commit hashes created in this worktree
  - Pytest pass/fail counts
  - Smoke results
  - Any blockers or deviations
  - Final acceptance check from the plan, item by item
```

### Other tools

- **Bash** — git, pytest, uvicorn, curl, ows CLI, file ops
- **Read / Edit / Write** — code changes
- **TaskCreate / TaskUpdate** — track per-bundle progress visible to user; create one task per remaining bundle + one per wave step
- **`ows` CLI** — already on PATH. Local OWS source at `../../ows` if you need to grep docs.

---

## 6. Time budget

Estimated total: **85 minutes** from start to pitch-ready.

| Step | Budget |
|---|---|
| 0. Orient + verify | 5 min |
| 1. Finish B4 payment | 30 min |
| 2. B6 MCP smoke | 10 min |
| 3. Merge Wave 3 + resolve conflicts | 10 min |
| 4. Combined integration smoke | 10 min |
| 5. Wave 4 Bundle 7 agent | 15 min (cold-run dry, skip live launch) |
| 6. Wave 5 demo prep | 5 min |

If wall-clock is more pressed, **cut in this order**:
1. Wave 5 demo recording (manual procedure printed instead)
2. Bundle 7 derivative-gen + fatigue-rotation rules (keep KILL + SCALE + TOP-UP only)
3. B6 MCP stdio smoke (commit the patch + install script; defer live verification to demo)
4. Image proxy live OpenAI integration (use seed images as fallback per Bundle 4 plan fallback section)
5. B3 advanced lifecycle (just need ACTIVE → STEADY for demo, can degrade FATIGUING transition)

NEVER cut: Bundle 4 `/topup` x402 challenge endpoint. That IS the pass/fail gate.

---

## 7. Reporting requirements

When finished or out of time, write a status summary to `r3/meta_ads/HANDOFF_STATUS.md` with:
- Bundles fully done vs partial vs blocked
- pytest pass/fail count on main
- Live smoke results (each curl + response code)
- `ows pay request` smoke result if attempted
- Any deviations from plan / ERRATA / SHARED_CONTRACTS
- Verdict: DEMO-READY or BLOCKED with reasons
- For DEMO-READY: the exact commands the user should run during the live pitch (90-second demo flow)

---

## 8. Hard constraints

- **Do not touch `dashboard-prototype/`**. User-managed separate work. Leave any uncommitted changes there as-is. Do not git-add anything in that directory.
- **Do not modify spec files** (`docs/superpowers/specs/`) **or plan files** (`docs/superpowers/plans/`). They are frozen contracts. ERRATA wins over plan text, SHARED_CONTRACTS §11 wins over both.
- **Disqualifier awareness**: hackathon rules forbid pre-built code. Today IS the build day so all code you write now is in scope. Do not regenerate or reference any pre-event code artifacts.
- **No new external API keys**. Use whatever is in `.env` / shell env. If a real API call needs a key that is missing, mock it and document the deferral.
- **Conventional commit messages**, no emojis unless the user has them in prior commits.
- **No Co-Authored-By trailers** unless following established repo convention (check `git log` first).

---

## 9. Start sequence

1. Invoke `superpowers:using-superpowers` immediately.
2. Read all five files in section 2.
3. Invoke `superpowers:using-git-worktrees` and run the section 4 Step 0 verification commands.
4. Create TaskCreate entries for each remaining step (Bundle 4 finish, B6 smoke, Wave 3 merges, integration smoke, Bundle 7, Wave 5).
5. Invoke `superpowers:dispatching-parallel-agents` to dispatch a Bundle-4-finish subagent inside `../meta_ads-b4`. Use the template from §5. While it runs, you (main session) execute Step 2 (B6 MCP smoke) in foreground.
6. When Bundle 4 subagent returns, run Step 3 (Wave 3 merges) serially.
7. Run Step 4 (combined integration smoke) and invoke `superpowers:verification-before-completion`.
8. Create worktree `../meta_ads-b7` and dispatch a Bundle 7 subagent there using the same template. While it runs, you do Wave 5 prep (Step 6) in foreground.
9. Merge feat/bundle-7-agent into main. Run final smoke. Invoke `superpowers:verification-before-completion` again.
10. Write `HANDOFF_STATUS.md` with verdict.

Move with intent. Hackathon clock is unforgiving. The previous Codex session delivered Waves 1–2 + most of Wave 3 — your job is the final 15% that turns plans into a demo-ready build. **Continue the superpowers + subagents + worktrees pattern. Do not break the discipline now.**
