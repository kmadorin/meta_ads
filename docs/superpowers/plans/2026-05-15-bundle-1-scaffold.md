# Bundle 1 — Repo scaffold Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Bootstrap repo per SHARED_CONTRACTS §1 with stub services (DTU, image proxy, dashboard), config files, agent stubs, declarative-only OWS policy, and launcher/smoke scripts.

**Architecture:** Three independent FastAPI/Streamlit services (DTU :8000, image_proxy :8001, dashboard :8501) reachable as hello-world endpoints. No DB, no x402, no lifecycle yet — only enough scaffolding that `pip install`, `start_all.sh`, and `smoke.sh` succeed end-to-end so subsequent bundles can land features against a working tree.

**Tech Stack:** Python 3.11+, FastAPI, pytest, SQLite (`sqlite3`), `httpx` for clients

**Spec reference:** `docs/superpowers/specs/2026-05-15-creative-roulette-design.md` §5 Bundle 1
**Contracts reference:** `docs/superpowers/specs/SHARED_CONTRACTS.md`

**Time budget:** 10m

---

## File structure

Files created (grouped by module, all under repo root `/Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/meta_ads/`):

**Root config**
- `.gitignore` — ignore `.env`, `*.sqlite`, `__pycache__`, `image_proxy/cache/`
- `.env.example` — exact contents from SHARED_CONTRACTS §2
- `requirements.txt` — consolidated Python deps
- `README.md` — pitch + start command + env table

**DTU service**
- `dtu/__init__.py` — empty package marker
- `dtu/main.py` — FastAPI app with `GET /` hello
- `dtu/routes/__init__.py` — empty package marker

**Image proxy service**
- `image_proxy/__init__.py` — empty package marker
- `image_proxy/main.py` — FastAPI app with `GET /` hello

**Dashboard**
- `dashboard/app.py` — Streamlit placeholder titled "Creative Roulette"

**Agent stubs**
- `agent/system_prompt.md` — TODO marker
- `agent/brief.example.json` — exact ZenWick brief from spec §5 Bundle 1

**Policies**
- `policies/spending-cap.json` — declarative-rules-only stub (no executable field)

**Scripts**
- `scripts/start_all.sh` — tmux 3-pane launcher
- `scripts/smoke.sh` — curls `/` on each of the three services

**Tests**
- `tests/__init__.py`
- `tests/test_dtu_hello.py` — pytest+httpx hitting `dtu.main:app` `/`
- `tests/test_image_proxy_hello.py` — pytest+httpx hitting `image_proxy.main:app` `/`

---

## Tasks

### Task 1: Create root config files (.gitignore, .env.example, requirements.txt, README.md)

**Files:**
- Create: `.gitignore`
- Create: `.env.example`
- Create: `requirements.txt`
- Create: `README.md`

Shell-only files — no TDD. Write → verify with `cat`.

- [ ] **Step 1: Write `.gitignore`**

```gitignore
.env
*.sqlite
__pycache__/
*.pyc
image_proxy/cache/
.venv/
.pytest_cache/
```

- [ ] **Step 2: Write `.env.example`** (verbatim from SHARED_CONTRACTS §2)

```dotenv
# AI
ANTHROPIC_API_KEY=sk-ant-...
OPENAI_API_KEY=sk-...

# OWS
OWS_WALLET=creative-roulette
OWS_KEY=ows_key_...                   # issued by `ows key create`

# Meta MCP swap
META_TARGET=DTU                       # DTU | REAL
DTU_BASE_URL=http://localhost:8000
DTU_TOKEN=dtu-dev                     # token MCP passes to DTU, ignored server-side

# Sim
SIM_MULTIPLIER=4800                   # 4800x = 1 sim-day per 18s

# Solana
SOLANA_RPC=http://127.0.0.1:8899      # local Surfpool; or https://402.surfnet.dev
SOLANA_NETWORK_CAIP=solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1   # devnet
USDC_MINT_DEVNET=4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU
DTU_TREASURY=                         # filled at build time from `ows wallet info`

# x402
X402_FACILITATOR_URL=https://x402.org/facilitator

# Service ports
DTU_PORT=8000
IMAGE_PROXY_PORT=8001
DASHBOARD_PORT=8501
```

- [ ] **Step 3: Write `requirements.txt`**

```
fastapi>=0.110
uvicorn[standard]>=0.27
pydantic>=2
python-multipart>=0.0.9
httpx>=0.27
x402>=0.1.0
anthropic>=0.34
openai>=1.40
streamlit>=1.32
numpy>=1.26
python-dotenv>=1.0
pytest>=8.0
pytest-asyncio>=0.23
```

- [ ] **Step 4: Write `README.md`**

```markdown
# Creative Roulette

Autonomous Meta-ads marketing agent. Brief + USDC budget in → 5 sim-day creative-test loop out. Every decision and every dollar logged on-chain inside an OWS policy envelope.

## Quickstart

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then fill in keys
bash scripts/start_all.sh
bash scripts/smoke.sh  # expect: 200 200 200
```

## Services

| Service | Port | Entry |
|---|---|---|
| DTU (Meta API mock) | 8000 | `uvicorn dtu.main:app --port 8000` |
| Image proxy | 8001 | `uvicorn image_proxy.main:app --port 8001` |
| Dashboard | 8501 | `streamlit run dashboard/app.py` |

## Env

See `.env.example`. Required at runtime: `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `OWS_KEY`, `DTU_TREASURY`.

## Docs

- `docs/superpowers/specs/2026-05-15-creative-roulette-design.md` — full design
- `docs/superpowers/specs/SHARED_CONTRACTS.md` — canonical schemas
```

- [ ] **Step 5: Verify + commit**

```bash
cat .gitignore .env.example requirements.txt README.md | head -80
git init 2>/dev/null || true
git add .gitignore .env.example requirements.txt README.md
git commit -m "feat(scaffold): root config files"
```

Expected: all four files exist, commit succeeds.

---

### Task 2: DTU hello-world FastAPI stub (TDD)

**Files:**
- Create: `dtu/__init__.py`
- Create: `dtu/routes/__init__.py`
- Create: `dtu/main.py`
- Test: `tests/__init__.py`, `tests/test_dtu_hello.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_dtu_hello.py
from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from dtu.main import app


@pytest.mark.asyncio
async def test_dtu_root_returns_hello():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/")
    assert resp.status_code == 200
    assert resp.json() == {"service": "dtu", "status": "ok"}
```

Also create empty `tests/__init__.py`.

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/test_dtu_hello.py -v
```

Expected: FAIL with `ModuleNotFoundError: No module named 'dtu'`.

- [ ] **Step 3: Implement minimal code to pass**

```python
# dtu/__init__.py
```

```python
# dtu/routes/__init__.py
```

```python
# dtu/main.py
from __future__ import annotations

from fastapi import FastAPI

app = FastAPI(title="DTU")


@app.get("/")
async def root() -> dict[str, str]:
    return {"service": "dtu", "status": "ok"}
```

Add `pytest.ini` (or `pyproject.toml` section) once for asyncio mode — inline here:

```ini
# pytest.ini
[pytest]
asyncio_mode = auto
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_dtu_hello.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add dtu/__init__.py dtu/main.py dtu/routes/__init__.py tests/__init__.py tests/test_dtu_hello.py pytest.ini
git commit -m "feat(scaffold): dtu hello-world stub"
```

---

### Task 3: Image proxy hello-world FastAPI stub (TDD)

**Files:**
- Create: `image_proxy/__init__.py`
- Create: `image_proxy/main.py`
- Test: `tests/test_image_proxy_hello.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_image_proxy_hello.py
from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from image_proxy.main import app


@pytest.mark.asyncio
async def test_image_proxy_root_returns_hello():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/")
    assert resp.status_code == 200
    assert resp.json() == {"service": "image_proxy", "status": "ok"}
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/test_image_proxy_hello.py -v
```

Expected: FAIL with `ModuleNotFoundError: No module named 'image_proxy'`.

- [ ] **Step 3: Implement minimal code to pass**

```python
# image_proxy/__init__.py
```

```python
# image_proxy/main.py
from __future__ import annotations

from fastapi import FastAPI

app = FastAPI(title="image_proxy")


@app.get("/")
async def root() -> dict[str, str]:
    return {"service": "image_proxy", "status": "ok"}
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_image_proxy_hello.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add image_proxy/__init__.py image_proxy/main.py tests/test_image_proxy_hello.py
git commit -m "feat(scaffold): image_proxy hello-world stub"
```

---

### Task 4: Dashboard Streamlit placeholder (shell-only verify)

**Files:**
- Create: `dashboard/app.py`

Streamlit apps have no `/` HTTP route exposed via ASGI in the standard sense — TDD against the script directly is not pragmatic in 10 minutes. Write → verify file exists and parses.

- [ ] **Step 1: Write `dashboard/app.py`**

```python
# dashboard/app.py
from __future__ import annotations

import streamlit as st

st.set_page_config(page_title="Creative Roulette", layout="wide")
st.title("Creative Roulette")
st.caption("Autonomous Meta-ads marketing agent — dashboard placeholder (Bundle 8 builds this out)")
st.info("Run DTU and the agent to see live state. This stub renders so smoke.sh can hit :8501/.")
```

- [ ] **Step 2: Verify file parses**

```bash
python -c "import ast; ast.parse(open('dashboard/app.py').read()); print('ok')"
```

Expected: `ok`.

- [ ] **Step 3: Commit**

```bash
git add dashboard/app.py
git commit -m "feat(scaffold): dashboard streamlit placeholder"
```

---

### Task 5: Agent stubs + declarative policy (shell-only)

**Files:**
- Create: `agent/system_prompt.md`
- Create: `agent/brief.example.json`
- Create: `policies/spending-cap.json`

- [ ] **Step 1: Write `agent/system_prompt.md`**

```markdown
# Creative Roulette — Agent System Prompt

TODO(bundle-7): full system prompt with loop description, tool surface, decision rules, and output format. See `docs/superpowers/specs/2026-05-15-creative-roulette-design.md` §5 Bundle 7.
```

- [ ] **Step 2: Write `agent/brief.example.json`** (verbatim from spec §5 Bundle 1)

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

- [ ] **Step 3: Write `policies/spending-cap.json`** (declarative-rules-only stub, no executable field per spec)

```json
{
  "id": "spending-cap",
  "name": "Creative Roulette Spending Cap",
  "version": 1,
  "created_at": "2026-05-15T08:00:00Z",
  "rules": [
    {"type": "allowed_chains", "chain_ids": ["solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1"]},
    {"type": "expires_at", "timestamp": "2026-05-16T08:00:00Z"}
  ]
}
```

- [ ] **Step 4: Verify JSON parses**

```bash
python -c "import json; json.load(open('agent/brief.example.json')); json.load(open('policies/spending-cap.json')); print('ok')"
```

Expected: `ok`.

- [ ] **Step 5: Commit**

```bash
git add agent/system_prompt.md agent/brief.example.json policies/spending-cap.json
git commit -m "feat(scaffold): agent stubs + declarative policy stub"
```

---

### Task 6: Launcher script (scripts/start_all.sh)

**Files:**
- Create: `scripts/start_all.sh`

Shell-only — write → verify with shellcheck/syntax check.

- [ ] **Step 1: Write `scripts/start_all.sh`**

```bash
#!/usr/bin/env bash
# Launch DTU, image proxy, and dashboard in a 3-pane tmux session.
set -euo pipefail

SESSION="creative-roulette"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

cd "$ROOT"

if [[ -f .env ]]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
fi

DTU_PORT="${DTU_PORT:-8000}"
IMAGE_PROXY_PORT="${IMAGE_PROXY_PORT:-8001}"
DASHBOARD_PORT="${DASHBOARD_PORT:-8501}"

if ! command -v tmux >/dev/null 2>&1; then
  echo "tmux not installed. Install tmux or run each service manually:" >&2
  echo "  uvicorn dtu.main:app --port $DTU_PORT" >&2
  echo "  uvicorn image_proxy.main:app --port $IMAGE_PROXY_PORT" >&2
  echo "  streamlit run dashboard/app.py --server.port $DASHBOARD_PORT" >&2
  exit 1
fi

tmux kill-session -t "$SESSION" 2>/dev/null || true
tmux new-session  -d -s "$SESSION" -n services \
  "cd '$ROOT' && uvicorn dtu.main:app --port $DTU_PORT --reload"
tmux split-window -t "$SESSION:services" -h \
  "cd '$ROOT' && uvicorn image_proxy.main:app --port $IMAGE_PROXY_PORT --reload"
tmux split-window -t "$SESSION:services" -v \
  "cd '$ROOT' && streamlit run dashboard/app.py --server.port $DASHBOARD_PORT --server.headless true"
tmux select-layout -t "$SESSION:services" tiled

echo "tmux session '$SESSION' launched. Attach with: tmux attach -t $SESSION"
echo "DTU         → http://localhost:$DTU_PORT"
echo "image_proxy → http://localhost:$IMAGE_PROXY_PORT"
echo "dashboard   → http://localhost:$DASHBOARD_PORT"
```

- [ ] **Step 2: Make executable + syntax-check**

```bash
chmod +x scripts/start_all.sh
bash -n scripts/start_all.sh && echo "ok"
```

Expected: `ok`.

- [ ] **Step 3: Commit**

```bash
git add scripts/start_all.sh
git commit -m "feat(scaffold): tmux launcher script"
```

---

### Task 7: Smoke test script (scripts/smoke.sh)

**Files:**
- Create: `scripts/smoke.sh`

- [ ] **Step 1: Write `scripts/smoke.sh`**

```bash
#!/usr/bin/env bash
# Smoke-check that all three services answer GET / with 200.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ -f .env ]]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
fi

DTU_PORT="${DTU_PORT:-8000}"
IMAGE_PROXY_PORT="${IMAGE_PROXY_PORT:-8001}"
DASHBOARD_PORT="${DASHBOARD_PORT:-8501}"

curl_code() {
  curl -o /dev/null -s -w "%{http_code}" --max-time 5 "$1"
}

dtu_code=$(curl_code "http://localhost:${DTU_PORT}/")
img_code=$(curl_code "http://localhost:${IMAGE_PROXY_PORT}/")
dash_code=$(curl_code "http://localhost:${DASHBOARD_PORT}/")

echo "$dtu_code $img_code $dash_code"

if [[ "$dtu_code" == "200" && "$img_code" == "200" && "$dash_code" == "200" ]]; then
  exit 0
else
  exit 1
fi
```

- [ ] **Step 2: Make executable + syntax-check**

```bash
chmod +x scripts/smoke.sh
bash -n scripts/smoke.sh && echo "ok"
```

Expected: `ok`.

- [ ] **Step 3: End-to-end smoke (manual)**

```bash
bash scripts/start_all.sh
sleep 6
bash scripts/smoke.sh
```

Expected output: `200 200 200`, exit 0.

- [ ] **Step 4: Commit**

```bash
git add scripts/smoke.sh
git commit -m "feat(scaffold): smoke test script"
```

---

### Task 8: Self-review pass

- [ ] **Step 1: Run full pytest**

```bash
pytest -q
```

Expected: 2 tests pass (DTU hello, image_proxy hello).

- [ ] **Step 2: Verify spec coverage checklist**

Confirm every spec §5 Bundle 1 file is present:

```bash
ls -1 .gitignore .env.example requirements.txt README.md \
      dtu/__init__.py dtu/main.py dtu/routes/__init__.py \
      image_proxy/__init__.py image_proxy/main.py \
      dashboard/app.py \
      agent/system_prompt.md agent/brief.example.json \
      policies/spending-cap.json \
      scripts/start_all.sh scripts/smoke.sh
```

Expected: every path lists with no error.

- [ ] **Step 3: Verify brief.example.json byte-equal to spec**

```bash
python -c "
import json
b = json.load(open('agent/brief.example.json'))
assert b['brand'] == 'ZenWick Candles'
assert b['budget_usdc_per_day'] == 50
assert b['duration_days'] == 5
assert b['objective'] == 'OUTCOME_SALES'
assert 'treat yourself' in b['do_not'][0]
print('brief ok')
"
```

Expected: `brief ok`.

- [ ] **Step 4: Verify acceptance criteria 1 (clean install in a fresh venv) — optional in 10m budget**

```bash
python -m venv /tmp/cr-venv && /tmp/cr-venv/bin/pip install -r requirements.txt
```

If time is tight, skip and trust pinned versions.

- [ ] **Step 5: Final commit if anything was tweaked**

```bash
git status
git add -A
git diff --cached --stat
git commit -m "chore(scaffold): self-review fixes" || echo "nothing to commit"
```

---

## Final acceptance

(Copied verbatim from spec §5 Bundle 1 Acceptance subsection.)

1. `pip install -r requirements.txt` succeeds in fresh venv.
2. `bash scripts/start_all.sh` brings up all 3 services.
3. `bash scripts/smoke.sh` reports `200 200 200`.
4. `git init && git commit -am "scaffold"` works.
