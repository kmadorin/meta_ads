# PLAN_TEMPLATE — Creative Roulette bundles

Every per-bundle plan MUST follow this template exactly. Subagents writing plans must NOT deviate.

---

## Required header (verbatim, fill bracketed)

```markdown
# Bundle [N] — [Name] Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** [one sentence — copy from spec §5 bundle scope]

**Architecture:** [2-3 sentences from spec, describing what gets built]

**Tech Stack:** Python 3.11+, FastAPI, pytest, SQLite (`sqlite3`), `httpx` for clients

**Spec reference:** `docs/superpowers/specs/2026-05-15-creative-roulette-design.md` §5 Bundle [N]
**Contracts reference:** `docs/superpowers/specs/SHARED_CONTRACTS.md`

**Time budget:** [from spec]

---
```

## Required sections after header

1. **File structure** — list every file the plan creates or modifies with one-line purpose. Group by module. Match SHARED_CONTRACTS §1 repo layout exactly.
2. **Tasks** — numbered. Each task ≤ 5 steps. Each step ≤ 5 min.
3. **Final acceptance** — copy verbatim from spec §5 bundle Acceptance subsection.

## Task block template (use exactly)

````markdown
### Task N: [imperative title]

**Files:**
- Create: `path/to/file.py`
- Modify: `path/to/existing.py:lines`
- Test: `tests/path/test_file.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/path/test_file.py
import pytest
from module import thing

def test_specific_behavior():
    result = thing(input_value)
    assert result == expected
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/path/test_file.py::test_specific_behavior -v
```

Expected: FAIL with `ModuleNotFoundError` or `NameError`.

- [ ] **Step 3: Implement minimal code to pass**

```python
# path/to/file.py
def thing(value):
    return expected
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/path/test_file.py::test_specific_behavior -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add tests/path/test_file.py path/to/file.py
git commit -m "feat([bundle-slug]): [imperative summary]"
```
````

## Conventions

- **Python**: 3.11+. Type hints required on public functions. `from __future__ import annotations` at top of every module.
- **FastAPI routers**: `from fastapi import APIRouter; router = APIRouter()`. Mounted in `dtu/main.py` per SHARED_CONTRACTS §4 route ordering rule.
- **Async**: all route handlers `async def`. Use `await asyncio.to_thread(sync_sqlite_call)` to bridge SQLite.
- **SQLite**: connection per request via dependency `Depends(get_conn)`. WAL mode enabled at `init_db()`.
- **Tests**: pytest. Async tests need `pytest-asyncio` + `@pytest.mark.asyncio`. FastAPI tests use `httpx.AsyncClient` against `app` directly (no live server).
- **Imports order**: stdlib → third-party → local. One blank line between groups. No relative imports (`from dtu.db import X`, not `from .db`).
- **Commit prefix**: `feat(bundle-N):`, `test(bundle-N):`, `fix(bundle-N):`. Bundle slugs: `scaffold`, `dtu-core`, `lifecycle`, `payment`, `ows`, `mcp`, `agent`, `dashboard`, `polish`.
- **Money**: integer cents in DB and Python; micro-USDC strings on x402 wire.
- **IDs**: `dtu/db.py:snowflake()` returns 15-digit numeric strings. Never integers.
- **Time**: `dtu/lifecycle.py:sim_now() -> datetime` is the only time source for sim-time. Real-time = `datetime.now(UTC)`.
- **Errors**: routes raise `HTTPException(status_code, detail=...)`. Global handler in `dtu/errors.py` wraps to Meta shape per SHARED_CONTRACTS §4.

## No placeholders

Every step contains the actual content. Never:
- "TBD" / "TODO" / "implement later"
- "Add error handling" without showing the exact error path
- "Write tests" without showing the test code
- "Similar to Task N" — repeat the code; engineers may read out of order
- Reference symbols not defined in any task
- Pseudocode for code steps — real Python only

## Self-review checklist (subagent must run)

After writing the plan, scan for:

1. **Spec coverage** — every file listed in spec §5 bundle file list is covered by a task
2. **Placeholders** — none of the forbidden phrases appear
3. **Type/name consistency** — function and class names used in later tasks match earlier definitions exactly
4. **Acceptance** — final acceptance section copied verbatim from spec
5. **Order** — earlier tasks don't reference later tasks' symbols
6. **TDD** — every task has test-first ordering (Step 1 = write test, Step 2 = verify fail, then implement)

Fix issues inline. Don't re-review. Then return.

## Output

- File path: `docs/superpowers/plans/2026-05-15-bundle-[N]-[slug].md`
- Slug values: 1=scaffold, 2=dtu-core, 3=lifecycle, 4=payment, 5=ows, 6=mcp, 7=agent, 8=dashboard, 9=polish
- Return ≤200-word summary: file written, task count, total step count, any issues caught in self-review.
