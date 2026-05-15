# Bundle 2 — DTU Core + CRUD Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** FastAPI mock of Meta Marketing API write endpoints (campaigns, adsets, ad creatives, ads, single-object updates) + GET listing endpoints. Form-encoded body parser. SQLite persistence.

**Architecture:** A FastAPI app (`dtu/main.py`) wires routers in strict order — `/sim/*`, `/act_*/*`, `/seed/peek`, `/decision`, then a catchall `POST /{node_id}` update route. SQLite (`dtu/dtu.sqlite`) is initialized at startup with WAL mode and the canonical schema. A Meta-shaped global exception handler returns `{"error": {...}}` so Pipeboard's parser never sees default FastAPI bodies.

**Tech Stack:** Python 3.11+, FastAPI, pytest, SQLite (`sqlite3`), `httpx` for clients

**Spec reference:** `docs/superpowers/specs/2026-05-15-creative-roulette-design.md` §5 Bundle 2
**Contracts reference:** `docs/superpowers/specs/SHARED_CONTRACTS.md`

**Time budget:** 65 minutes (25m core + 40m CRUD)

---

## File structure

- `dtu/db.py` — schema DDL, `init_db()`, `get_conn()` dependency, `snowflake()` id generator, `iso_now()` helper.
- `dtu/parsers.py` — `parse_meta_form(request) -> dict`; JSON-decodes form values starting with `{` or `[`.
- `dtu/errors.py` — global handlers for `HTTPException`, `RequestValidationError`, 404, 500 → Meta-shaped `{"error": {...}}`.
- `dtu/routes/__init__.py` — empty (Bundle 1 placeholder).
- `dtu/routes/sim.py` — `GET /sim/time`, `POST /sim/clock`, `POST /sim/seed`, `POST /sim/tick`.
- `dtu/routes/campaigns.py` — `POST /act_{account_id}/campaigns`, `GET /act_{account_id}/campaigns`.
- `dtu/routes/adsets.py` — `POST /act_{account_id}/adsets`, `GET /act_{account_id}/adsets`.
- `dtu/routes/adcreatives.py` — `POST /act_{account_id}/adcreatives`, `GET /act_{account_id}/adcreatives`.
- `dtu/routes/ads.py` — `POST /act_{account_id}/ads`, `GET /act_{account_id}/ads`.
- `dtu/routes/seed_peek.py` — `GET /seed/peek`.
- `dtu/routes/decision_log.py` — `POST /decision`.
- `dtu/routes/updates.py` — catchall `POST /{node_id}` update route.
- `dtu/main.py` — assembles routers in §4 order, registers handlers, `init_db()` on startup.
- `tests/conftest.py` — pytest-asyncio config + isolated SQLite path per test.
- `tests/test_db.py`, `tests/test_parsers.py`, `tests/test_errors.py`,
  `tests/test_sim.py`, `tests/test_campaigns.py`, `tests/test_adsets.py`,
  `tests/test_adcreatives.py`, `tests/test_ads.py`, `tests/test_updates.py`,
  `tests/test_seed_peek.py`, `tests/test_decision_log.py`, `tests/test_main_integration.py`.

---

## Tasks

### Task 1: Implement SQLite schema, snowflake IDs, and connection helpers

**Files:**
- Create: `dtu/db.py`
- Test: `tests/test_db.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_db.py
from __future__ import annotations

import os
import re
import sqlite3

import pytest

from dtu import db as db_module


@pytest.fixture
def tmp_db(tmp_path, monkeypatch):
    path = tmp_path / "dtu.sqlite"
    monkeypatch.setattr(db_module, "DB_PATH", str(path))
    db_module.init_db()
    yield str(path)


def test_init_db_creates_all_tables(tmp_db):
    conn = sqlite3.connect(tmp_db)
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    ).fetchall()
    names = {r[0] for r in rows}
    expected = {
        "campaigns", "adsets", "adcreatives", "ads",
        "insights_snapshots", "account_balance", "tx_log",
        "decision_log", "sim_state",
    }
    assert expected.issubset(names)


def test_init_db_enables_wal(tmp_db):
    conn = sqlite3.connect(tmp_db)
    mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
    assert mode.lower() == "wal"


def test_snowflake_is_15_digit_string():
    sid = db_module.snowflake()
    assert isinstance(sid, str)
    assert re.fullmatch(r"\d{15}", sid), sid


def test_snowflake_monotonic_unique():
    seen = {db_module.snowflake() for _ in range(50)}
    assert len(seen) == 50


def test_get_conn_yields_connection(tmp_db):
    gen = db_module.get_conn()
    conn = next(gen)
    try:
        assert conn.execute("SELECT 1").fetchone()[0] == 1
    finally:
        try:
            next(gen)
        except StopIteration:
            pass
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/test_db.py -v
```

Expected: FAIL with `ModuleNotFoundError: No module named 'dtu.db'`.

- [ ] **Step 3: Implement minimal code to pass**

```python
# dtu/db.py
from __future__ import annotations

import os
import sqlite3
import time
from datetime import datetime, timezone
from typing import Iterator

DB_PATH = os.environ.get("DTU_DB_PATH", "dtu/dtu.sqlite")

SCHEMA = """
CREATE TABLE IF NOT EXISTS campaigns (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    name TEXT NOT NULL,
    objective TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'PAUSED',
    buying_type TEXT NOT NULL DEFAULT 'AUCTION',
    special_ad_categories_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS adsets (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    campaign_id TEXT NOT NULL,
    name TEXT NOT NULL,
    daily_budget INTEGER NOT NULL,
    billing_event TEXT NOT NULL,
    optimization_goal TEXT NOT NULL,
    bid_strategy TEXT NOT NULL DEFAULT 'LOWEST_COST_WITHOUT_CAP',
    targeting_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'PAUSED',
    start_time TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS adcreatives (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    name TEXT NOT NULL,
    object_story_spec_json TEXT NOT NULL,
    image_url TEXT,
    body_text TEXT,
    hook_category TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ads (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    name TEXT NOT NULL,
    adset_id TEXT NOT NULL,
    creative_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'PAUSED',
    review_status TEXT NOT NULL DEFAULT 'PENDING_REVIEW',
    review_feedback TEXT,
    lifecycle_state TEXT NOT NULL DEFAULT 'PENDING_REVIEW',
    state_entered_at TEXT NOT NULL,
    fingerprint TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS insights_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ad_id TEXT NOT NULL,
    sim_day INTEGER NOT NULL,
    impressions INTEGER NOT NULL,
    clicks INTEGER NOT NULL,
    ctr REAL NOT NULL,
    cpm REAL NOT NULL,
    spend_cents INTEGER NOT NULL,
    conversions INTEGER NOT NULL,
    purchase_roas REAL NOT NULL,
    captured_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS account_balance (
    account_id TEXT PRIMARY KEY,
    balance_cents INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS tx_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    amount_usdc_cents INTEGER,
    tx_signature TEXT,
    note TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS decision_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sim_time TEXT NOT NULL,
    action TEXT NOT NULL,
    target_id TEXT,
    reasoning TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sim_state (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def _connect(path: str | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(path or DB_PATH, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db() -> None:
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    conn = _connect()
    try:
        conn.executescript(SCHEMA)
        conn.execute(
            "INSERT OR IGNORE INTO sim_state(key, value) VALUES ('epoch_real', ?)",
            (str(time.time()),),
        )
        conn.execute(
            "INSERT OR IGNORE INTO sim_state(key, value) VALUES ('multiplier', '4800')",
        )
    finally:
        conn.close()


def get_conn() -> Iterator[sqlite3.Connection]:
    conn = _connect()
    try:
        yield conn
    finally:
        conn.close()


_LAST_NS = 0


def snowflake() -> str:
    global _LAST_NS
    ns = time.time_ns()
    if ns <= _LAST_NS:
        ns = _LAST_NS + 1
    _LAST_NS = ns
    tail = str(ns)[-11:].rjust(11, "0")
    return f"1202{tail}"


def iso_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+0000")
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_db.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add dtu/db.py tests/test_db.py
git commit -m "feat(dtu-core): sqlite schema, snowflake ids, connection helpers"
```

---

### Task 2: Implement Meta form parser

**Files:**
- Create: `dtu/parsers.py`
- Test: `tests/test_parsers.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_parsers.py
from __future__ import annotations

import pytest
from fastapi import FastAPI, Request
from httpx import ASGITransport, AsyncClient

from dtu.parsers import parse_meta_form


@pytest.fixture
def app():
    app = FastAPI()

    @app.post("/echo")
    async def echo(request: Request):
        return await parse_meta_form(request)

    return app


@pytest.mark.asyncio
async def test_plain_form_field_passes_through(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        r = await c.post("/echo", data={"name": "Hello"})
    assert r.json() == {"name": "Hello"}


@pytest.mark.asyncio
async def test_json_object_string_is_decoded(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        r = await c.post(
            "/echo",
            data={"targeting": '{"geo_locations":{"countries":["US"]}}'},
        )
    assert r.json() == {"targeting": {"geo_locations": {"countries": ["US"]}}}


@pytest.mark.asyncio
async def test_json_array_string_is_decoded(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        r = await c.post("/echo", data={"special_ad_categories": '["HOUSING"]'})
    assert r.json() == {"special_ad_categories": ["HOUSING"]}


@pytest.mark.asyncio
async def test_invalid_json_string_left_as_string(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        r = await c.post("/echo", data={"name": "{not-json"})
    assert r.json() == {"name": "{not-json"}
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/test_parsers.py -v
```

Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement minimal code to pass**

```python
# dtu/parsers.py
from __future__ import annotations

import json
from typing import Any

from fastapi import Request


async def parse_meta_form(request: Request) -> dict[str, Any]:
    form = await request.form()
    out: dict[str, Any] = {}
    for key, value in form.multi_items():
        if isinstance(value, str):
            stripped = value.lstrip()
            if stripped.startswith("{") or stripped.startswith("["):
                try:
                    out[key] = json.loads(value)
                    continue
                except json.JSONDecodeError:
                    pass
            out[key] = value
        else:
            out[key] = value
    return out
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_parsers.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add dtu/parsers.py tests/test_parsers.py
git commit -m "feat(dtu-core): meta form-encoded body parser"
```

---

### Task 3: Implement Meta-shaped global exception handler

**Files:**
- Create: `dtu/errors.py`
- Test: `tests/test_errors.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_errors.py
from __future__ import annotations

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from httpx import ASGITransport, AsyncClient

from dtu.errors import register_error_handlers


@pytest.fixture
def app():
    app = FastAPI()
    register_error_handlers(app)

    @app.get("/raise")
    async def raise_http():
        raise HTTPException(status_code=400, detail="bad thing")

    @app.get("/validate")
    async def validate():
        raise RequestValidationError([])

    return app


@pytest.mark.asyncio
async def test_404_returns_meta_shape(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        r = await c.get("/does-not-exist")
    assert r.status_code == 404
    body = r.json()
    assert set(body["error"].keys()) == {"message", "code", "error_subcode"}
    assert body["error"]["code"] == 100


@pytest.mark.asyncio
async def test_http_exception_returns_meta_shape(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        r = await c.get("/raise")
    assert r.status_code == 400
    assert r.json() == {"error": {"message": "bad thing", "code": 100, "error_subcode": None}}


@pytest.mark.asyncio
async def test_validation_error_returns_meta_shape(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        r = await c.get("/validate")
    assert r.status_code == 400
    assert r.json()["error"]["code"] == 100
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/test_errors.py -v
```

Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement minimal code to pass**

```python
# dtu/errors.py
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


def _meta_error(message: str, status: int, subcode: int | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"error": {"message": message, "code": 100, "error_subcode": subcode}},
    )


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(StarletteHTTPException)
    async def _http_exc(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        msg = exc.detail if isinstance(exc.detail, str) else "request failed"
        return _meta_error(msg, exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def _val_exc(request: Request, exc: RequestValidationError) -> JSONResponse:
        return _meta_error("validation failed", 400)

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        return _meta_error("internal error", 500, subcode=200)
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_errors.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add dtu/errors.py tests/test_errors.py
git commit -m "feat(dtu-core): meta-shaped global exception handler"
```

---

### Task 4: Wire FastAPI app skeleton with init_db on startup

**Files:**
- Create: `dtu/main.py`
- Create: `tests/conftest.py`
- Test: `tests/test_main_integration.py` (initial smoke test)

- [ ] **Step 1: Write the failing test**

```python
# tests/conftest.py
from __future__ import annotations

import os
import pytest
import pytest_asyncio

from dtu import db as db_module


@pytest.fixture(autouse=True)
def isolate_db(tmp_path, monkeypatch):
    path = tmp_path / "dtu.sqlite"
    monkeypatch.setattr(db_module, "DB_PATH", str(path))
    db_module.init_db()
    yield


@pytest_asyncio.fixture
async def client():
    from httpx import ASGITransport, AsyncClient
    from dtu.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        yield c
```

```python
# tests/test_main_integration.py
import pytest


@pytest.mark.asyncio
async def test_root_returns_ok(client):
    r = await client.get("/")
    assert r.status_code == 200
    assert r.json() == {"service": "dtu", "status": "ok"}


@pytest.mark.asyncio
async def test_unknown_path_returns_meta_404(client):
    r = await client.get("/no-such-thing")
    assert r.status_code == 404
    assert "error" in r.json()
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/test_main_integration.py -v
```

Expected: FAIL with `ModuleNotFoundError: No module named 'dtu.main'`.

- [ ] **Step 3: Implement minimal code to pass**

```python
# dtu/main.py
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from dtu.db import init_db
from dtu.errors import register_error_handlers


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="DTU", lifespan=lifespan)
register_error_handlers(app)


@app.get("/")
async def root() -> dict[str, str]:
    return {"service": "dtu", "status": "ok"}
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_main_integration.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add dtu/main.py tests/conftest.py tests/test_main_integration.py
git commit -m "feat(dtu-core): fastapi app skeleton with init_db lifespan"
```

---

### Task 5: Implement /sim/* routes

**Files:**
- Create: `dtu/routes/sim.py`
- Modify: `dtu/main.py`
- Test: `tests/test_sim.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_sim.py
import json
import os

import pytest


@pytest.mark.asyncio
async def test_get_sim_time(client):
    r = await client.get("/sim/time")
    assert r.status_code == 200
    body = r.json()
    assert "now" in body
    assert "sim_day" in body
    assert body["multiplier"] == 4800


@pytest.mark.asyncio
async def test_post_sim_clock_sets_multiplier(client):
    r = await client.post("/sim/clock", json={"multiplier": 9600})
    assert r.status_code == 200
    assert r.json() == {"multiplier": 9600}
    r2 = await client.get("/sim/time")
    assert r2.json()["multiplier"] == 9600


@pytest.mark.asyncio
async def test_post_sim_seed_loads_empty_file(client, tmp_path):
    seed = tmp_path / "seed.json"
    seed.write_text(json.dumps([]))
    r = await client.post("/sim/seed", json={"path": str(seed)})
    assert r.status_code == 200
    assert r.json() == {"loaded": 0}


@pytest.mark.asyncio
async def test_post_sim_seed_counts_entries(client, tmp_path):
    seed = tmp_path / "seed.json"
    seed.write_text(json.dumps([{"id": "a"}, {"id": "b"}, {"id": "c"}]))
    r = await client.post("/sim/seed", json={"path": str(seed)})
    assert r.json() == {"loaded": 3}


@pytest.mark.asyncio
async def test_post_sim_tick(client):
    r = await client.post("/sim/tick", json={"sim_days": 2})
    assert r.status_code == 200
    assert r.json()["advanced_sim_days"] == 2
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/test_sim.py -v
```

Expected: FAIL — `/sim/*` routes return 404 with Meta-shaped error.

- [ ] **Step 3: Implement minimal code to pass**

```python
# dtu/routes/sim.py
from __future__ import annotations

import json
import os
import sqlite3
import time
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from dtu.db import get_conn

router = APIRouter()


def _get(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT value FROM sim_state WHERE key=?", (key,)).fetchone()
    return row[0] if row else None


def _set(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO sim_state(key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )


def _sim_now(conn: sqlite3.Connection) -> tuple[datetime, int, int]:
    epoch_real = float(_get(conn, "epoch_real") or time.time())
    multiplier = int(_get(conn, "multiplier") or "4800")
    extra_days = int(_get(conn, "ticked_sim_days") or "0")
    elapsed_real = time.time() - epoch_real
    sim_seconds = elapsed_real * multiplier + extra_days * 86400
    now = datetime.fromtimestamp(epoch_real + sim_seconds, tz=timezone.utc)
    sim_day = int(sim_seconds // 86400)
    return now, sim_day, multiplier


@router.get("/sim/time")
async def get_time(conn: sqlite3.Connection = Depends(get_conn)) -> dict[str, Any]:
    now, sim_day, multiplier = _sim_now(conn)
    return {
        "now": now.strftime("%Y-%m-%dT%H:%M:%S"),
        "sim_day": sim_day,
        "multiplier": multiplier,
    }


@router.post("/sim/clock")
async def set_clock(payload: dict[str, Any], conn: sqlite3.Connection = Depends(get_conn)) -> dict[str, int]:
    multiplier = int(payload.get("multiplier", 4800))
    _set(conn, "multiplier", str(multiplier))
    return {"multiplier": multiplier}


@router.post("/sim/seed")
async def load_seed(payload: dict[str, Any]) -> dict[str, int]:
    path = payload.get("path")
    if not path or not os.path.exists(path):
        raise HTTPException(status_code=400, detail=f"seed file not found: {path}")
    with open(path) as f:
        data = json.load(f)
    if not isinstance(data, list):
        raise HTTPException(status_code=400, detail="seed file must be a JSON array")
    return {"loaded": len(data)}


@router.post("/sim/tick")
async def tick(payload: dict[str, Any], conn: sqlite3.Connection = Depends(get_conn)) -> dict[str, int]:
    days = int(payload.get("sim_days", 1))
    current = int(_get(conn, "ticked_sim_days") or "0")
    _set(conn, "ticked_sim_days", str(current + days))
    return {"advanced_sim_days": days}
```

Modify `dtu/main.py` to include the router:

```python
# dtu/main.py (additions)
from dtu.routes import sim as sim_routes

app.include_router(sim_routes.router)
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_sim.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add dtu/routes/sim.py dtu/main.py tests/test_sim.py
git commit -m "feat(dtu-core): /sim/time /sim/clock /sim/seed /sim/tick routes"
```

---

### Task 6: Implement campaigns POST + GET list

**Files:**
- Create: `dtu/routes/campaigns.py`
- Modify: `dtu/main.py`
- Test: `tests/test_campaigns.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_campaigns.py
import re

import pytest


@pytest.mark.asyncio
async def test_create_campaign_returns_15_digit_id(client):
    r = await client.post(
        "/act_X/campaigns",
        data={"name": "Test", "objective": "OUTCOME_SALES"},
    )
    assert r.status_code == 200
    body = r.json()
    assert re.fullmatch(r"\d{15}", body["id"])


@pytest.mark.asyncio
async def test_create_campaign_persists_fields(client):
    r = await client.post(
        "/act_X/campaigns",
        data={
            "name": "C1",
            "objective": "OUTCOME_SALES",
            "status": "ACTIVE",
            "special_ad_categories": '["HOUSING"]',
        },
    )
    cid = r.json()["id"]
    listing = await client.get("/act_X/campaigns")
    assert listing.status_code == 200
    data = listing.json()["data"]
    matching = [c for c in data if c["id"] == cid]
    assert matching
    c = matching[0]
    assert c["name"] == "C1"
    assert c["objective"] == "OUTCOME_SALES"
    assert c["status"] == "ACTIVE"
    assert c["special_ad_categories"] == ["HOUSING"]


@pytest.mark.asyncio
async def test_create_campaign_missing_name_returns_meta_error(client):
    r = await client.post("/act_X/campaigns", data={"objective": "OUTCOME_SALES"})
    assert r.status_code == 400
    assert "error" in r.json()


@pytest.mark.asyncio
async def test_list_campaigns_paging_shape(client):
    await client.post("/act_X/campaigns", data={"name": "A", "objective": "OUTCOME_SALES"})
    r = await client.get("/act_X/campaigns")
    body = r.json()
    assert "data" in body
    assert "paging" in body
    assert "cursors" in body["paging"]
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/test_campaigns.py -v
```

Expected: FAIL — routes do not exist.

- [ ] **Step 3: Implement minimal code to pass**

```python
# dtu/routes/campaigns.py
from __future__ import annotations

import json
import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from dtu.db import get_conn, iso_now, snowflake
from dtu.parsers import parse_meta_form

router = APIRouter()


@router.post("/act_{account_id}/campaigns")
async def create_campaign(
    account_id: str,
    request: Request,
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict[str, str]:
    form = await parse_meta_form(request)
    name = form.get("name")
    objective = form.get("objective")
    if not name or not objective:
        raise HTTPException(status_code=400, detail="name and objective are required")
    status = form.get("status", "PAUSED")
    buying_type = form.get("buying_type", "AUCTION")
    cats = form.get("special_ad_categories", [])
    if isinstance(cats, str):
        cats = []
    cid = snowflake()
    conn.execute(
        "INSERT INTO campaigns(id, account_id, name, objective, status, buying_type,"
        " special_ad_categories_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (cid, f"act_{account_id}", name, objective, status, buying_type,
         json.dumps(cats), iso_now()),
    )
    return {"id": cid}


@router.get("/act_{account_id}/campaigns")
async def list_campaigns(
    account_id: str,
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict[str, Any]:
    rows = conn.execute(
        "SELECT id, account_id, name, objective, status, buying_type,"
        " special_ad_categories_json, created_at FROM campaigns WHERE account_id=?"
        " ORDER BY created_at",
        (f"act_{account_id}",),
    ).fetchall()
    data = [
        {
            "id": r["id"],
            "account_id": r["account_id"],
            "name": r["name"],
            "objective": r["objective"],
            "status": r["status"],
            "buying_type": r["buying_type"],
            "special_ad_categories": json.loads(r["special_ad_categories_json"]),
            "created_time": r["created_at"],
        }
        for r in rows
    ]
    return {
        "data": data,
        "paging": {"cursors": {"before": "", "after": ""}},
    }
```

Modify `dtu/main.py`:

```python
from dtu.routes import campaigns as campaigns_routes

app.include_router(campaigns_routes.router)
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_campaigns.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add dtu/routes/campaigns.py dtu/main.py tests/test_campaigns.py
git commit -m "feat(dtu-core): campaigns POST + GET list"
```

---

### Task 7: Implement adsets POST + GET list

**Files:**
- Create: `dtu/routes/adsets.py`
- Modify: `dtu/main.py`
- Test: `tests/test_adsets.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_adsets.py
import json

import pytest


@pytest.mark.asyncio
async def test_create_adset_decodes_targeting_json(client):
    camp = await client.post(
        "/act_X/campaigns", data={"name": "C", "objective": "OUTCOME_SALES"}
    )
    cid = camp.json()["id"]
    r = await client.post(
        "/act_X/adsets",
        data={
            "name": "AS1",
            "campaign_id": cid,
            "daily_budget": "1000",
            "billing_event": "IMPRESSIONS",
            "optimization_goal": "OFFSITE_CONVERSIONS",
            "targeting": '{"geo_locations":{"countries":["US"]}}',
        },
    )
    assert r.status_code == 200
    listing = await client.get("/act_X/adsets")
    rows = listing.json()["data"]
    match = [x for x in rows if x["id"] == r.json()["id"]][0]
    assert match["targeting"] == {"geo_locations": {"countries": ["US"]}}
    assert match["daily_budget"] == 1000
    assert match["campaign_id"] == cid


@pytest.mark.asyncio
async def test_create_adset_missing_required_returns_meta_error(client):
    r = await client.post("/act_X/adsets", data={"name": "X"})
    assert r.status_code == 400
    assert "error" in r.json()
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/test_adsets.py -v
```

Expected: FAIL.

- [ ] **Step 3: Implement minimal code to pass**

```python
# dtu/routes/adsets.py
from __future__ import annotations

import json
import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from dtu.db import get_conn, iso_now, snowflake
from dtu.parsers import parse_meta_form

router = APIRouter()

REQUIRED = ("name", "campaign_id", "daily_budget", "billing_event", "optimization_goal")


@router.post("/act_{account_id}/adsets")
async def create_adset(
    account_id: str,
    request: Request,
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict[str, str]:
    form = await parse_meta_form(request)
    for k in REQUIRED:
        if k not in form:
            raise HTTPException(status_code=400, detail=f"missing required field: {k}")
    targeting = form.get("targeting", {})
    if isinstance(targeting, str):
        targeting = {}
    aid = snowflake()
    conn.execute(
        "INSERT INTO adsets(id, account_id, campaign_id, name, daily_budget,"
        " billing_event, optimization_goal, bid_strategy, targeting_json, status,"
        " start_time, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            aid,
            f"act_{account_id}",
            str(form["campaign_id"]),
            str(form["name"]),
            int(form["daily_budget"]),
            str(form["billing_event"]),
            str(form["optimization_goal"]),
            str(form.get("bid_strategy", "LOWEST_COST_WITHOUT_CAP")),
            json.dumps(targeting),
            str(form.get("status", "PAUSED")),
            form.get("start_time"),
            iso_now(),
        ),
    )
    return {"id": aid}


@router.get("/act_{account_id}/adsets")
async def list_adsets(
    account_id: str,
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict[str, Any]:
    rows = conn.execute(
        "SELECT * FROM adsets WHERE account_id=? ORDER BY created_at",
        (f"act_{account_id}",),
    ).fetchall()
    data = [
        {
            "id": r["id"],
            "account_id": r["account_id"],
            "campaign_id": r["campaign_id"],
            "name": r["name"],
            "daily_budget": r["daily_budget"],
            "billing_event": r["billing_event"],
            "optimization_goal": r["optimization_goal"],
            "bid_strategy": r["bid_strategy"],
            "targeting": json.loads(r["targeting_json"]),
            "status": r["status"],
            "start_time": r["start_time"],
            "created_time": r["created_at"],
        }
        for r in rows
    ]
    return {"data": data, "paging": {"cursors": {"before": "", "after": ""}}}
```

Modify `dtu/main.py`:

```python
from dtu.routes import adsets as adsets_routes

app.include_router(adsets_routes.router)
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_adsets.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add dtu/routes/adsets.py dtu/main.py tests/test_adsets.py
git commit -m "feat(dtu-core): adsets POST + GET list"
```

---

### Task 8: Implement adcreatives POST + GET list

**Files:**
- Create: `dtu/routes/adcreatives.py`
- Modify: `dtu/main.py`
- Test: `tests/test_adcreatives.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_adcreatives.py
import pytest


@pytest.mark.asyncio
async def test_create_adcreative_with_object_story_spec(client):
    spec = '{"page_id":"P1","link_data":{"link":"https://x.test","message":"hi"}}'
    r = await client.post(
        "/act_X/adcreatives",
        data={"name": "CR1", "object_story_spec": spec},
    )
    assert r.status_code == 200
    cid = r.json()["id"]
    listing = await client.get("/act_X/adcreatives")
    rows = listing.json()["data"]
    match = [x for x in rows if x["id"] == cid][0]
    assert match["object_story_spec"]["page_id"] == "P1"
    assert match["name"] == "CR1"


@pytest.mark.asyncio
async def test_create_adcreative_missing_name_returns_meta_error(client):
    r = await client.post("/act_X/adcreatives", data={"object_story_spec": "{}"})
    assert r.status_code == 400
    assert "error" in r.json()
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/test_adcreatives.py -v
```

Expected: FAIL.

- [ ] **Step 3: Implement minimal code to pass**

```python
# dtu/routes/adcreatives.py
from __future__ import annotations

import json
import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from dtu.db import get_conn, iso_now, snowflake
from dtu.parsers import parse_meta_form

router = APIRouter()


@router.post("/act_{account_id}/adcreatives")
async def create_adcreative(
    account_id: str,
    request: Request,
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict[str, str]:
    form = await parse_meta_form(request)
    if "name" not in form or "object_story_spec" not in form:
        raise HTTPException(status_code=400, detail="name and object_story_spec required")
    spec = form["object_story_spec"]
    if isinstance(spec, str):
        spec = {}
    cid = snowflake()
    link_data = spec.get("link_data", {}) if isinstance(spec, dict) else {}
    body_text = link_data.get("message") if isinstance(link_data, dict) else None
    image_url = link_data.get("picture") if isinstance(link_data, dict) else None
    conn.execute(
        "INSERT INTO adcreatives(id, account_id, name, object_story_spec_json,"
        " image_url, body_text, hook_category, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (cid, f"act_{account_id}", str(form["name"]), json.dumps(spec),
         image_url, body_text, None, iso_now()),
    )
    return {"id": cid}


@router.get("/act_{account_id}/adcreatives")
async def list_adcreatives(
    account_id: str,
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict[str, Any]:
    rows = conn.execute(
        "SELECT * FROM adcreatives WHERE account_id=? ORDER BY created_at",
        (f"act_{account_id}",),
    ).fetchall()
    data = [
        {
            "id": r["id"],
            "account_id": r["account_id"],
            "name": r["name"],
            "object_story_spec": json.loads(r["object_story_spec_json"]),
            "image_url": r["image_url"],
            "body_text": r["body_text"],
            "created_time": r["created_at"],
        }
        for r in rows
    ]
    return {"data": data, "paging": {"cursors": {"before": "", "after": ""}}}
```

Modify `dtu/main.py`:

```python
from dtu.routes import adcreatives as adcreatives_routes

app.include_router(adcreatives_routes.router)
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_adcreatives.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add dtu/routes/adcreatives.py dtu/main.py tests/test_adcreatives.py
git commit -m "feat(dtu-core): adcreatives POST + GET list"
```

---

### Task 9: Implement ads POST + GET list

**Files:**
- Create: `dtu/routes/ads.py`
- Modify: `dtu/main.py`
- Test: `tests/test_ads.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_ads.py
import pytest


@pytest.mark.asyncio
async def test_create_ad_returns_pending_review(client):
    camp = await client.post(
        "/act_X/campaigns", data={"name": "C", "objective": "OUTCOME_SALES"}
    )
    cid = camp.json()["id"]
    aset = await client.post(
        "/act_X/adsets",
        data={
            "name": "AS1", "campaign_id": cid, "daily_budget": "500",
            "billing_event": "IMPRESSIONS", "optimization_goal": "OFFSITE_CONVERSIONS",
            "targeting": '{"geo_locations":{"countries":["US"]}}',
        },
    )
    asid = aset.json()["id"]
    creative = await client.post(
        "/act_X/adcreatives",
        data={"name": "CR1", "object_story_spec": '{"page_id":"P1"}'},
    )
    crid = creative.json()["id"]
    r = await client.post(
        "/act_X/ads",
        data={
            "name": "Ad1",
            "adset_id": asid,
            "creative": f'{{"creative_id":"{crid}"}}',
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["review_status"] == "PENDING_REVIEW"
    listing = await client.get("/act_X/ads")
    rows = listing.json()["data"]
    match = [x for x in rows if x["id"] == body["id"]][0]
    assert match["adset_id"] == asid
    assert match["creative_id"] == crid
    assert match["lifecycle_state"] == "PENDING_REVIEW"


@pytest.mark.asyncio
async def test_create_ad_missing_creative_returns_meta_error(client):
    r = await client.post("/act_X/ads", data={"name": "x", "adset_id": "y"})
    assert r.status_code == 400
    assert "error" in r.json()
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/test_ads.py -v
```

Expected: FAIL.

- [ ] **Step 3: Implement minimal code to pass**

```python
# dtu/routes/ads.py
from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from dtu.db import get_conn, iso_now, snowflake
from dtu.parsers import parse_meta_form

router = APIRouter()


@router.post("/act_{account_id}/ads")
async def create_ad(
    account_id: str,
    request: Request,
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict[str, str]:
    form = await parse_meta_form(request)
    if not form.get("name") or not form.get("adset_id") or "creative" not in form:
        raise HTTPException(status_code=400, detail="name, adset_id, creative required")
    creative = form["creative"]
    if not isinstance(creative, dict) or "creative_id" not in creative:
        raise HTTPException(status_code=400, detail="creative must be {creative_id: ...}")
    aid = snowflake()
    now = iso_now()
    conn.execute(
        "INSERT INTO ads(id, account_id, name, adset_id, creative_id, status,"
        " review_status, review_feedback, lifecycle_state, state_entered_at,"
        " fingerprint, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, 'PENDING_REVIEW', NULL, 'PENDING_REVIEW', ?, NULL, ?)",
        (
            aid,
            f"act_{account_id}",
            str(form["name"]),
            str(form["adset_id"]),
            str(creative["creative_id"]),
            str(form.get("status", "PAUSED")),
            now,
            now,
        ),
    )
    return {"id": aid, "review_status": "PENDING_REVIEW"}


@router.get("/act_{account_id}/ads")
async def list_ads(
    account_id: str,
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict[str, Any]:
    rows = conn.execute(
        "SELECT * FROM ads WHERE account_id=? ORDER BY created_at",
        (f"act_{account_id}",),
    ).fetchall()
    data = [
        {
            "id": r["id"],
            "account_id": r["account_id"],
            "name": r["name"],
            "adset_id": r["adset_id"],
            "creative_id": r["creative_id"],
            "status": r["status"],
            "review_status": r["review_status"],
            "review_feedback": r["review_feedback"],
            "lifecycle_state": r["lifecycle_state"],
            "created_time": r["created_at"],
        }
        for r in rows
    ]
    return {"data": data, "paging": {"cursors": {"before": "", "after": ""}}}
```

Modify `dtu/main.py`:

```python
from dtu.routes import ads as ads_routes

app.include_router(ads_routes.router)
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_ads.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add dtu/routes/ads.py dtu/main.py tests/test_ads.py
git commit -m "feat(dtu-core): ads POST + GET list"
```

---

### Task 10: Implement /seed/peek route

**Files:**
- Create: `dtu/routes/seed_peek.py`
- Modify: `dtu/main.py`
- Test: `tests/test_seed_peek.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_seed_peek.py
import json
import os

import pytest

from dtu.routes import seed_peek as seed_peek_module


@pytest.fixture
def seed_file(tmp_path, monkeypatch):
    path = tmp_path / "seed_ads.json"
    path.write_text(json.dumps([
        {"page_name": "A", "body_text": "x", "hook_category": "transformation",
         "image_path": "i1.jpg", "approx_ctr": 2.4, "approx_roas": 3.1},
        {"page_name": "B", "body_text": "y", "hook_category": "FOMO",
         "image_path": "i2.jpg", "approx_ctr": 1.5, "approx_roas": 2.0},
        {"page_name": "C", "body_text": "z", "hook_category": "transformation",
         "image_path": "i3.jpg", "approx_ctr": 2.0, "approx_roas": 2.5},
    ]))
    monkeypatch.setattr(seed_peek_module, "DEFAULT_SEED_PATH", str(path))
    yield


@pytest.mark.asyncio
async def test_seed_peek_returns_count(client, seed_file):
    r = await client.get("/seed/peek?n=2")
    assert r.status_code == 200
    body = r.json()
    assert "data" in body
    assert len(body["data"]) == 2
    keys = set(body["data"][0].keys())
    assert {"page_name", "body_text", "hook_category", "image_path",
            "approx_ctr", "approx_roas"}.issubset(keys)


@pytest.mark.asyncio
async def test_seed_peek_filters_by_hook(client, seed_file):
    r = await client.get("/seed/peek?n=5&hook=transformation")
    rows = r.json()["data"]
    assert all(x["hook_category"] == "transformation" for x in rows)


@pytest.mark.asyncio
async def test_seed_peek_missing_file_returns_empty(client, tmp_path, monkeypatch):
    monkeypatch.setattr(seed_peek_module, "DEFAULT_SEED_PATH", str(tmp_path / "nope.json"))
    r = await client.get("/seed/peek")
    assert r.status_code == 200
    assert r.json() == {"data": []}
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/test_seed_peek.py -v
```

Expected: FAIL.

- [ ] **Step 3: Implement minimal code to pass**

```python
# dtu/routes/seed_peek.py
from __future__ import annotations

import json
import os
import random
from typing import Any

from fastapi import APIRouter

router = APIRouter()

DEFAULT_SEED_PATH = os.environ.get("SEED_PATH", "seed/seed_ads.json")


@router.get("/seed/peek")
async def seed_peek(n: int = 5, hook: str | None = None) -> dict[str, list[dict[str, Any]]]:
    if not os.path.exists(DEFAULT_SEED_PATH):
        return {"data": []}
    with open(DEFAULT_SEED_PATH) as f:
        raw = json.load(f)
    if not isinstance(raw, list):
        return {"data": []}
    if hook:
        raw = [r for r in raw if r.get("hook_category") == hook]
    random.shuffle(raw)
    out = []
    for r in raw[:n]:
        out.append({
            "page_name": r.get("page_name"),
            "body_text": r.get("body_text"),
            "hook_category": r.get("hook_category"),
            "image_path": r.get("image_path"),
            "approx_ctr": r.get("approx_ctr"),
            "approx_roas": r.get("approx_roas"),
        })
    return {"data": out}
```

Modify `dtu/main.py`:

```python
from dtu.routes import seed_peek as seed_peek_routes

app.include_router(seed_peek_routes.router)
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_seed_peek.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add dtu/routes/seed_peek.py dtu/main.py tests/test_seed_peek.py
git commit -m "feat(dtu-core): /seed/peek read-only route"
```

---

### Task 11: Implement /decision log writer

**Files:**
- Create: `dtu/routes/decision_log.py`
- Modify: `dtu/main.py`
- Test: `tests/test_decision_log.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_decision_log.py
import pytest


@pytest.mark.asyncio
async def test_decision_writes_row(client):
    r = await client.post(
        "/decision",
        json={"action": "kill_ad", "target_id": "120211111111111", "reasoning": "low CTR"},
    )
    assert r.status_code == 200
    body = r.json()
    assert isinstance(body["id"], int)
    assert body["id"] >= 1


@pytest.mark.asyncio
async def test_decision_missing_fields_returns_meta_error(client):
    r = await client.post("/decision", json={"action": "kill_ad"})
    assert r.status_code == 400
    assert "error" in r.json()
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/test_decision_log.py -v
```

Expected: FAIL.

- [ ] **Step 3: Implement minimal code to pass**

```python
# dtu/routes/decision_log.py
from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from dtu.db import get_conn, iso_now

router = APIRouter()


@router.post("/decision")
async def write_decision(
    payload: dict[str, Any],
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict[str, int]:
    action = payload.get("action")
    reasoning = payload.get("reasoning")
    if not action or not reasoning:
        raise HTTPException(status_code=400, detail="action and reasoning required")
    target_id = payload.get("target_id")
    now = iso_now()
    cur = conn.execute(
        "INSERT INTO decision_log(sim_time, action, target_id, reasoning, created_at)"
        " VALUES (?, ?, ?, ?, ?)",
        (now, str(action), str(target_id) if target_id else None, str(reasoning), now),
    )
    return {"id": int(cur.lastrowid)}
```

Modify `dtu/main.py`:

```python
from dtu.routes import decision_log as decision_log_routes

app.include_router(decision_log_routes.router)
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_decision_log.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add dtu/routes/decision_log.py dtu/main.py tests/test_decision_log.py
git commit -m "feat(dtu-core): /decision log writer"
```

---

### Task 12: Implement catchall single-object update route

**Files:**
- Create: `dtu/routes/updates.py`
- Modify: `dtu/main.py`
- Test: `tests/test_updates.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_updates.py
import pytest


async def _make_full_ad(client):
    camp = await client.post(
        "/act_X/campaigns", data={"name": "C", "objective": "OUTCOME_SALES"}
    )
    cid = camp.json()["id"]
    aset = await client.post(
        "/act_X/adsets",
        data={"name": "AS", "campaign_id": cid, "daily_budget": "500",
              "billing_event": "IMPRESSIONS", "optimization_goal": "OFFSITE_CONVERSIONS",
              "targeting": '{"geo_locations":{"countries":["US"]}}'},
    )
    asid = aset.json()["id"]
    cr = await client.post(
        "/act_X/adcreatives",
        data={"name": "CR", "object_story_spec": '{"page_id":"P1"}'},
    )
    crid = cr.json()["id"]
    ad = await client.post(
        "/act_X/ads",
        data={"name": "Ad1", "adset_id": asid, "creative": f'{{"creative_id":"{crid}"}}'},
    )
    return cid, asid, crid, ad.json()["id"]


@pytest.mark.asyncio
async def test_update_campaign_status(client):
    cid, _, _, _ = await _make_full_ad(client)
    r = await client.post(f"/{cid}", data={"status": "ACTIVE", "name": "Renamed"})
    assert r.status_code == 200
    assert r.json() == {"success": True}
    listing = await client.get("/act_X/campaigns")
    row = [c for c in listing.json()["data"] if c["id"] == cid][0]
    assert row["status"] == "ACTIVE"
    assert row["name"] == "Renamed"


@pytest.mark.asyncio
async def test_update_adset_daily_budget(client):
    _, asid, _, _ = await _make_full_ad(client)
    r = await client.post(f"/{asid}", data={"daily_budget": "2000"})
    assert r.status_code == 200
    listing = await client.get("/act_X/adsets")
    row = [x for x in listing.json()["data"] if x["id"] == asid][0]
    assert row["daily_budget"] == 2000


@pytest.mark.asyncio
async def test_update_ad_status(client):
    _, _, _, aid = await _make_full_ad(client)
    r = await client.post(f"/{aid}", data={"status": "PAUSED", "name": "Renamed"})
    assert r.status_code == 200
    listing = await client.get("/act_X/ads")
    row = [x for x in listing.json()["data"] if x["id"] == aid][0]
    assert row["status"] == "PAUSED"
    assert row["name"] == "Renamed"


@pytest.mark.asyncio
async def test_update_unknown_id_returns_meta_404(client):
    r = await client.post("/999999999999999", data={"name": "x"})
    assert r.status_code == 404
    assert "error" in r.json()
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/test_updates.py -v
```

Expected: FAIL.

- [ ] **Step 3: Implement minimal code to pass**

```python
# dtu/routes/updates.py
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request

from dtu.db import get_conn
from dtu.parsers import parse_meta_form

router = APIRouter()

CAMPAIGN_FIELDS = {"name", "status"}
ADSET_FIELDS = {"name", "daily_budget", "status"}
AD_FIELDS = {"name", "status"}


def _find_table(conn: sqlite3.Connection, node_id: str) -> str | None:
    for table in ("campaigns", "adsets", "ads", "adcreatives"):
        row = conn.execute(f"SELECT id FROM {table} WHERE id=?", (node_id,)).fetchone()
        if row:
            return table
    return None


@router.post("/{node_id}")
async def update_node(
    node_id: str,
    request: Request,
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict[str, bool]:
    if not node_id.isdigit():
        raise HTTPException(status_code=404, detail=f"node not found: {node_id}")
    table = _find_table(conn, node_id)
    if table is None:
        raise HTTPException(status_code=404, detail=f"node not found: {node_id}")
    form = await parse_meta_form(request)
    if table == "campaigns":
        allowed = CAMPAIGN_FIELDS
    elif table == "adsets":
        allowed = ADSET_FIELDS
    elif table == "ads":
        allowed = AD_FIELDS
    else:
        allowed = {"name"}
    sets: list[str] = []
    vals: list[object] = []
    for k, v in form.items():
        if k not in allowed:
            continue
        if k == "daily_budget":
            sets.append("daily_budget=?")
            vals.append(int(v))
        else:
            sets.append(f"{k}=?")
            vals.append(str(v))
    if not sets:
        return {"success": True}
    vals.append(node_id)
    conn.execute(f"UPDATE {table} SET {', '.join(sets)} WHERE id=?", vals)
    return {"success": True}
```

Modify `dtu/main.py` — register **last**, after every other router:

```python
from dtu.routes import updates as updates_routes

app.include_router(updates_routes.router)  # MUST be last per SHARED_CONTRACTS §4
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_updates.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add dtu/routes/updates.py dtu/main.py tests/test_updates.py
git commit -m "feat(dtu-core): catchall single-object update route"
```

---

### Task 13: End-to-end round-trip integration test

**Files:**
- Modify: `tests/test_main_integration.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_main_integration.py  (append)
import pytest


@pytest.mark.asyncio
async def test_full_round_trip_campaign_adset_creative_ad(client):
    camp = await client.post(
        "/act_Z/campaigns", data={"name": "Cmp", "objective": "OUTCOME_SALES"}
    )
    cid = camp.json()["id"]
    aset = await client.post(
        "/act_Z/adsets",
        data={
            "name": "AS1", "campaign_id": cid, "daily_budget": "1500",
            "billing_event": "IMPRESSIONS", "optimization_goal": "OFFSITE_CONVERSIONS",
            "targeting": '{"geo_locations":{"countries":["US"]}}',
        },
    )
    asid = aset.json()["id"]
    cr = await client.post(
        "/act_Z/adcreatives",
        data={"name": "CR1", "object_story_spec": '{"page_id":"P1","link_data":{"link":"https://x.test","message":"hello"}}'},
    )
    crid = cr.json()["id"]
    ad = await client.post(
        "/act_Z/ads",
        data={"name": "Ad1", "adset_id": asid, "creative": f'{{"creative_id":"{crid}"}}'},
    )
    aid = ad.json()["id"]
    assert ad.json()["review_status"] == "PENDING_REVIEW"

    for listing_path, the_id in (
        ("/act_Z/campaigns", cid),
        ("/act_Z/adsets", asid),
        ("/act_Z/adcreatives", crid),
        ("/act_Z/ads", aid),
    ):
        r = await client.get(listing_path)
        assert any(x["id"] == the_id for x in r.json()["data"])

    r = await client.post(f"/{cid}", data={"status": "ACTIVE"})
    assert r.json() == {"success": True}
    r = await client.post(f"/{asid}", data={"daily_budget": "3000"})
    assert r.json() == {"success": True}
    r = await client.post(f"/{aid}", data={"status": "PAUSED"})
    assert r.json() == {"success": True}

    final = (await client.get("/act_Z/adsets")).json()["data"]
    assert [x for x in final if x["id"] == asid][0]["daily_budget"] == 3000
```

- [ ] **Step 2: Run test, verify it fails or passes**

```bash
pytest tests/test_main_integration.py -v
```

Expected: PASS (all upstream tasks already implement the behavior). If FAIL, fix the responsible task before continuing.

- [ ] **Step 3: Run the whole suite**

```bash
pytest -v
```

Expected: all tests PASS.

- [ ] **Step 4: Commit**

```bash
git add tests/test_main_integration.py
git commit -m "test(dtu-core): full CRUD round-trip integration"
```

---

## Final acceptance

Verbatim from spec §5 Bundle 2 Acceptance:

1. `curl -X POST -d "name=Test&objective=OUTCOME_SALES" http://localhost:8000/act_X/campaigns` returns `{"id":"<15-digit>"}`
2. `curl -X POST -F 'targeting={"geo_locations":{"countries":["US"]}}' -F "name=AS1" -F "campaign_id=<id>" -F "daily_budget=1000" -F "billing_event=IMPRESSIONS" -F "optimization_goal=OFFSITE_CONVERSIONS" http://localhost:8000/act_X/adsets` returns id, and DB row has `targeting_json` as proper JSON.
3. Round-trip: create campaign → create adset → create creative → create ad → all visible in SQLite.
4. `POST /sim/seed` loads `seed_ads.json` count and returns it. (Acceptance allows empty stub file at this stage; real 30-ad data lands in Bundle 9.)
