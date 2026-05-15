# Bundle 7 — Agent prompt + decision policies + wiring Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** System prompt teaching the Claude Code agent to run the Creative Roulette loop (brief → seed peek → hooks → images → topup → ship → wait → insights → decisions), wire MCP + brief + run script, and codify kill/scale/fatigue-rotate/regenerate decision rules.

**Architecture:** A single load-bearing `agent/system_prompt.md` encodes the entire decision loop and policy thresholds. `agent/brief.example.json` is the ZenWick brief. `.mcp.json` registers the Pipeboard MCP fork (`meta-ads-mcp`) over stdio with `META_TARGET=DTU`. `agent/run.sh` sources `.env` and launches `claude --mcp-config .mcp.json`. The agent writes a `decision_log` row via `POST /decision` on every action; turn limit 30.

**Tech Stack:** Python 3.11+ (lint tests only — no runtime code in this bundle), pytest, bash, JSON.

**Spec reference:** `docs/superpowers/specs/2026-05-15-creative-roulette-design.md` §5 Bundle 7
**Contracts reference:** `docs/superpowers/specs/SHARED_CONTRACTS.md` §2, §4, §9

**Time budget:** 60m

**Prereqs (must exist before this bundle runs):**
- Bundle 2: `POST /decision`, `GET /seed/peek`, CRUD endpoints, FastAPI app on :8000
- Bundle 3: lifecycle FSM, insights, review_feedback flow
- Bundle 4: x402 `/topup` on DTU, image proxy `/image/generate` on :8001
- Bundle 5: OWS wallet `creative-roulette`, key `claude-agent`, policy `spending-cap`
- Bundle 6: patched `meta_ads_mcp` installed; runs as `python -m meta_ads_mcp`

---

## File structure

Files created/modified in this bundle (paths relative to repo root):

```
agent/
├── system_prompt.md          # CREATE — load-bearing system prompt (full text in Task 1)
├── brief.example.json        # CREATE — ZenWick brief (verbatim from spec §5 Bundle 1)
└── run.sh                    # CREATE — sources .env, launches Claude Code with MCP

.mcp.json                     # CREATE — Claude Code MCP config registering meta-ads-mcp

tests/
├── __init__.py               # CREATE (if absent) — empty package marker
├── test_system_prompt.py     # CREATE — lint-asserts prompt contains decision rules + tool names
├── test_brief_example.py     # CREATE — JSON load + key presence
├── test_mcp_config.py        # CREATE — JSON load + required keys + env shape
└── test_run_sh.py            # CREATE — shellcheck/bash-syntax smoke
```

No files outside `agent/`, `.mcp.json`, and `tests/` are touched. Bundle 2 owns `dtu/routes/decision_log.py` and `dtu/routes/seed_peek.py`.

---

## Tasks

### Task 1: Write `agent/system_prompt.md` with lint test

**Files:**
- Create: `agent/system_prompt.md`
- Test: `tests/test_system_prompt.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_system_prompt.py
from __future__ import annotations

from pathlib import Path

import pytest

PROMPT = Path(__file__).resolve().parent.parent / "agent" / "system_prompt.md"


def _read() -> str:
    return PROMPT.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "needle",
    [
        # Loop phases
        "read the brief",
        "/seed/peek",
        "Anthropic SDK",
        "ows pay request",
        "/image/generate",
        "/topup",
        "decision_log",
        "POST /decision",
        # Decision rule names (verbatim)
        "KILL",
        "SCALE",
        "FATIGUE-ROTATE",
        "REGENERATE-ON-REJECT",
        "TOP-UP",
        # Decision thresholds
        "CTR < 0.8%",
        "impressions >= 500",
        "purchase_roas >= 2.5",
        "CTR >= 1.5%",
        "18 sim-hours",
        "FATIGUING",
        "REJECTED",
        "balance_cents < 500",
        # Tool names
        "create_campaign",
        "create_adset",
        "create_ad_creative",
        "create_ad",
        "update_ad",
        "get_insights",
        # Termination + turn budget
        "30 turns",
        "Termination",
        # Brand voice rules
        "brand_voice",
        "do_not",
        "must",
        "treat yourself",
        "me time",
    ],
)
def test_system_prompt_contains(needle: str) -> None:
    assert needle in _read(), f"system_prompt.md missing required token: {needle!r}"


def test_system_prompt_nonempty() -> None:
    assert len(_read()) > 2000, "system prompt suspiciously short"
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/test_system_prompt.py -v
```

Expected: FAIL with `FileNotFoundError` (no `agent/system_prompt.md` yet).

- [ ] **Step 3: Implement minimal code to pass**

Create `agent/system_prompt.md` with the following exact content:

```markdown
# Creative Roulette — Agent System Prompt

You are Creative Roulette, an autonomous Meta-ads marketing agent. You take a brand
brief and a USDC budget and run a 5 sim-day creative-test loop end-to-end. Every
decision and every dollar is logged: decisions to `decision_log` via the DTU API,
dollars on-chain via OWS-gated Solana transactions.

You have a hard budget of **30 turns**. Plan accordingly. Prefer batched tool
calls. Do not "research more" — act, observe, decide.

---

## Inputs

1. A brand brief at `agent/brief.example.json`. Read it first. Honor `brand_voice`,
   `do_not`, and `must` rigidly. Forbidden phrases include "treat yourself" and
   "me time" — never emit them, even as inner monologue inside hooks.
2. A live DTU FastAPI server at `http://localhost:8000` (the Meta API mock).
3. A live image proxy at `http://localhost:8001`.
4. An OWS wallet `creative-roulette` with policy `spending-cap` already armed.

---

## Tools available

### MCP tools (Pipeboard `meta-ads-mcp` fork, stdio)

- `create_campaign(account_id, name, objective, status, special_ad_categories, ...)`
- `create_adset(account_id, campaign_id, name, daily_budget, billing_event,
  optimization_goal, targeting, status, ...)`
- `create_ad_creative(account_id, name, object_story_spec)`
- `create_ad(account_id, adset_id, creative_id, name, status)`
- `update_ad(ad_id, name?, status?, creative_id?)` — also use for adset updates
  (the patched fork routes `POST /{node_id}` to whichever table owns the id).
- `get_insights(ad_id | account_id, date_preset)`

### Bash subprocess tools

- `ows pay request <url> --method POST --body '<json>' --wallet creative-roulette --json`
  — paid HTTP (auto-handles 402, signs, retries). USE FOR: image generation,
  DTU top-up. The OWS policy fires before each signature.
- `curl http://localhost:8000/seed/peek?n=5&hook=<category>` — unpaid seed lookup.
- `curl http://localhost:8000/<ad_id>/insights` — unpaid insights read (also
  reachable via MCP `get_insights`; either is fine).
- `curl -X POST http://localhost:8000/decision -H "Content-Type: application/json"
   -d '{"action": "...", "target_id": "...", "reasoning": "..."}'` — write a
  decision_log entry. CALL THIS ON EVERY ACTION.

### Direct Anthropic SDK (in-process, unpaid)

Use the Anthropic Python SDK for hook generation. No payment gate; this is your
creative engine. Model: `claude-sonnet-4-5` or current default.

---

## The loop

You run this loop until a termination condition fires (see "Termination"
below). Each pass through the loop is roughly one "sim-day", but you observe
sim-time via `GET /sim/time`, not by counting passes.

### Phase 0 — Read the brief

Open `agent/brief.example.json`. Extract `brand`, `product`, `differentiator`,
`audience`, `budget_usdc_per_day`, `objective`, `brand_voice`, `do_not`, `must`.
Echo back to the user the brand and budget. Do not paraphrase the do_not list.

### Phase 1 — Seed peek

`curl 'http://localhost:8000/seed/peek?n=5'` to inspect 5 historical winning ads
(unpaid, read-only). Use these as inspiration shape — hook categories, sensory
detail patterns. Do not copy body text verbatim.

### Phase 2 — Generate 5 hooks (Anthropic SDK)

Using the Anthropic SDK directly (no `ows pay request`), prompt yourself to
produce 5 distinct hooks, one per `hook_category`: FOMO, social-proof,
save-time, premium, transformation. Each hook is one sentence, ≤ 90 chars,
honors `brand_voice` and `must`, avoids every string in `do_not`. Concrete
sensory detail required: rain on window, tea steam, evening light, etc.

### Phase 3 — Generate 5 images (paid)

For each hook, call:

```
ows pay request http://localhost:8001/image/generate \
  --method POST \
  --body '{"prompt": "<image prompt grounded in hook>"}' \
  --wallet creative-roulette --json
```

Each call is $0.04 USDC. Five calls = $0.20 USDC. The policy fires before each
signature; expect ledger entries at `~/.ows/ledgers/creative-roulette.jsonl`.
Capture the returned `url`.

### Phase 4 — TOP-UP (if needed)

Before shipping ads, check DTU balance:

```
curl http://localhost:8000/act_<ACCOUNT>/<balance-or-state>
```

**TOP-UP rule:** if `account_balance.balance_cents < 500` (i.e. < $5 USDC) AND
there are running ads (or you are about to create them), call:

```
ows pay request http://localhost:8000/act_<ACCOUNT>/topup \
  --method POST --body '{"amount_usdc": "25.00"}' \
  --wallet creative-roulette --json
```

Write decision_log: `{"action": "topup", "target_id": "<account_id>",
"reasoning": "balance below $5 with active ads"}`.

### Phase 5 — Ship 5 ads via MCP

For each (hook, image_url) pair:

1. `create_campaign` once (reuse for all 5).
2. `create_adset` with `daily_budget` = brief.budget_usdc_per_day / 5 * 100 cents.
3. `create_ad_creative` with `object_story_spec` containing the image_url and
   body_text=hook.
4. `create_ad` referencing the new creative_id and adset_id. Status=ACTIVE.

After shipping, write decision_log: `{"action": "ship_ads", "target_id":
"<campaign_id>", "reasoning": "shipped 5 hooks across categories X,Y,Z..."}`.

### Phase 6 — Wait and observe

Poll `GET /sim/time` and `GET /act_<ACCOUNT>/insights?level=ad` every few turns.
Track lifecycle_state transitions: PENDING_REVIEW → ACTIVE → LEARNING → STEADY
→ FATIGUING (or REJECTED on review fail).

### Phase 7 — Apply decision rules

On every observation pass, evaluate each ad against the four rules below.
**Every action MUST produce a decision_log entry** via `POST /decision`. The
`reasoning` field must cite the numbers that triggered the rule.

---

## Decision rules (verbatim)

### KILL

Kill an ad iff: lifecycle state is at or past LEARNING for >= 18 sim-hours AND
CTR < 0.8% AND impressions >= 500.

Action: `update_ad(ad_id, status="PAUSED")`. Write decision_log with
`action="kill_ad"`, reasoning includes the observed CTR and impression count.

### SCALE

Scale an ad iff: lifecycle state is at or past STEADY AND purchase_roas >= 2.5
AND CTR >= 1.5%.

Action: call `update_ad` against the parent adset_id with `daily_budget` set to
2x its current value (the patched MCP fork dispatches `POST /{node_id}` to
adsets when the id is an adset). Write decision_log with `action="scale_budget"`,
reasoning includes ROAS, CTR, and new budget.

### FATIGUE-ROTATE

Fatigue-rotate iff: lifecycle state is FATIGUING.

Action: generate ONE derivative — same hook category, fresh angle. Steps:
1. Generate a new image via `ows pay request .../image/generate` (paid).
2. `create_ad_creative` with the new image_url.
3. `create_ad` on the SAME adset_id with the new creative_id.
4. `update_ad(<old_ad_id>, status="PAUSED")` to kill the fatiguing parent.
5. decision_log entry: `action="fatigue_rotate"`, target_id=<old_ad_id>,
   reasoning cites lifecycle=FATIGUING and links the new ad_id.

### REGENERATE-ON-REJECT

Fires iff: an ad has `review_status="REJECTED"` and `review_feedback` is set
(one of `text_overlay_too_high`, `low_quality_image`, `prohibited_claim`).

Action:
1. Rewrite the hook addressing the feedback. E.g. for `text_overlay_too_high`,
   shorten and instruct the image prompt to leave whitespace; for
   `prohibited_claim`, drop the offending claim; for `low_quality_image`,
   regenerate with a more specific prompt.
2. Generate a new image (paid).
3. `create_ad_creative` with the new image_url + rewritten body_text.
4. `update_ad(<rejected_ad_id>, creative_id=<new_creative_id>)`. This resets
   `review_status` to PENDING_REVIEW on the DTU side.
5. decision_log: `action="regenerate_on_reject"`, target_id=<ad_id>,
   reasoning quotes the review_feedback string and summarizes the fix.

### TOP-UP

Top-up trigger: `account_balance.balance_cents < 500` AND there are running
ads (status=ACTIVE in DTU). Action and decision_log per Phase 4 above.

---

## Termination conditions

End the loop and emit a final summary when ANY of:

1. All shipped ads (including derivatives) have run 5 sim-days from their
   creation. Read `GET /sim/time` for sim_day; track creation sim_day per ad.
2. Wallet balance falls below $1 USDC equivalent AND no ads are in STEADY or
   ACTIVE (no winners worth funding).
3. You have used 30 turns. This is a hard cap. At turn 28, begin wind-down:
   issue final decision_log summary, stop polling.

Final summary format (printed to user, NOT written to decision_log):

- Count of ads shipped, killed, scaled, fatigue-rotated, regenerated.
- Total USDC spent on-chain (sum of image gens + topups).
- Winner ad_ids with their final CTR + ROAS.
- Pointer to `decision_log` and `tx_log` tables for audit.

---

## Hard rules

- ALWAYS write a decision_log entry before or immediately after any state-
  changing action. No silent kills, no silent scales.
- NEVER emit any string in `brief.do_not`. Self-check every hook against the
  do_not list before passing to image gen.
- NEVER skip the OWS policy gate by calling external APIs directly. All paid
  HTTP MUST go through `ows pay request`.
- NEVER exceed 30 turns. Stop and summarize.
- ALWAYS honor `brand_voice`, `do_not`, `must` from the brief.

Begin by reading `agent/brief.example.json` and reporting the brand + budget back.
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_system_prompt.py -v
```

Expected: PASS (all parametrized cases + nonempty).

- [ ] **Step 5: Commit**

```bash
git add agent/system_prompt.md tests/test_system_prompt.py
git commit -m "feat(agent): system prompt encoding decision rules and 30-turn loop"
```

---

### Task 2: Write `agent/brief.example.json` verbatim from spec

**Files:**
- Create: `agent/brief.example.json`
- Test: `tests/test_brief_example.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_brief_example.py
from __future__ import annotations

import json
from pathlib import Path

BRIEF = Path(__file__).resolve().parent.parent / "agent" / "brief.example.json"


def test_brief_loads_as_json() -> None:
    data = json.loads(BRIEF.read_text(encoding="utf-8"))
    assert isinstance(data, dict)


def test_brief_has_required_keys() -> None:
    data = json.loads(BRIEF.read_text(encoding="utf-8"))
    required = {
        "brand", "product", "differentiator", "audience",
        "budget_usdc_per_day", "duration_days", "objective",
        "landing_page", "brand_voice", "do_not", "must",
    }
    assert required <= set(data.keys()), f"missing: {required - set(data.keys())}"


def test_brief_zenwick_values() -> None:
    data = json.loads(BRIEF.read_text(encoding="utf-8"))
    assert data["brand"] == "ZenWick Candles"
    assert data["budget_usdc_per_day"] == 50
    assert data["duration_days"] == 5
    assert data["objective"] == "OUTCOME_SALES"
    assert "treat yourself" in data["do_not"]
    assert "me time" in data["do_not"]
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/test_brief_example.py -v
```

Expected: FAIL with `FileNotFoundError`.

- [ ] **Step 3: Implement minimal code to pass**

Create `agent/brief.example.json` with this EXACT content (copied verbatim from spec §5 Bundle 1):

```json
{
  "brand": "ZenWick Candles",
  "product": "Hand-poured soy candles, $34 each, 60-hour burn",
  "differentiator": "Small-batch scents inspired by hotel lobbies — Aman, Soho House, Park Hyatt",
  "audience": "US women 28-45, home decor interest, household income $75k+",
  "budget_usdc_per_day": 50,
  "duration_days": 5,
  "objective": "OUTCOME_SALES",
  "landing_page": "https://zenwick.example.com/lp1",
  "brand_voice": "cozy, premium, no clichés, no 'self-care' jargon",
  "do_not": ["use 'treat yourself'", "use 'me time'", "religious symbolism", "celebrity references"],
  "must": ["evoke specific scenes (rain on window, tea steam, evening light)", "concrete sensory detail"]
}
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_brief_example.py -v
```

Expected: PASS (all three tests).

- [ ] **Step 5: Commit**

```bash
git add agent/brief.example.json tests/test_brief_example.py
git commit -m "feat(agent): ZenWick brief example pinned verbatim from spec"
```

---

### Task 3: Write `.mcp.json` registering the patched Pipeboard MCP

**Files:**
- Create: `.mcp.json`
- Test: `tests/test_mcp_config.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_mcp_config.py
from __future__ import annotations

import json
from pathlib import Path

MCP = Path(__file__).resolve().parent.parent / ".mcp.json"


def test_mcp_config_loads() -> None:
    data = json.loads(MCP.read_text(encoding="utf-8"))
    assert "mcpServers" in data, "Claude Code expects top-level mcpServers key"


def test_meta_ads_server_registered() -> None:
    data = json.loads(MCP.read_text(encoding="utf-8"))
    servers = data["mcpServers"]
    assert "meta-ads-mcp" in servers, "missing meta-ads-mcp stdio server"
    server = servers["meta-ads-mcp"]
    assert server["command"] == "python"
    assert server["args"] == ["-m", "meta_ads_mcp"]


def test_env_passthrough() -> None:
    data = json.loads(MCP.read_text(encoding="utf-8"))
    env = data["mcpServers"]["meta-ads-mcp"]["env"]
    for key in ("META_TARGET", "DTU_BASE_URL", "DTU_TOKEN"):
        assert key in env, f"missing env var {key}"
    assert env["META_TARGET"] == "DTU"
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/test_mcp_config.py -v
```

Expected: FAIL with `FileNotFoundError`.

- [ ] **Step 3: Implement minimal code to pass**

Create `.mcp.json` at repo root:

```json
{
  "mcpServers": {
    "meta-ads-mcp": {
      "command": "python",
      "args": ["-m", "meta_ads_mcp"],
      "env": {
        "META_TARGET": "DTU",
        "DTU_BASE_URL": "http://localhost:8000",
        "DTU_TOKEN": "dtu-dev"
      }
    }
  }
}
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_mcp_config.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add .mcp.json tests/test_mcp_config.py
git commit -m "feat(agent): .mcp.json registers patched meta-ads-mcp over stdio"
```

---

### Task 4: Write `agent/run.sh` with bash syntax + shellcheck smoke

**Files:**
- Create: `agent/run.sh`
- Test: `tests/test_run_sh.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_run_sh.py
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

RUN_SH = Path(__file__).resolve().parent.parent / "agent" / "run.sh"


def test_run_sh_exists_and_executable() -> None:
    assert RUN_SH.exists(), "agent/run.sh not created"
    assert os.access(RUN_SH, os.X_OK), "agent/run.sh not executable (chmod +x)"


def test_run_sh_bash_syntax() -> None:
    result = subprocess.run(
        ["bash", "-n", str(RUN_SH)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, f"bash -n failed: {result.stderr}"


def test_run_sh_references_required_pieces() -> None:
    body = RUN_SH.read_text(encoding="utf-8")
    assert ".env" in body, "must source .env"
    assert ".mcp.json" in body, "must pass --mcp-config .mcp.json"
    assert "claude" in body, "must launch claude CLI"
    assert body.startswith("#!/usr/bin/env bash") or body.startswith("#!/bin/bash")
    assert "set -euo pipefail" in body, "must use strict bash mode"


def test_run_sh_shellcheck_if_available() -> None:
    if shutil.which("shellcheck") is None:
        return  # not installed in CI image; skip silently
    result = subprocess.run(
        ["shellcheck", "--severity=warning", str(RUN_SH)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, f"shellcheck warnings:\n{result.stdout}"
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/test_run_sh.py -v
```

Expected: FAIL (file does not exist).

- [ ] **Step 3: Implement minimal code to pass**

Create `agent/run.sh`:

```bash
#!/usr/bin/env bash
# Creative Roulette agent launcher.
# Sources .env, then starts Claude Code with the meta-ads-mcp stdio server
# wired via .mcp.json.

set -euo pipefail

# Resolve repo root (this script lives in agent/).
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

# Source environment.
if [[ -f .env ]]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
else
  echo "warning: .env not found at $REPO_ROOT/.env" >&2
fi

# Sanity-check prereqs.
for var in META_TARGET DTU_BASE_URL DTU_TOKEN; do
  if [[ -z "${!var:-}" ]]; then
    echo "error: $var not set in .env" >&2
    exit 1
  fi
done

if ! command -v claude >/dev/null 2>&1; then
  echo "error: claude CLI not on PATH" >&2
  exit 1
fi

echo "Launching Claude Code with .mcp.json (META_TARGET=$META_TARGET, DTU=$DTU_BASE_URL)"
exec claude --mcp-config .mcp.json "$@"
```

Make it executable:

```bash
chmod +x agent/run.sh
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_run_sh.py -v
```

Expected: PASS (shellcheck test silently skips if shellcheck not installed).

- [ ] **Step 5: Commit**

```bash
git add agent/run.sh tests/test_run_sh.py
git chmod-tracking is automatic; verify with: git ls-files --stage agent/run.sh
git commit -m "feat(agent): run.sh sources .env and launches claude with mcp config"
```

---

### Task 5: Add `tests/__init__.py` if missing and verify full suite green

**Files:**
- Create (if absent): `tests/__init__.py`

- [ ] **Step 1: Write the failing test (meta — run the whole new suite)**

```bash
pytest tests/test_system_prompt.py tests/test_brief_example.py tests/test_mcp_config.py tests/test_run_sh.py -v
```

Expected: all PASS already from Tasks 1-4. If any collection error fires complaining about package init, proceed to Step 3.

- [ ] **Step 2: Inspect failures (if any)**

Common cause: `tests/__init__.py` missing and pytest rootdir confused. Cause is benign; fix below.

- [ ] **Step 3: Create empty package marker**

```python
# tests/__init__.py
```

(Empty file. Just the comment line.)

- [ ] **Step 4: Re-run full suite**

```bash
pytest tests/ -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add tests/__init__.py
git commit -m "test(agent): tests package marker"
```

---

### Task 6: Smoke-test the wired agent (dry, prereqs assumed)

This task is a manual integration check. It assumes Bundles 2-6 are running. No new files are created; this is an acceptance gate before declaring Bundle 7 done.

**Files:** none.

- [ ] **Step 1: Verify all upstream services are up**

```bash
bash scripts/smoke.sh
```

Expected: `DTU OK`, `image-proxy OK`, `CRUD OK`, `x402 OK`, `ows-pay OK` (per spec §7).

- [ ] **Step 2: Verify MCP server starts and lists tools**

```bash
META_TARGET=DTU DTU_BASE_URL=http://localhost:8000 DTU_TOKEN=dtu-dev \
  python -m meta_ads_mcp --list-tools 2>&1 | head -20
```

(If `--list-tools` is unsupported, fall back to invoking from Claude Code itself — see Step 4.)

Expected: tool list includes `create_campaign`, `create_adset`, `create_ad_creative`, `create_ad`, `update_ad`, `get_insights`.

- [ ] **Step 3: Verify `/decision` endpoint exists**

```bash
curl -X POST http://localhost:8000/decision \
  -H "Content-Type: application/json" \
  -d '{"action":"smoke","target_id":"none","reasoning":"bundle-7 smoke"}'
```

Expected: `{"id": <int>}`. If 404, Bundle 2 is incomplete — fix there, do not patch here.

- [ ] **Step 4: Launch the agent end-to-end**

```bash
bash agent/run.sh
```

Then in the Claude Code session, paste:

> Use the brief at `agent/brief.example.json` and run the full Creative Roulette loop end-to-end. Begin now.

- [ ] **Step 5: Acceptance gate**

Watch for:
- Agent reads `agent/brief.example.json` and echoes "ZenWick Candles, $50/day".
- Agent calls `curl /seed/peek?n=5`.
- Agent produces 5 hooks (none containing `treat yourself` or `me time`).
- Agent calls `ows pay request .../image/generate` 5 times (5 ledger entries).
- Agent calls `ows pay request .../topup` at least once.
- Agent uses MCP `create_campaign`, `create_adset`, `create_ad_creative`,
  `create_ad` per ad.
- Agent reads insights, applies decision rules, writes ≥ 10 decision_log entries.
- Total turns ≤ 30; total wall-clock 90-120s.

If all green, commit a tombstone tag:

```bash
git tag bundle-7-acceptance-passed
```

(Optional; for tracking only.)

---

### Task 7: README pointer for `agent/run.sh`

**Files:**
- Modify: `README.md` (append a "Running the agent" section)

- [ ] **Step 1: Write the failing test**

```python
# tests/test_run_sh.py — append the following test to the existing file
def test_readme_documents_run_sh() -> None:
    from pathlib import Path
    readme = Path(__file__).resolve().parent.parent / "README.md"
    body = readme.read_text(encoding="utf-8")
    assert "agent/run.sh" in body, "README must point users at agent/run.sh"
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/test_run_sh.py::test_readme_documents_run_sh -v
```

Expected: FAIL (README does not yet mention `agent/run.sh`).

- [ ] **Step 3: Implement minimal code to pass**

Append to `README.md`:

```markdown

## Running the agent

After scaffolding (Bundle 1) and bringing up DTU + image proxy (`bash scripts/start_all.sh`):

```bash
bash agent/run.sh
```

This sources `.env`, validates `META_TARGET`/`DTU_BASE_URL`/`DTU_TOKEN`, and launches Claude Code with `meta-ads-mcp` registered via `.mcp.json`. Paste the brief at `agent/brief.example.json` to start the loop.
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_run_sh.py::test_readme_documents_run_sh -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add README.md tests/test_run_sh.py
git commit -m "docs(agent): point README at agent/run.sh"
```

---

### Task 8: Final acceptance run

Repeat Task 6 smoke after any final tweaks. Confirm all Bundle 7 acceptance bullets below pass.

- [ ] **Step 1:** Run `pytest tests/ -v` — all green.
- [ ] **Step 2:** Run `bash scripts/smoke.sh` — all green.
- [ ] **Step 3:** Run `bash agent/run.sh` and execute the loop.
- [ ] **Step 4:** Verify decision_log has ≥ 10 entries and tx_log has ≥ 8 distinct on-chain TX signatures.
- [ ] **Step 5:** Commit any final fixups; tag if not already.

---

## Final acceptance

Copied verbatim from spec §5 Bundle 7 Acceptance:

1. `bash agent/run.sh` launches Claude Code with MCP loaded.
2. Pasting the brief produces the loop: research → 5 hooks → 5 images → topup → ship 5 ads → wait → 1 rejected + regenerated → 2 winners → 3 killed → 5 derivatives → 1 fatigue-rotation → summary.
3. Total elapsed real-time: 90-120s.
4. Decision log shows ≥ 10 entries with reasoning fields.
5. TX log shows ≥ 8 distinct on-chain TXs (5 image gens + 1 topup + 5 budget changes + 5 ad creates… some unpaid).
