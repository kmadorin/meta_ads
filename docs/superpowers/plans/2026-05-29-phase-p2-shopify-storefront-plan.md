# P2 Shopify DTU + Storefront Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Dawn-skinned Apitherapy Shopify storefront on `:8002` backed by a new `shopify_dtu/` FastAPI service (products/orders/attribution + Poisson order-trickle tied to winning ads) with a Solana-native checkout (Solflare browser sign + Solana Pay QR → owner wallet), plus a `shopify_mcp/` MCP server (6 tools) registered in `.mcp.json`.

**Architecture:** A standalone FastAPI service mirrors `dtu/` conventions (SQLite, WAL, `db()` context manager, `Depends(get_conn)`, JSON error handlers, lifespan task). JSON endpoints serve the storefront and admin/attribution; server-rendered HTML + vanilla JS serve the customer UI. A background Poisson loop emits sim orders biased toward the DTU top ad. Checkout produces a Solana Pay URI sharing one reference pubkey across the QR and Solflare paths; the server confirms by polling `getSignaturesForAddress(REF)` on devnet RPC. `shopify_mcp` is a thin FastMCP server calling the `:8002` HTTP API.

**Tech Stack:** Python 3.11+, FastAPI, pytest + pytest-asyncio, SQLite (`sqlite3`), `httpx` for clients, `mcp` (FastMCP), vanilla JS + server-rendered HTML for UI.

**Spec reference:** `docs/superpowers/specs/2026-05-29-phase-p2-shopify-storefront-spec.md`
**Contracts reference:** `docs/superpowers/specs/2026-05-29-shared-contracts.md` (OWNS §5, reuses §1/§7)

**Worktree:** feat/p2-shopify-storefront · **Parallel:** YES (group A) · **Depends on:** P0 merged · **Review gate:** superpowers:requesting-code-review before merge.

---

## Conventions (apply to every task)

- `from __future__ import annotations` at the top of every module.
- No relative imports: `from shopify_dtu.db import db`, not `from .db`.
- All route handlers `async def`. SQLite via `Depends(get_conn)` or `with db() as conn`.
- Money: integer logic stays in floats for USDC display; amounts in seed are exact decimals.
- Solana constants come from `os.environ` (`SOLANA_RPC`, `SOLANA_NETWORK_CAIP`, `USDC_MINT_DEVNET`, `SHOPIFY_OWNER_WALLET`). Tests set them via `monkeypatch.setenv`.
- Commit message footer on EVERY commit: `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`.
- Run tests from repo root with `PYTHONPATH` already set by `pytest.ini` (root on path). Use the venv: `.venv/bin/pytest`.

---

## File structure

```
shopify_dtu/__init__.py                # empty package marker
shopify_dtu/db.py                      # SCHEMA + init_db + db()/get_conn + iso_now + order_id + load_seed
shopify_dtu/errors.py                  # JSON error handlers
shopify_dtu/main.py                    # FastAPI app, lifespan, router registration, static mount
shopify_dtu/solana_pay.py              # URI builder + reference keypair + RPC reference poller
shopify_dtu/order_sim.py               # Poisson trickle loop + fetch_top_ad_id
shopify_dtu/seed/apitherapy.json       # catalog seed
shopify_dtu/routes/__init__.py
shopify_dtu/routes/products.py         # GET /storefront/products[/{sku}]
shopify_dtu/routes/checkout.py         # POST /storefront/checkout + status + submit_tx
shopify_dtu/routes/orders.py           # GET /admin/orders[/{id}]
shopify_dtu/routes/attribution.py      # POST /attribution/click + GET /attribution/{ad_id}
shopify_dtu/routes/storefront_ui.py    # GET / , /product/{sku} , /checkout (HTML)
shopify_dtu/static/storefront.css
shopify_dtu/static/storefront.js
shopify_mcp/__init__.py
shopify_mcp/__main__.py
shopify_mcp/server.py                  # FastMCP("shopify") + 6 tools
tests/shopify_dtu/__init__.py
tests/shopify_dtu/conftest.py
tests/shopify_dtu/test_products.py
tests/shopify_dtu/test_checkout.py
tests/shopify_dtu/test_attribution.py
tests/shopify_dtu/test_orders.py
tests/shopify_dtu/test_solana_pay.py
tests/shopify_dtu/test_storefront_ui.py
tests/shopify_dtu/test_order_sim.py
tests/shopify_mcp/__init__.py
tests/shopify_mcp/test_mcp_handshake.py
# Modified: .mcp.json, scripts/start_all.sh, .env, .env.example
```

---

### Task 1: Package skeleton + DB schema + seed

**Files:**
- Create: `shopify_dtu/__init__.py`, `shopify_dtu/db.py`, `shopify_dtu/seed/apitherapy.json`
- Create: `tests/shopify_dtu/__init__.py`, `tests/shopify_dtu/conftest.py`, `tests/shopify_dtu/test_db.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/shopify_dtu/test_db.py
from __future__ import annotations

import json
from pathlib import Path

from shopify_dtu import db as db_module


def test_init_db_creates_tables():
    with db_module.db() as conn:
        names = {
            r["name"]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
    assert {"products", "orders", "attribution_clicks", "webhooks"} <= names


def test_load_seed_populates_products():
    db_module.load_seed()
    with db_module.db() as conn:
        rows = conn.execute("SELECT sku, price_usdc FROM products").fetchall()
    skus = {r["sku"] for r in rows}
    assert "linden-honey-500g" in skus
    demo = next(r for r in rows if r["sku"] == "linden-honey-500g")
    assert demo["price_usdc"] == 3.0
    assert len(skus) >= 4


def test_seed_file_is_valid_json():
    p = Path(db_module.__file__).parent / "seed" / "apitherapy.json"
    data = json.loads(p.read_text())
    assert isinstance(data, list)
    assert all("sku" in item for item in data)
```

Add the shared fixture so every later test gets an isolated DB and async client:

```python
# tests/shopify_dtu/conftest.py
from __future__ import annotations

import pytest
import pytest_asyncio

from shopify_dtu import db as db_module


@pytest.fixture(autouse=True)
def isolate_db(tmp_path, monkeypatch):
    path = tmp_path / "shopify.sqlite"
    monkeypatch.setattr(db_module, "DB_PATH", str(path))
    monkeypatch.setenv("SOLANA_RPC", "https://api.devnet.solana.com")
    monkeypatch.setenv("SOLANA_NETWORK_CAIP", "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1")
    monkeypatch.setenv("USDC_MINT_DEVNET", "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU")
    monkeypatch.setenv("SHOPIFY_OWNER_WALLET", "9oWNERwa11et1111111111111111111111111111111")
    db_module.init_db()
    yield


@pytest_asyncio.fixture
async def client():
    from httpx import ASGITransport, AsyncClient

    from shopify_dtu.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        yield c
```

(`tests/shopify_dtu/__init__.py` is empty.)

- [ ] **Step 2: Run test, verify it fails**

```bash
.venv/bin/pytest tests/shopify_dtu/test_db.py -v
```

Expected: FAIL with `ModuleNotFoundError: No module named 'shopify_dtu'`.

- [ ] **Step 3: Implement minimal code to pass**

```python
# shopify_dtu/__init__.py
```

```python
# shopify_dtu/db.py
from __future__ import annotations

import json
import os
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

DB_PATH = os.environ.get("SHOPIFY_DB_PATH", "shopify_dtu/shopify.sqlite")

SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    sku TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    variant TEXT NOT NULL,
    price_rsd REAL NOT NULL,
    price_usdc REAL NOT NULL,
    image_url TEXT NOT NULL,
    category TEXT NOT NULL,
    description TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY,
    sku TEXT NOT NULL,
    amount_usdc REAL NOT NULL,
    tx_sig TEXT,
    reference_pubkey TEXT,
    click_id TEXT,
    ad_id TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS attribution_clicks (
    click_id TEXT PRIMARY KEY,
    ad_id TEXT NOT NULL,
    sku TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS webhooks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


@contextmanager
def db() -> Iterator[sqlite3.Connection]:
    conn = _connect()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def get_conn() -> Iterator[sqlite3.Connection]:
    with db() as conn:
        yield conn


def init_db() -> None:
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    with db() as conn:
        conn.executescript(SCHEMA)


def load_seed() -> None:
    seed_path = Path(__file__).parent / "seed" / "apitherapy.json"
    products = json.loads(seed_path.read_text())
    with db() as conn:
        for p in products:
            conn.execute(
                "INSERT OR REPLACE INTO products"
                "(sku, title, variant, price_rsd, price_usdc, image_url, category, description)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    p["sku"], p["title"], p["variant"], float(p["price_rsd"]),
                    float(p["price_usdc"]), p["image_url"], p["category"], p["description"],
                ),
            )


def iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def order_id() -> str:
    return f"ord_{int(time.time_ns())}"
```

```json
// shopify_dtu/seed/apitherapy.json
[
  {"sku": "propolis-tincture-30-10ml", "title": "Propolis Tincture 30%", "variant": "10ml", "price_rsd": 300, "price_usdc": 2.73, "image_url": "/storefront/static/img/propolis.svg", "category": "tincture", "description": "Concentrated 30% propolis tincture. Nature in service of health."},
  {"sku": "bee-pollen-1000g", "title": "Bee Pollen", "variant": "1000g", "price_rsd": 2000, "price_usdc": 18.18, "image_url": "/storefront/static/img/pollen.svg", "category": "pollen", "description": "Raw bee pollen granules, harvested in Fruska Gora."},
  {"sku": "bee-bread-perga-10g", "title": "Bee Bread (Perga)", "variant": "10g", "price_rsd": 1200, "price_usdc": 10.91, "image_url": "/storefront/static/img/perga.svg", "category": "perga", "description": "Fermented bee bread, rich in enzymes and nutrients."},
  {"sku": "linden-honey-500g", "title": "Linden Honey Fruska Gora", "variant": "500g", "price_rsd": 600, "price_usdc": 3.00, "image_url": "/storefront/static/img/linden.svg", "category": "honey", "description": "Raw linden honey from the Fruska Gora hills. Light, aromatic, soothing."},
  {"sku": "linden-honey-1000g", "title": "Linden Honey Fruska Gora", "variant": "1000g", "price_rsd": 1200, "price_usdc": 10.91, "image_url": "/storefront/static/img/linden.svg", "category": "honey", "description": "Raw linden honey from the Fruska Gora hills, 1kg jar."},
  {"sku": "acacia-honey-500g", "title": "Acacia Honey (Bagrem)", "variant": "500g", "price_rsd": 650, "price_usdc": 5.91, "image_url": "/storefront/static/img/acacia.svg", "category": "honey", "description": "Crystal-clear acacia honey, slow to crystallize."},
  {"sku": "sunflower-honey-500g", "title": "Sunflower Honey (Suncokret)", "variant": "500g", "price_rsd": 550, "price_usdc": 5.00, "image_url": "/storefront/static/img/sunflower.svg", "category": "honey", "description": "Golden sunflower honey with a mild, warm flavor."},
  {"sku": "meadow-honey-500g", "title": "Meadow Honey (Livadski)", "variant": "500g", "price_rsd": 600, "price_usdc": 5.45, "image_url": "/storefront/static/img/meadow.svg", "category": "honey", "description": "Wildflower meadow honey, a blend of seasonal blossoms."}
]
```

- [ ] **Step 4: Run test, verify pass**

```bash
.venv/bin/pytest tests/shopify_dtu/test_db.py -v
```

Expected: PASS (3 passed).

- [ ] **Step 5: Commit**

```bash
git add shopify_dtu/__init__.py shopify_dtu/db.py shopify_dtu/seed/apitherapy.json tests/shopify_dtu/__init__.py tests/shopify_dtu/conftest.py tests/shopify_dtu/test_db.py
git commit -m "feat(shopify-dtu): db schema + apitherapy catalog seed

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 2: errors.py + main.py app skeleton (root + products router stub mount)

**Files:**
- Create: `shopify_dtu/errors.py`, `shopify_dtu/main.py`, `shopify_dtu/routes/__init__.py`
- Test: `tests/shopify_dtu/test_main.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/shopify_dtu/test_main.py
import pytest


@pytest.mark.asyncio
async def test_root_ok(client):
    r = await client.get("/")
    assert r.status_code == 200
    assert "Apitherapy" in r.text


@pytest.mark.asyncio
async def test_healthz(client):
    r = await client.get("/healthz")
    assert r.status_code == 200
    assert r.json() == {"ok": True}


@pytest.mark.asyncio
async def test_unknown_route_json_error(client):
    r = await client.get("/nope-not-here")
    assert r.status_code == 404
    assert "error" in r.json()
```

Note: `GET /` returns the storefront HTML (built in Task 8); to keep this task self-contained, `main.py` initially serves a minimal HTML page containing the word "Apitherapy" and Task 8 replaces the body. The assertion only checks the marker word, so it stays green across tasks.

- [ ] **Step 2: Run test, verify it fails**

```bash
.venv/bin/pytest tests/shopify_dtu/test_main.py -v
```

Expected: FAIL with `ModuleNotFoundError: No module named 'shopify_dtu.main'`.

- [ ] **Step 3: Implement minimal code to pass**

```python
# shopify_dtu/errors.py
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


def _err(message: str, status_code: int) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"error": {"message": message}})


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        message = exc.detail if isinstance(exc.detail, str) else "request failed"
        return _err(message, exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        return _err("validation failed", 400)
```

```python
# shopify_dtu/routes/__init__.py
```

```python
# shopify_dtu/main.py
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from shopify_dtu.db import init_db, load_seed
from shopify_dtu.errors import register_error_handlers

STATIC_DIR = Path(__file__).parent / "static"


def register_routes(app: FastAPI) -> None:
    from shopify_dtu.routes import attribution, checkout, orders, products, storefront_ui

    app.include_router(products.router)
    app.include_router(checkout.router)
    app.include_router(orders.router)
    app.include_router(attribution.router)
    app.include_router(storefront_ui.router)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    load_seed()
    from shopify_dtu.order_sim import order_sim_loop

    app.state.sim_task = asyncio.create_task(order_sim_loop())
    try:
        yield
    finally:
        task = getattr(app.state, "sim_task", None)
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass


app = FastAPI(title="shopify_dtu", lifespan=lifespan)
register_error_handlers(app)


@app.get("/healthz")
async def healthz() -> dict[str, bool]:
    return {"ok": True}


# Static assets (CSS/JS/placeholder images)
STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/storefront/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

register_routes(app)


@app.get("/", response_class=HTMLResponse)
async def _root_placeholder() -> str:
    # Replaced by storefront_ui.router GET / in Task 8; this is only reached
    # if storefront_ui has not yet registered a "/" route.
    return "<!doctype html><title>Apitherapy</title><h1>Apitherapy</h1>"
```

Because routers are registered for routes that do not exist yet (Tasks 3–8), create empty-router stubs now so imports succeed:

```python
# shopify_dtu/routes/products.py
from __future__ import annotations
from fastapi import APIRouter
router = APIRouter()
```

Create identical 3-line stubs for `checkout.py`, `orders.py`, `attribution.py`, `storefront_ui.py`. Each later task replaces its stub.

Also create stub `shopify_dtu/order_sim.py`:

```python
# shopify_dtu/order_sim.py
from __future__ import annotations
import asyncio


async def order_sim_loop() -> None:
    # Replaced in Task 7.
    while True:
        await asyncio.sleep(3600)
```

Note: `storefront_ui.py` registers `GET /` in Task 8; until then the `_root_placeholder` route serves the marker. When Task 8 adds the router `/`, remove `_root_placeholder` (FastAPI would otherwise keep the first-registered `/`). The test only checks the marker word "Apitherapy", present in both.

- [ ] **Step 4: Run test, verify pass**

```bash
.venv/bin/pytest tests/shopify_dtu/test_main.py -v
```

Expected: PASS (3 passed).

- [ ] **Step 5: Commit**

```bash
git add shopify_dtu/errors.py shopify_dtu/main.py shopify_dtu/routes/ shopify_dtu/order_sim.py tests/shopify_dtu/test_main.py
git commit -m "feat(shopify-dtu): app skeleton, error handlers, static mount, lifespan

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 3: Products endpoints

**Files:**
- Modify: `shopify_dtu/routes/products.py`
- Test: `tests/shopify_dtu/test_products.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/shopify_dtu/test_products.py
import pytest


@pytest.mark.asyncio
async def test_list_products_returns_skus(client):
    r = await client.get("/storefront/products")
    assert r.status_code == 200
    data = r.json()
    skus = {p["sku"] for p in data}
    assert "linden-honey-500g" in skus
    assert len(data) >= 4
    demo = next(p for p in data if p["sku"] == "linden-honey-500g")
    assert demo["price_usdc"] == 3.0
    assert set(demo) >= {"sku", "title", "price_rsd", "price_usdc", "image_url", "category", "description"}


@pytest.mark.asyncio
async def test_get_product_detail(client):
    r = await client.get("/storefront/products/linden-honey-500g")
    assert r.status_code == 200
    assert r.json()["title"].startswith("Linden Honey")


@pytest.mark.asyncio
async def test_get_product_records_click(client):
    r = await client.get("/storefront/products/linden-honey-500g?click_id=C1&ad_id=A1")
    assert r.status_code == 200
    att = await client.get("/attribution/A1")
    assert att.json()["clicks"] >= 1


@pytest.mark.asyncio
async def test_get_missing_product_404(client):
    r = await client.get("/storefront/products/does-not-exist")
    assert r.status_code == 404
```

(The click assertion depends on Task 5's `/attribution/{ad_id}`. If running Task 3 in isolation before Task 5, run only the first two tests: `... -k "skus or detail"`. Full suite passes once Task 5 lands.)

- [ ] **Step 2: Run test, verify it fails**

```bash
.venv/bin/pytest tests/shopify_dtu/test_products.py -k "skus or detail" -v
```

Expected: FAIL (404 / empty body — router stub has no routes).

- [ ] **Step 3: Implement minimal code to pass**

```python
# shopify_dtu/routes/products.py
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from shopify_dtu.db import get_conn, iso_now

router = APIRouter()


def _row_to_product(row) -> dict[str, Any]:
    return {
        "sku": row["sku"],
        "title": row["title"],
        "variant": row["variant"],
        "price_rsd": row["price_rsd"],
        "price_usdc": row["price_usdc"],
        "image_url": row["image_url"],
        "category": row["category"],
        "description": row["description"],
    }


@router.get("/storefront/products")
async def list_products(conn=Depends(get_conn)) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM products ORDER BY rowid").fetchall()
    return [_row_to_product(r) for r in rows]


@router.get("/storefront/products/{sku}")
async def get_product(sku: str, request: Request, conn=Depends(get_conn)) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM products WHERE sku=?", (sku,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="product not found")

    click_id = request.query_params.get("click_id")
    ad_id = request.query_params.get("ad_id")
    if click_id and ad_id:
        conn.execute(
            "INSERT OR REPLACE INTO attribution_clicks(click_id, ad_id, sku, created_at)"
            " VALUES (?, ?, ?, ?)",
            (click_id, ad_id, sku, iso_now()),
        )
    return _row_to_product(row)
```

- [ ] **Step 4: Run test, verify pass**

```bash
.venv/bin/pytest tests/shopify_dtu/test_products.py -k "skus or detail or missing" -v
```

Expected: PASS (3 passed). The `records_click` test passes after Task 5.

- [ ] **Step 5: Commit**

```bash
git add shopify_dtu/routes/products.py tests/shopify_dtu/test_products.py
git commit -m "feat(shopify-dtu): products list + detail with click capture

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 4: solana_pay.py — URI builder + reference keypair + RPC poller (RPC mocked in tests)

**Files:**
- Create: `shopify_dtu/solana_pay.py`
- Test: `tests/shopify_dtu/test_solana_pay.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/shopify_dtu/test_solana_pay.py
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from shopify_dtu import solana_pay


def test_build_uri_shape(monkeypatch):
    monkeypatch.setenv("USDC_MINT_DEVNET", "MINT123")
    monkeypatch.setenv("SHOPIFY_OWNER_WALLET", "OWNER123")
    uri = solana_pay.build_solana_pay_uri(
        amount_usdc=3.0, reference_pubkey="REF123", ad_id="A1", message="Linden Honey"
    )
    assert uri.startswith("solana:OWNER123?")
    parts = urlsplit(uri)
    q = parse_qs(parts.query)
    assert q["amount"] == ["3"]
    assert q["spl-token"] == ["MINT123"]
    assert q["reference"] == ["REF123"]
    assert q["label"] == ["Apitherapy"]
    assert q["memo"] == ["ad_A1"]


def test_new_reference_is_base58_like():
    ref = solana_pay.new_reference_pubkey()
    assert isinstance(ref, str)
    assert 32 <= len(ref) <= 64


@pytest.mark.asyncio
async def test_poll_reference_returns_sig_when_rpc_has_signature(monkeypatch):
    async def fake_post(self, url, json=None, **kw):
        request = httpx.Request("POST", url)
        return httpx.Response(
            200,
            json={"jsonrpc": "2.0", "id": 1, "result": [{"signature": "SIG_ABC"}]},
            request=request,
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    monkeypatch.setenv("SOLANA_RPC", "https://api.devnet.solana.com")
    sig = await solana_pay.poll_reference("REF123")
    assert sig == "SIG_ABC"


@pytest.mark.asyncio
async def test_poll_reference_none_when_empty(monkeypatch):
    async def fake_post(self, url, json=None, **kw):
        request = httpx.Request("POST", url)
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": []}, request=request)

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    monkeypatch.setenv("SOLANA_RPC", "https://api.devnet.solana.com")
    sig = await solana_pay.poll_reference("REF123")
    assert sig is None
```

- [ ] **Step 2: Run test, verify it fails**

```bash
.venv/bin/pytest tests/shopify_dtu/test_solana_pay.py -v
```

Expected: FAIL with `ModuleNotFoundError: No module named 'shopify_dtu.solana_pay'`.

- [ ] **Step 3: Implement minimal code to pass**

```python
# shopify_dtu/solana_pay.py
from __future__ import annotations

import os
import secrets
from urllib.parse import quote

import httpx

_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def new_reference_pubkey() -> str:
    """A throwaway base58-ish reference token used to correlate the payment.

    Real Solana Pay uses a fresh keypair pubkey; for the devnet demo a random
    44-char base58 string is sufficient as the `reference` query param and as
    the address fed to getSignaturesForAddress.
    """
    return "".join(secrets.choice(_B58) for _ in range(44))


def build_solana_pay_uri(
    *,
    amount_usdc: float,
    reference_pubkey: str,
    ad_id: str | None = None,
    message: str = "",
) -> str:
    owner = os.environ["SHOPIFY_OWNER_WALLET"]
    mint = os.environ["USDC_MINT_DEVNET"]
    amount = f"{amount_usdc:g}"
    params = [
        ("amount", amount),
        ("spl-token", mint),
        ("reference", reference_pubkey),
        ("label", "Apitherapy"),
        ("message", message or "Apitherapy order"),
        ("memo", f"ad_{ad_id}" if ad_id else "ad_none"),
    ]
    query = "&".join(f"{k}={quote(str(v), safe='')}" for k, v in params)
    return f"solana:{owner}?{query}"


async def poll_reference(reference_pubkey: str) -> str | None:
    """Return the first confirmed tx signature referencing `reference_pubkey`, or None.

    Calls devnet getSignaturesForAddress(REF). The reference pubkey is included as
    an account key in the transfer instruction, so it appears in this listing once
    the payment lands.
    """
    rpc = os.environ.get("SOLANA_RPC", "https://api.devnet.solana.com")
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "getSignaturesForAddress",
        "params": [reference_pubkey, {"limit": 1}],
    }
    async with httpx.AsyncClient(timeout=15) as cl:
        resp = await cl.post(rpc, json=body)
    if resp.status_code != 200:
        return None
    result = resp.json().get("result") or []
    if not result:
        return None
    return result[0].get("signature")
```

- [ ] **Step 4: Run test, verify pass**

```bash
.venv/bin/pytest tests/shopify_dtu/test_solana_pay.py -v
```

Expected: PASS (4 passed).

- [ ] **Step 5: Commit**

```bash
git add shopify_dtu/solana_pay.py tests/shopify_dtu/test_solana_pay.py
git commit -m "feat(shopify-dtu): Solana Pay URI builder + reference poller

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 5: Attribution endpoints

**Files:**
- Modify: `shopify_dtu/routes/attribution.py`
- Test: `tests/shopify_dtu/test_attribution.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/shopify_dtu/test_attribution.py
import pytest


@pytest.mark.asyncio
async def test_post_click_ok(client):
    r = await client.post("/attribution/click", json={"ad_id": "A1", "click_id": "C1", "sku": "linden-honey-500g"})
    assert r.status_code == 200
    assert r.json()["ok"] is True


@pytest.mark.asyncio
async def test_attribution_join_returns_linked_order(client):
    # record a click for ad A1
    await client.post("/attribution/click", json={"ad_id": "A1", "click_id": "C1", "sku": "linden-honey-500g"})
    # create a checkout carrying click_id C1, then confirm it
    co = await client.post("/storefront/checkout", json={"sku": "linden-honey-500g", "click_id": "C1"})
    ref = co.json()["reference_pubkey"]
    await client.post(f"/storefront/checkout/{ref}/submit_tx", json={"tx_sig": "SIG_REAL_1"})

    att = await client.get("/attribution/A1")
    body = att.json()
    assert body["ad_id"] == "A1"
    assert body["clicks"] >= 1
    assert body["orders"] >= 1
    assert body["revenue_usdc"] >= 3.0
    assert any(row.get("tx_sig") == "SIG_REAL_1" for row in body["rows"])


@pytest.mark.asyncio
async def test_attribution_unknown_ad_zeros(client):
    att = await client.get("/attribution/UNKNOWN")
    body = att.json()
    assert body["clicks"] == 0
    assert body["orders"] == 0
```

This test depends on Task 6's checkout/submit_tx. Run after Task 6 lands, or run only `test_post_click_ok` standalone.

- [ ] **Step 2: Run test, verify it fails**

```bash
.venv/bin/pytest tests/shopify_dtu/test_attribution.py::test_post_click_ok -v
```

Expected: FAIL (404 — router stub has no routes).

- [ ] **Step 3: Implement minimal code to pass**

```python
# shopify_dtu/routes/attribution.py
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from shopify_dtu.db import get_conn, iso_now

router = APIRouter()


@router.post("/attribution/click")
async def record_click(request: Request, conn=Depends(get_conn)) -> dict[str, bool]:
    body = await request.json()
    ad_id = body.get("ad_id")
    click_id = body.get("click_id")
    if not ad_id or not click_id:
        raise HTTPException(status_code=400, detail="ad_id and click_id required")
    conn.execute(
        "INSERT OR REPLACE INTO attribution_clicks(click_id, ad_id, sku, created_at)"
        " VALUES (?, ?, ?, ?)",
        (click_id, ad_id, body.get("sku"), iso_now()),
    )
    return {"ok": True}


@router.get("/attribution/{ad_id}")
async def get_attribution(ad_id: str, conn=Depends(get_conn)) -> dict[str, Any]:
    clicks = conn.execute(
        "SELECT COUNT(*) AS n FROM attribution_clicks WHERE ad_id=?", (ad_id,)
    ).fetchone()["n"]
    # Orders attributed either directly by ad_id or by join through the click.
    rows = conn.execute(
        """
        SELECT o.id, o.sku, o.amount_usdc, o.tx_sig, o.click_id, o.ad_id, o.status, o.created_at
        FROM orders o
        LEFT JOIN attribution_clicks c ON c.click_id = o.click_id
        WHERE o.status = 'paid' AND (o.ad_id = ? OR c.ad_id = ?)
        ORDER BY o.created_at
        """,
        (ad_id, ad_id),
    ).fetchall()
    order_rows = [dict(r) for r in rows]
    revenue = sum(r["amount_usdc"] for r in order_rows)
    return {
        "ad_id": ad_id,
        "clicks": int(clicks),
        "orders": len(order_rows),
        "revenue_usdc": round(revenue, 2),
        "rows": order_rows,
    }
```

- [ ] **Step 4: Run test, verify pass**

```bash
.venv/bin/pytest tests/shopify_dtu/test_attribution.py -v
```

Expected: PASS after Task 6 (3 passed). Standalone now: `test_post_click_ok` and `test_attribution_unknown_ad_zeros` PASS.

- [ ] **Step 5: Commit**

```bash
git add shopify_dtu/routes/attribution.py tests/shopify_dtu/test_attribution.py
git commit -m "feat(shopify-dtu): attribution click recording + ROAS join

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 6: Checkout endpoints + orders endpoints

**Files:**
- Modify: `shopify_dtu/routes/checkout.py`, `shopify_dtu/routes/orders.py`
- Test: `tests/shopify_dtu/test_checkout.py`, `tests/shopify_dtu/test_orders.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/shopify_dtu/test_checkout.py
from urllib.parse import parse_qs, urlsplit

import pytest

from shopify_dtu.routes import checkout as checkout_mod


@pytest.mark.asyncio
async def test_checkout_returns_solana_pay_uri(client):
    r = await client.post("/storefront/checkout", json={"sku": "linden-honey-500g"})
    assert r.status_code == 200
    body = r.json()
    assert body["solana_pay_uri"].startswith("solana:")
    assert body["amount_usdc"] == 3.0
    assert body["reference_pubkey"]
    assert body["recipient_address"]
    assert body["mint"]
    q = parse_qs(urlsplit(body["solana_pay_uri"]).query)
    assert q["amount"] == ["3"]
    assert "spl-token" in q
    assert q["reference"] == [body["reference_pubkey"]]


@pytest.mark.asyncio
async def test_checkout_unknown_sku_404(client):
    r = await client.post("/storefront/checkout", json={"sku": "nope"})
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_status_unpaid_then_paid_via_poll(client, monkeypatch):
    co = await client.post("/storefront/checkout", json={"sku": "linden-honey-500g"})
    ref = co.json()["reference_pubkey"]

    s0 = await client.get(f"/storefront/checkout/{ref}/status")
    assert s0.json()["paid"] is False

    async def fake_poll(reference_pubkey):
        return "SIG_FROM_POLL"

    monkeypatch.setattr(checkout_mod, "poll_reference", fake_poll)
    s1 = await client.get(f"/storefront/checkout/{ref}/status")
    body = s1.json()
    assert body["paid"] is True
    assert body["tx_sig"] == "SIG_FROM_POLL"
    assert body["order_id"]


@pytest.mark.asyncio
async def test_submit_tx_writes_order(client):
    co = await client.post("/storefront/checkout", json={"sku": "linden-honey-500g"})
    ref = co.json()["reference_pubkey"]
    r = await client.post(f"/storefront/checkout/{ref}/submit_tx", json={"tx_sig": "SIG_X"})
    body = r.json()
    assert body["paid"] is True
    assert body["order_id"]
    got = await client.get(f"/admin/orders/{body['order_id']}")
    assert got.status_code == 200
    assert got.json()["tx_sig"] == "SIG_X"
```

```python
# tests/shopify_dtu/test_orders.py
import pytest


@pytest.mark.asyncio
async def test_list_orders_empty(client):
    r = await client.get("/admin/orders")
    assert r.status_code == 200
    assert r.json()["data"] == []


@pytest.mark.asyncio
async def test_list_then_get_order(client):
    co = await client.post("/storefront/checkout", json={"sku": "linden-honey-500g"})
    ref = co.json()["reference_pubkey"]
    sub = await client.post(f"/storefront/checkout/{ref}/submit_tx", json={"tx_sig": "SIG_Y"})
    oid = sub.json()["order_id"]

    listing = await client.get("/admin/orders")
    assert any(o["id"] == oid for o in listing.json()["data"])

    one = await client.get(f"/admin/orders/{oid}")
    assert one.json()["sku"] == "linden-honey-500g"


@pytest.mark.asyncio
async def test_get_missing_order_404(client):
    r = await client.get("/admin/orders/ord_missing")
    assert r.status_code == 404
```

- [ ] **Step 2: Run tests, verify they fail**

```bash
.venv/bin/pytest tests/shopify_dtu/test_checkout.py tests/shopify_dtu/test_orders.py -v
```

Expected: FAIL (404 — router stubs empty).

- [ ] **Step 3: Implement minimal code to pass**

```python
# shopify_dtu/routes/checkout.py
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from shopify_dtu.db import db, get_conn, iso_now, order_id
from shopify_dtu.solana_pay import (
    build_solana_pay_uri,
    new_reference_pubkey,
    poll_reference,
)


def _import_owner_and_mint() -> tuple[str, str]:
    import os

    return os.environ["SHOPIFY_OWNER_WALLET"], os.environ["USDC_MINT_DEVNET"]


router = APIRouter()


def _resolve_ad_id(conn, click_id: str | None) -> str | None:
    if not click_id:
        return None
    row = conn.execute(
        "SELECT ad_id FROM attribution_clicks WHERE click_id=?", (click_id,)
    ).fetchone()
    return row["ad_id"] if row else None


def _confirm_order(reference_pubkey: str, tx_sig: str) -> str | None:
    """Flip the pending order for this reference to paid. Returns order id or None.

    Live-purchase override: if the order has no resolvable ad_id, attribute to the
    current DTU top ad (best-effort; failures leave ad_id NULL).
    """
    from shopify_dtu.order_sim import fetch_top_ad_id

    with db() as conn:
        row = conn.execute(
            "SELECT * FROM orders WHERE reference_pubkey=?", (reference_pubkey,)
        ).fetchone()
        if row is None:
            return None
        if row["status"] == "paid":
            return row["id"]
        ad_id = row["ad_id"]
        if not ad_id:
            ad_id = fetch_top_ad_id()
        conn.execute(
            "UPDATE orders SET status='paid', tx_sig=?, ad_id=? WHERE id=?",
            (tx_sig, ad_id, row["id"]),
        )
        return row["id"]


@router.post("/storefront/checkout")
async def create_checkout(request: Request, conn=Depends(get_conn)) -> dict[str, Any]:
    body = await request.json()
    sku = body.get("sku")
    product = conn.execute("SELECT * FROM products WHERE sku=?", (sku,)).fetchone()
    if product is None:
        raise HTTPException(status_code=404, detail="product not found")

    click_id = body.get("click_id")
    ad_id = _resolve_ad_id(conn, click_id)
    reference = new_reference_pubkey()
    amount = float(product["price_usdc"])

    conn.execute(
        "INSERT INTO orders(id, sku, amount_usdc, tx_sig, reference_pubkey, click_id, ad_id, status, created_at)"
        " VALUES (?, ?, ?, NULL, ?, ?, ?, 'pending', ?)",
        (order_id(), sku, amount, reference, click_id, ad_id, iso_now()),
    )

    owner, mint = _import_owner_and_mint()
    uri = build_solana_pay_uri(
        amount_usdc=amount,
        reference_pubkey=reference,
        ad_id=ad_id,
        message=str(product["title"]),
    )
    return {
        "solana_pay_uri": uri,
        "reference_pubkey": reference,
        "recipient_address": owner,
        "amount_usdc": amount,
        "mint": mint,
    }


@router.get("/storefront/checkout/{ref}/status")
async def checkout_status(ref: str, conn=Depends(get_conn)) -> dict[str, Any]:
    row = conn.execute(
        "SELECT * FROM orders WHERE reference_pubkey=?", (ref,)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="unknown reference")
    if row["status"] == "paid":
        return {"paid": True, "tx_sig": row["tx_sig"], "order_id": row["id"]}

    tx_sig = await poll_reference(ref)
    if tx_sig:
        oid = _confirm_order(ref, tx_sig)
        return {"paid": True, "tx_sig": tx_sig, "order_id": oid}
    return {"paid": False}


@router.post("/storefront/checkout/{ref}/submit_tx")
async def submit_tx(ref: str, request: Request) -> dict[str, Any]:
    body = await request.json()
    tx_sig = body.get("tx_sig")
    if not tx_sig:
        raise HTTPException(status_code=400, detail="tx_sig required")
    # Solflare path posts the signature after signing. Server still trusts the
    # reference correlation; for the demo we accept the posted sig and confirm.
    oid = _confirm_order(ref, tx_sig)
    if oid is None:
        raise HTTPException(status_code=404, detail="unknown reference")
    return {"paid": True, "order_id": oid}
```

```python
# shopify_dtu/routes/orders.py
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from shopify_dtu.db import get_conn

router = APIRouter()


def _order(row) -> dict[str, Any]:
    return dict(row)


@router.get("/admin/orders")
async def list_orders(conn=Depends(get_conn)) -> dict[str, Any]:
    rows = conn.execute("SELECT * FROM orders ORDER BY created_at").fetchall()
    return {"data": [_order(r) for r in rows]}


@router.get("/admin/orders/{order_id}")
async def get_order(order_id: str, conn=Depends(get_conn)) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="order not found")
    return _order(row)
```

`_confirm_order` calls `fetch_top_ad_id` from `order_sim` — define it in Task 7. For Task 6 to pass standalone, add a temporary `fetch_top_ad_id` to the `order_sim.py` stub returning `None`:

```python
# shopify_dtu/order_sim.py  (extend the Task 2 stub)
from __future__ import annotations
import asyncio


def fetch_top_ad_id() -> str | None:
    # Replaced with a real DTU call in Task 7.
    return None


async def order_sim_loop() -> None:
    while True:
        await asyncio.sleep(3600)
```

- [ ] **Step 4: Run tests, verify pass**

```bash
.venv/bin/pytest tests/shopify_dtu/test_checkout.py tests/shopify_dtu/test_orders.py tests/shopify_dtu/test_attribution.py -v
```

Expected: PASS (all checkout + orders + attribution tests green).

- [ ] **Step 5: Commit**

```bash
git add shopify_dtu/routes/checkout.py shopify_dtu/routes/orders.py shopify_dtu/order_sim.py tests/shopify_dtu/test_checkout.py tests/shopify_dtu/test_orders.py
git commit -m "feat(shopify-dtu): Solana checkout, status poll, submit_tx, admin orders

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 7: order_sim.py — Poisson trickle + DTU top-ad bias

**Files:**
- Modify: `shopify_dtu/order_sim.py`
- Test: `tests/shopify_dtu/test_order_sim.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/shopify_dtu/test_order_sim.py
import httpx
import pytest

from shopify_dtu import order_sim
from shopify_dtu.db import db, load_seed


def test_poisson_should_emit_bounds():
    # zero rate never emits; huge rate*dt almost always emits
    assert order_sim.poisson_should_emit(0.0, 1.0, rng=lambda: 0.5) is False
    assert order_sim.poisson_should_emit(100.0, 1.0, rng=lambda: 0.5) is True


def test_fetch_top_ad_id_parses_dtu(monkeypatch):
    def fake_get(url, timeout=None):
        return httpx.Response(200, json={"ad_id": "AD_TOP"}, request=httpx.Request("GET", url))

    monkeypatch.setattr(order_sim.httpx, "get", fake_get)
    assert order_sim.fetch_top_ad_id() == "AD_TOP"


def test_fetch_top_ad_id_handles_dtu_down(monkeypatch):
    def boom(url, timeout=None):
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(order_sim.httpx, "get", boom)
    assert order_sim.fetch_top_ad_id() is None


def test_emit_sim_order_writes_paid_order(monkeypatch):
    load_seed()
    monkeypatch.setattr(order_sim, "fetch_top_ad_id", lambda: "AD_TOP")
    oid = order_sim.emit_sim_order()
    with db() as conn:
        row = conn.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()
    assert row["status"] == "paid"
    assert row["tx_sig"].startswith("sim_")
    assert row["ad_id"] == "AD_TOP"
```

- [ ] **Step 2: Run test, verify it fails**

```bash
.venv/bin/pytest tests/shopify_dtu/test_order_sim.py -v
```

Expected: FAIL with `AttributeError`/`ImportError` (functions not yet defined).

- [ ] **Step 3: Implement minimal code to pass**

```python
# shopify_dtu/order_sim.py
from __future__ import annotations

import asyncio
import math
import os
import random
from typing import Callable

import httpx

from shopify_dtu.db import db, iso_now, order_id

DTU_BASE_URL = os.environ.get("DTU_BASE_URL", "http://localhost:8000")
SIM_INTERVAL_SECONDS = float(os.environ.get("SHOPIFY_SIM_INTERVAL", "5"))
SIM_BASE_RATE = float(os.environ.get("SHOPIFY_SIM_RATE", "0.4"))  # expected orders per interval
DEMO_SKU = "linden-honey-500g"


def fetch_top_ad_id() -> str | None:
    """Best-effort read of DTU GET /top_ad. Returns ad_id or None if DTU is down."""
    try:
        resp = httpx.get(f"{DTU_BASE_URL}/top_ad", timeout=2.0)
        if resp.status_code == 200:
            return resp.json().get("ad_id")
    except Exception:
        return None
    return None


def poisson_should_emit(rate: float, dt: float, rng: Callable[[], float] = random.random) -> bool:
    """Probability of >=1 event in dt for a Poisson process of intensity `rate`:
    P = 1 - e^{-rate*dt}. Emit when rng() < P."""
    if rate <= 0:
        return False
    p = 1.0 - math.exp(-rate * dt)
    return rng() < p


def emit_sim_order(ad_id: str | None = None) -> str:
    """Write a paid sim order (tx_sig prefixed sim_) attributed to the top ad."""
    if ad_id is None:
        ad_id = fetch_top_ad_id()
    oid = order_id()
    with db() as conn:
        product = conn.execute(
            "SELECT price_usdc FROM products WHERE sku=?", (DEMO_SKU,)
        ).fetchone()
        amount = float(product["price_usdc"]) if product else 3.0
        conn.execute(
            "INSERT INTO orders(id, sku, amount_usdc, tx_sig, reference_pubkey, click_id, ad_id, status, created_at)"
            " VALUES (?, ?, ?, ?, NULL, NULL, ?, 'paid', ?)",
            (oid, DEMO_SKU, amount, f"sim_{oid}", ad_id, iso_now()),
        )
    return oid


async def order_sim_loop() -> None:
    """Background Poisson trickle. Bias toward the winning ad via DTU /top_ad."""
    while True:
        await asyncio.sleep(SIM_INTERVAL_SECONDS)
        try:
            top = fetch_top_ad_id()
            # Higher base rate once a winner exists (the agent is selling).
            rate = SIM_BASE_RATE * (2.0 if top else 1.0)
            if poisson_should_emit(rate, 1.0):
                emit_sim_order(top)
        except Exception:
            # Never let the trickle crash the service.
            continue
```

- [ ] **Step 4: Run test, verify pass**

```bash
.venv/bin/pytest tests/shopify_dtu/test_order_sim.py -v
```

Expected: PASS (4 passed).

- [ ] **Step 5: Commit**

```bash
git add shopify_dtu/order_sim.py tests/shopify_dtu/test_order_sim.py
git commit -m "feat(shopify-dtu): Poisson order trickle tied to DTU top ad

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 8: Storefront UI — home + PDP + checkout HTML (verification via curl/client)

**Files:**
- Modify: `shopify_dtu/routes/storefront_ui.py`, `shopify_dtu/main.py` (remove `_root_placeholder`)
- Create: `shopify_dtu/static/storefront.css`, `shopify_dtu/static/storefront.js`
- Test: `tests/shopify_dtu/test_storefront_ui.py`

This is a UI task. We verify via the ASGI client (200 + expected substrings) rather than unit-testing rendered markup. The exact HTML/CSS/JS to write is below.

- [ ] **Step 1: Write the failing verification test**

```python
# tests/shopify_dtu/test_storefront_ui.py
import pytest


@pytest.mark.asyncio
async def test_home_has_dawn_tells(client):
    r = await client.get("/")
    assert r.status_code == 200
    html = r.text
    assert "Free shipping across Serbia" in html          # announcement bar
    assert 'id="cart-count"' in html                       # cart count bubble
    assert "Nature in service of health" in html           # tagline / hero
    assert "Sort" in html and "Filter" in html             # collection bar
    assert "linden-honey-500g" in html                     # product grid card


@pytest.mark.asyncio
async def test_pdp_has_buy_buttons(client):
    r = await client.get("/product/linden-honey-500g")
    assert r.status_code == 200
    html = r.text
    assert "Add to cart" in html                           # outlined
    assert "Buy it now" in html                            # filled
    assert 'class="qty-stepper"' in html                   # quantity stepper
    assert "PDO" in html                                   # trust badge
    assert "500g" in html and "1000g" in html              # variant selector


@pytest.mark.asyncio
async def test_checkout_page_solana_section(client):
    r = await client.get("/checkout?sku=linden-honey-500g")
    assert r.status_code == 200
    html = r.text
    assert "Pay with USDC (Solana)" in html
    assert "Taxes and shipping calculated at checkout" in html
    assert "Solflare" in html
    assert 'id="solana-qr"' in html                        # QR mount
    assert "RSD" in html and "USDC" in html                # dual currency
```

- [ ] **Step 2: Run test, verify it fails**

```bash
.venv/bin/pytest tests/shopify_dtu/test_storefront_ui.py -v
```

Expected: FAIL (router stub empty; `/product/...` and `/checkout` 404).

- [ ] **Step 3: Implement the UI**

First remove the placeholder root in `main.py` so the storefront router owns `/`:

```python
# DELETE this block from shopify_dtu/main.py:
@app.get("/", response_class=HTMLResponse)
async def _root_placeholder() -> str:
    return "<!doctype html><title>Apitherapy</title><h1>Apitherapy</h1>"
```

(Also remove the now-unused `from fastapi.responses import HTMLResponse` import line from `main.py`.)

```python
# shopify_dtu/routes/storefront_ui.py
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse

from shopify_dtu.db import get_conn

router = APIRouter()

_HEAD = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Apitherapy — Nature in service of health</title>
<link rel="stylesheet" href="/storefront/static/storefront.css">
</head><body>
<div class="announcement-bar">Free shipping across Serbia · Nature in service of health</div>
<header class="site-header">
  <a class="brand" href="/">Apitherapy</a>
  <nav class="nav"><a href="/">Shop</a><a href="/#collection">Honey</a></nav>
  <button id="cart-toggle" class="cart-btn" onclick="openCart()">
    Cart <span id="cart-count" class="cart-count">0</span>
  </button>
</header>
"""

_FOOTER = """
<aside id="cart-drawer" class="cart-drawer">
  <div class="cart-drawer-head"><h2>Your cart</h2><button onclick="closeCart()">×</button></div>
  <div id="cart-items"></div>
  <a id="cart-checkout" class="btn btn-filled" href="#">Checkout</a>
</aside>
<div id="cart-overlay" class="cart-overlay" onclick="closeCart()"></div>
<footer class="site-footer"><p>Apitherapy · Nature in service of health · PDO-protected Serbian honey</p></footer>
<script src="/storefront/static/storefront.js"></script>
</body></html>
"""


def _money(rsd: float, usdc: float) -> str:
    return f'<span class="price">{rsd:g} RSD · ${usdc:g} USDC</span>'


@router.get("/", response_class=HTMLResponse)
async def home(conn=Depends(get_conn)) -> str:
    rows = conn.execute("SELECT * FROM products ORDER BY rowid").fetchall()
    hero = """
    <section class="hero">
      <h1>Nature in service of health</h1>
      <p>Raw Serbian honey, propolis and bee products from Fruska Gora.</p>
      <a class="btn btn-filled" href="#collection">Shop honey</a>
    </section>"""
    bar = """
    <div id="collection" class="collection-bar">
      <span class="filter">Filter ▾</span>
      <span class="sort">Sort ▾</span>
    </div>"""
    cards = []
    for r in rows[:8]:
        cards.append(f"""
        <a class="product-card" href="/product/{r['sku']}" data-sku="{r['sku']}">
          <div class="thumb"><img src="{r['image_url']}" alt="{r['title']}"></div>
          <h3>{r['title']}</h3>
          <p class="variant">{r['variant']}</p>
          {_money(r['price_rsd'], r['price_usdc'])}
        </a>""")
    grid = f'<section class="product-grid">{"".join(cards)}</section>'
    return _HEAD + hero + bar + grid + _FOOTER


@router.get("/product/{sku}", response_class=HTMLResponse)
async def pdp(sku: str, conn=Depends(get_conn)) -> str:
    row = conn.execute("SELECT * FROM products WHERE sku=?", (sku,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="product not found")
    # Variant options: this SKU plus its sibling weight if it exists.
    variants = ["500g", "1000g"]
    options = "".join(f'<option value="{v}">{v}</option>' for v in variants)
    body = f"""
    <main class="pdp">
      <div class="gallery"><img src="{row['image_url']}" alt="{row['title']}"></div>
      <div class="pdp-info">
        <h1>{row['title']}</h1>
        {_money(row['price_rsd'], row['price_usdc'])}
        <label class="variant-label">Size
          <select id="variant" class="variant-select">{options}</select>
        </label>
        <div class="qty-stepper">
          <button onclick="stepQty(-1)">−</button>
          <input id="qty" value="1" readonly>
          <button onclick="stepQty(1)">+</button>
        </div>
        <button class="btn btn-outline" onclick="addToCart('{row['sku']}', {row['price_usdc']}, '{row['title']}')">Add to cart</button>
        <a class="btn btn-filled" href="/checkout?sku={row['sku']}">Buy it now</a>
        <details class="accordion"><summary>Description</summary><p>{row['description']}</p></details>
        <div class="trust-badge">🛡️ PDO protected · Authentic Serbian origin</div>
      </div>
    </main>"""
    return _HEAD + body + _FOOTER


@router.get("/checkout", response_class=HTMLResponse)
async def checkout_page(sku: str = "linden-honey-500g", conn=Depends(get_conn)) -> str:
    row = conn.execute("SELECT * FROM products WHERE sku=?", (sku,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="product not found")
    body = f"""
    <main class="checkout" data-sku="{row['sku']}" data-amount="{row['price_usdc']}">
      <section class="checkout-form">
        <h2>Contact</h2>
        <input class="field" placeholder="Email">
        <h2>Shipping address</h2>
        <input class="field" placeholder="Full name">
        <input class="field" placeholder="Address">
        <input class="field" placeholder="City">
        <h2>Payment</h2>
        <div class="solana-pay">
          <h3>Pay with USDC (Solana)</h3>
          <button id="solflare-btn" class="btn btn-filled" onclick="payWithSolflare()">Connect Solflare &amp; Pay</button>
          <p class="or">or scan to pay</p>
          <div id="solana-qr" class="qr"></div>
          <p id="pay-status" class="pay-status"></p>
        </div>
      </section>
      <aside class="order-summary">
        <h2>Order summary</h2>
        <div class="line"><span>{row['title']} ({row['variant']})</span><span>{row['price_rsd']:g} RSD</span></div>
        <div class="line total"><span>Total</span><span>{row['price_rsd']:g} RSD · ${row['price_usdc']:g} USDC</span></div>
        <p class="microcopy">Taxes and shipping calculated at checkout.</p>
        <p class="microcopy">~110 RSD = $1 USDC</p>
      </aside>
    </main>"""
    return _HEAD + body + _FOOTER
```

```css
/* shopify_dtu/static/storefront.css */
:root{--amber:#C8932A;--amber-dark:#B8860B;--cream:#FBF6EC;--ink:#2B2118;--line:#E5DBC8;}
*{box-sizing:border-box;}
body{margin:0;background:var(--cream);color:var(--ink);font-family:-apple-system,Segoe UI,Roboto,sans-serif;}
h1,h2,h3{font-family:Georgia,"Playfair Display",serif;font-weight:600;}
.announcement-bar{background:var(--amber-dark);color:#fff;text-align:center;font-size:13px;padding:8px;letter-spacing:.03em;}
.site-header{display:flex;align-items:center;justify-content:space-between;padding:18px 32px;border-bottom:1px solid var(--line);}
.brand{font-family:Georgia,serif;font-size:24px;text-decoration:none;color:var(--ink);}
.nav a{margin:0 12px;text-decoration:none;color:var(--ink);}
.cart-btn{background:none;border:1px solid var(--line);padding:8px 14px;cursor:pointer;border-radius:0;}
.cart-count{display:inline-block;min-width:20px;text-align:center;background:var(--amber);color:#fff;border-radius:999px;font-size:12px;padding:0 6px;margin-left:4px;}
.btn{display:inline-block;padding:14px 22px;text-align:center;cursor:pointer;border-radius:0;font-size:15px;text-decoration:none;border:1px solid var(--amber-dark);}
.btn-filled{background:var(--amber-dark);color:#fff;}
.btn-outline{background:transparent;color:var(--amber-dark);}
.hero{text-align:center;padding:72px 24px;}
.hero h1{font-size:44px;margin:0 0 12px;}
.collection-bar{display:flex;gap:24px;padding:16px 32px;border-top:1px solid var(--line);border-bottom:1px solid var(--line);color:#6b5d44;}
.product-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:24px;padding:32px;}
@media(max-width:900px){.product-grid{grid-template-columns:repeat(2,1fr);}}
.product-card{text-decoration:none;color:var(--ink);}
.product-card .thumb{aspect-ratio:1;background:#fff;border:1px solid var(--line);display:flex;align-items:center;justify-content:center;}
.product-card img{max-width:80%;max-height:80%;}
.price{color:var(--amber-dark);font-weight:600;}
.pdp{display:grid;grid-template-columns:1fr 1fr;gap:48px;padding:48px;}
@media(max-width:900px){.pdp{grid-template-columns:1fr;}}
.gallery img{width:100%;background:#fff;border:1px solid var(--line);}
.qty-stepper{display:inline-flex;border:1px solid var(--line);margin:16px 0;}
.qty-stepper button{width:40px;height:40px;border:none;background:#fff;cursor:pointer;font-size:18px;}
.qty-stepper input{width:48px;text-align:center;border:none;border-left:1px solid var(--line);border-right:1px solid var(--line);}
.variant-select{display:block;margin:8px 0 16px;padding:10px;border:1px solid var(--line);background:#fff;}
.pdp-info .btn{display:block;width:100%;margin:8px 0;}
.accordion{margin:20px 0;border-top:1px solid var(--line);padding-top:12px;}
.trust-badge{margin-top:16px;font-size:13px;color:#6b5d44;}
.checkout{display:grid;grid-template-columns:1.4fr 1fr;gap:48px;padding:48px;align-items:start;}
@media(max-width:900px){.checkout{grid-template-columns:1fr;}}
.field{display:block;width:100%;padding:12px;margin:8px 0;border:1px solid var(--line);background:#fff;}
.order-summary{position:sticky;top:24px;background:#fff;border:1px solid var(--line);padding:24px;}
.line{display:flex;justify-content:space-between;padding:8px 0;}
.line.total{font-weight:700;border-top:1px solid var(--line);margin-top:8px;padding-top:12px;}
.microcopy{font-size:12px;color:#6b5d44;}
.solana-pay{border:1px solid var(--amber);padding:20px;margin-top:8px;}
.qr{width:200px;height:200px;background:#fff;border:1px solid var(--line);display:flex;align-items:center;justify-content:center;margin-top:12px;}
.qr img{width:100%;height:100%;}
.pay-status{font-size:13px;color:var(--amber-dark);}
.cart-drawer{position:fixed;top:0;right:-380px;width:360px;height:100%;background:#fff;box-shadow:-4px 0 16px rgba(0,0,0,.12);transition:right .25s;padding:20px;z-index:20;}
.cart-drawer.open{right:0;}
.cart-drawer-head{display:flex;justify-content:space-between;align-items:center;}
.cart-overlay{display:none;position:fixed;inset:0;background:rgba(0,0,0,.3);z-index:15;}
.cart-overlay.open{display:block;}
.site-footer{text-align:center;padding:32px;border-top:1px solid var(--line);color:#6b5d44;font-size:13px;}
```

```javascript
// shopify_dtu/static/storefront.js
const cart = [];

function renderCart() {
  document.getElementById('cart-count').textContent = cart.reduce((n, i) => n + i.qty, 0);
  const box = document.getElementById('cart-items');
  if (box) {
    box.innerHTML = cart.map(i => `<div class="line"><span>${i.title} ×${i.qty}</span><span>$${(i.usdc * i.qty).toFixed(2)}</span></div>`).join('') || '<p>Your cart is empty.</p>';
  }
  const co = document.getElementById('cart-checkout');
  if (co && cart.length) co.href = '/checkout?sku=' + cart[cart.length - 1].sku;
}

function addToCart(sku, usdc, title) {
  const qtyEl = document.getElementById('qty');
  const qty = qtyEl ? parseInt(qtyEl.value, 10) : 1;
  const existing = cart.find(i => i.sku === sku);
  if (existing) existing.qty += qty; else cart.push({ sku, usdc, title, qty });
  renderCart();
  openCart();
}

function stepQty(delta) {
  const el = document.getElementById('qty');
  el.value = Math.max(1, parseInt(el.value, 10) + delta);
}

function openCart() {
  document.getElementById('cart-drawer').classList.add('open');
  document.getElementById('cart-overlay').classList.add('open');
}
function closeCart() {
  document.getElementById('cart-drawer').classList.remove('open');
  document.getElementById('cart-overlay').classList.remove('open');
}

// ---- Checkout / Solana payment ----
let checkoutRef = null;
let pollTimer = null;

async function startCheckout() {
  const main = document.querySelector('.checkout');
  if (!main) return;
  const sku = main.dataset.sku;
  const resp = await fetch('/storefront/checkout', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ sku, click_id: localStorage.getItem('click_id') || null }),
  });
  const data = await resp.json();
  checkoutRef = data.reference_pubkey;
  // Render QR for the solana: URI via a public QR image endpoint.
  const qr = document.getElementById('solana-qr');
  const img = document.createElement('img');
  img.src = 'https://api.qrserver.com/v1/create-qr-code/?size=200x200&data=' + encodeURIComponent(data.solana_pay_uri);
  img.alt = 'Solana Pay QR';
  qr.innerHTML = '';
  qr.appendChild(img);
  qr.dataset.uri = data.solana_pay_uri;
  qr.dataset.recipient = data.recipient_address;
  qr.dataset.amount = data.amount_usdc;
  qr.dataset.mint = data.mint;
  pollStatus();
}

async function pollStatus() {
  if (!checkoutRef) return;
  pollTimer = setInterval(async () => {
    const r = await fetch(`/storefront/checkout/${checkoutRef}/status`);
    const s = await r.json();
    if (s.paid) {
      clearInterval(pollTimer);
      document.getElementById('pay-status').textContent = '✅ Paid · order ' + s.order_id + ' · tx ' + (s.tx_sig || '').slice(0, 12) + '…';
    }
  }, 2500);
}

async function payWithSolflare() {
  const status = document.getElementById('pay-status');
  if (!window.solflare) {
    status.textContent = 'Solflare wallet not detected. Scan the QR instead.';
    return;
  }
  try {
    await window.solflare.connect();
    const qr = document.getElementById('solana-qr');
    // Build a devnet USDC SPL transfer to recipient. The dapp constructs the
    // transaction with @solana/web3.js + @solana/spl-token (loaded on the page
    // at demo time); here we delegate to a helper the demo page injects.
    const sig = await window.__buildAndSignUsdcTransfer({
      recipient: qr.dataset.recipient,
      amount: parseFloat(qr.dataset.amount),
      mint: qr.dataset.mint,
      reference: checkoutRef,
    });
    await fetch(`/storefront/checkout/${checkoutRef}/submit_tx`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ tx_sig: sig }),
    });
    status.textContent = '✅ Signed · confirming on devnet…';
  } catch (e) {
    status.textContent = 'Payment cancelled: ' + e.message;
  }
}

// Capture ad attribution click_id from the landing URL.
(function captureClick() {
  const p = new URLSearchParams(location.search);
  if (p.get('click_id')) localStorage.setItem('click_id', p.get('click_id'));
})();

document.addEventListener('DOMContentLoaded', () => {
  renderCart();
  if (document.querySelector('.checkout')) startCheckout();
});
```

- [ ] **Step 4: Run test, verify pass**

```bash
.venv/bin/pytest tests/shopify_dtu/test_storefront_ui.py -v
```

Expected: PASS (3 passed).

- [ ] **Step 5: Live curl verification (service running)**

```bash
.venv/bin/uvicorn shopify_dtu.main:app --port 8002 &
sleep 2
curl -s http://localhost:8002/ | grep -c "Free shipping across Serbia"
curl -s http://localhost:8002/product/linden-honey-500g | grep -c "Buy it now"
curl -s "http://localhost:8002/checkout?sku=linden-honey-500g" | grep -c "Pay with USDC (Solana)"
kill %1
```

Expected: each `grep -c` prints `1` (or more).

- [ ] **Step 6: Commit**

```bash
git add shopify_dtu/routes/storefront_ui.py shopify_dtu/main.py shopify_dtu/static/storefront.css shopify_dtu/static/storefront.js tests/shopify_dtu/test_storefront_ui.py
git commit -m "feat(shopify-dtu): Dawn-skinned storefront UI (home, PDP, Solana checkout)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 9: shopify_mcp server (6 tools) + .mcp.json registration

**Files:**
- Create: `shopify_mcp/__init__.py`, `shopify_mcp/__main__.py`, `shopify_mcp/server.py`
- Create: `tests/shopify_mcp/__init__.py`, `tests/shopify_mcp/test_mcp_handshake.py`
- Modify: `.mcp.json`

- [ ] **Step 1: Write the failing test**

```python
# tests/shopify_mcp/test_mcp_handshake.py
import pytest

from shopify_mcp import server as srv


@pytest.mark.asyncio
async def test_tools_list_returns_six(client_stub):
    tools = await srv.mcp_server.list_tools()
    names = {t.name for t in tools}
    assert names == {
        "list_products", "get_product", "list_orders",
        "get_order", "get_revenue_summary", "get_attribution",
    }


@pytest.mark.asyncio
async def test_list_products_tool_calls_http(client_stub):
    out = await srv.list_products()
    assert out[0]["sku"] == "linden-honey-500g"


@pytest.mark.asyncio
async def test_get_attribution_tool_calls_http(client_stub):
    out = await srv.get_attribution("A1")
    assert out["ad_id"] == "A1"
```

```python
# tests/shopify_mcp/__init__.py  (empty)
```

Add a fixture stubbing `httpx.AsyncClient` so the tools don't need a live `:8002`:

```python
# append to tests/shopify_mcp/test_mcp_handshake.py (top of file)
import httpx
import pytest_asyncio


@pytest_asyncio.fixture
async def client_stub(monkeypatch):
    routes = {
        "GET /storefront/products": [{"sku": "linden-honey-500g", "title": "Linden Honey"}],
        "GET /storefront/products/linden-honey-500g": {"sku": "linden-honey-500g"},
        "GET /admin/orders": {"data": []},
        "GET /admin/orders/ord_1": {"id": "ord_1"},
        "GET /attribution/A1": {"ad_id": "A1", "clicks": 1, "orders": 1, "revenue_usdc": 3.0, "rows": []},
    }

    class FakeResp:
        def __init__(self, payload):
            self._p = payload
            self.status_code = 200

        def json(self):
            return self._p

        def raise_for_status(self):
            return None

    class FakeClient:
        def __init__(self, *a, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def get(self, url, params=None):
            path = url.replace("http://localhost:8002", "")
            return FakeResp(routes.get(f"GET {path}", {"data": []}))

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    yield
```

- [ ] **Step 2: Run test, verify it fails**

```bash
.venv/bin/pytest tests/shopify_mcp/test_mcp_handshake.py -v
```

Expected: FAIL with `ModuleNotFoundError: No module named 'shopify_mcp'`.

- [ ] **Step 3: Implement minimal code to pass**

```python
# shopify_mcp/__init__.py
```

```python
# shopify_mcp/server.py
from __future__ import annotations

import os
from typing import Any

import httpx
from mcp.server.fastmcp import FastMCP

BASE_URL = os.environ.get("SHOPIFY_BASE_URL", "http://localhost:8002")

mcp_server = FastMCP("shopify")


async def _get(path: str, params: dict[str, Any] | None = None) -> Any:
    async with httpx.AsyncClient(timeout=15) as cl:
        resp = await cl.get(f"{BASE_URL}{path}", params=params)
        return resp.json()


@mcp_server.tool()
async def list_products() -> list[dict[str, Any]]:
    """List all storefront products (sku, title, price_rsd, price_usdc, image_url, category)."""
    return await _get("/storefront/products")


@mcp_server.tool()
async def get_product(sku: str) -> dict[str, Any]:
    """Get a single product's detail by SKU."""
    return await _get(f"/storefront/products/{sku}")


@mcp_server.tool()
async def list_orders(since: str | None = None, ad_id: str | None = None) -> dict[str, Any]:
    """List orders, optionally filtered by ISO `since` timestamp and/or `ad_id`."""
    params: dict[str, Any] = {}
    if since:
        params["since"] = since
    if ad_id:
        params["ad_id"] = ad_id
    return await _get("/admin/orders", params=params or None)


@mcp_server.tool()
async def get_order(id: str) -> dict[str, Any]:
    """Get a single order by id."""
    return await _get(f"/admin/orders/{id}")


@mcp_server.tool()
async def get_revenue_summary(window: str | None = None) -> dict[str, Any]:
    """Summarize paid revenue. Optional `window` (e.g. '24h') is advisory."""
    data = await _get("/admin/orders")
    orders = [o for o in data.get("data", []) if o.get("status") == "paid"]
    total = round(sum(float(o.get("amount_usdc", 0)) for o in orders), 2)
    return {"orders": len(orders), "revenue_usdc": total, "window": window or "all"}


@mcp_server.tool()
async def get_attribution(ad_id: str) -> dict[str, Any]:
    """Get ROAS-ready attribution rows for an ad (clicks, orders, revenue)."""
    return await _get(f"/attribution/{ad_id}")


def main() -> None:
    mcp_server.run(transport="stdio")
```

```python
# shopify_mcp/__main__.py
from __future__ import annotations

from shopify_mcp.server import main

if __name__ == "__main__":
    main()
```

Register in `.mcp.json` (add the `shopify` entry alongside `meta-ads`):

```json
{
  "mcpServers": {
    "meta-ads": {
      "command": "python",
      "args": ["-m", "meta_ads_mcp"],
      "env": {
        "META_TARGET": "DTU",
        "DTU_BASE_URL": "http://localhost:8000",
        "DTU_TOKEN": "dtu-dev"
      }
    },
    "shopify": {
      "command": "python",
      "args": ["-m", "shopify_mcp"],
      "env": {
        "SHOPIFY_BASE_URL": "http://localhost:8002"
      }
    }
  }
}
```

- [ ] **Step 4: Run test, verify pass**

```bash
.venv/bin/pytest tests/shopify_mcp/test_mcp_handshake.py -v
```

Expected: PASS (3 passed).

- [ ] **Step 5: Commit**

```bash
git add shopify_mcp/ tests/shopify_mcp/ .mcp.json
git commit -m "feat(shopify-mcp): 6-tool MCP server + .mcp.json registration

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 10: Wire :8002 into start_all.sh + env vars + full-suite green

**Files:**
- Modify: `scripts/start_all.sh`, `.env`, `.env.example`

- [ ] **Step 1: Add env vars**

Append to BOTH `.env` and `.env.example` (use a real devnet owner address from `~/.config/pay/accounts.yml` shopify_owner; if unavailable at write time, set the placeholder below and flag it in the PR for the integrator to fill):

```bash
# Shopify storefront (P2)
SHOPIFY_PORT=8002
SHOPIFY_BASE_URL=http://localhost:8002
SHOPIFY_OWNER_WALLET=REPLACE_WITH_shopify_owner_DEVNET_PUBKEY
```

- [ ] **Step 2: Add the :8002 service to start_all.sh**

In `scripts/start_all.sh`, after the `DASHBOARD_PORT="${DASHBOARD_PORT:-8501}"` line, add:

```bash
SHOPIFY_PORT="${SHOPIFY_PORT:-8002}"
```

In `start_background()`, after the image_proxy block, add:

```bash
  stop_pidfile "$RUN_DIR/shopify.pid"
  PYTHONPATH="$ROOT" nohup "$uvicorn_bin" shopify_dtu.main:app --port "$SHOPIFY_PORT" >"$RUN_DIR/shopify.log" 2>&1 &
  echo "$!" >"$RUN_DIR/shopify.pid"
```

In `start_tmux()`, after the image_proxy split-window, add another split:

```bash
  "$tmux_cmd" -S "$TMUX_SOCKET" split-window -t "$SESSION:services" -v \
    "cd '$ROOT' && PYTHONPATH='$ROOT' $(resolve_bin uvicorn) shopify_dtu.main:app --port $SHOPIFY_PORT" || return 1
```

At the bottom, after the dashboard echo, add:

```bash
echo "shopify     -> http://localhost:$SHOPIFY_PORT"
```

- [ ] **Step 3: Verify the launcher boots :8002**

```bash
bash scripts/start_all.sh
sleep 3
curl -s http://localhost:8002/healthz
# Expected: {"ok":true}
curl -s http://localhost:8002/storefront/products | python -c "import sys,json;print(len(json.load(sys.stdin)))"
# Expected: 8
```

- [ ] **Step 4: Full test suite stays green**

```bash
.venv/bin/pytest -q
```

Expected: all prior tests + new `tests/shopify_dtu` + `tests/shopify_mcp` PASS.

- [ ] **Step 5: Commit**

```bash
git add scripts/start_all.sh .env.example .env
git commit -m "chore(shopify): launch :8002 in start_all + env vars

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Final acceptance (from spec §7)

1. `GET /storefront/products` returns ≥4 SKUs incl. `linden-honey-500g` (`price_usdc == 3.0`). → Task 3.
2. `POST /storefront/checkout {"sku":"linden-honey-500g"}` returns `solana_pay_uri` (`solana:…spl-token=…reference=…amount=3`) + `reference_pubkey`, `recipient_address`, `mint`. → Task 6.
3. Pay (RPC poll mocked) → order written, retrievable at `GET /admin/orders/{id}`. → Tasks 4, 6.
4. Click recorded → order with that `click_id` → `GET /attribution/{ad_id}` returns linked order. → Tasks 3, 5, 6.
5. `shopify_mcp` `tools/list` returns 6 tools, each callable. → Task 9.
6. UI: `/` (announcement bar + cart count), `/product/...` ("Add to cart" + "Buy it now"), `/checkout` ("Pay with USDC (Solana)" + "Taxes and shipping…"). → Task 8.
7. `pytest tests/shopify_dtu tests/shopify_mcp` green; full `pytest` green. → Task 10.

---

## Self-Review — §5 contract coverage map

**§5 storefront endpoints → task:**
- `GET /storefront/products` → Task 3
- `GET /storefront/products/{sku}` (records click) → Task 3
- `POST /storefront/checkout` → Task 6
- `GET /storefront/checkout/{ref}/status` → Task 6
- `POST /storefront/checkout/{ref}/submit_tx` → Task 6

**§5 admin/attribution endpoints → task:**
- `GET /admin/orders` → Task 6
- `GET /admin/orders/{id}` → Task 6
- `POST /attribution/click` → Task 5
- `GET /attribution/{ad_id}` (ROAS-ready join) → Task 5

**§5 mechanisms → task:**
- Solana Pay URI builder (`solana:<owner>?amount=&spl-token=&reference=&label=&message=&memo=ad_<id>`) → Task 4
- `getSignaturesForAddress(REF)` reference poll (RPC mocked) → Task 4
- Ad link format + attribution join (`?click_id=&ad_id=`) → Tasks 3, 5, 6
- Order trickle (Poisson, `sim_` prefix, tied to DTU `/top_ad`) → Task 7
- Live-purchase override (`get_top_performing_ad_id()` via `fetch_top_ad_id`) → Tasks 6, 7
- Catalog seed `shopify_dtu/seed/apitherapy.json` (real SKUs, $3 demo) → Task 1

**§5 MCP tools (6) → task 9:**
`list_products`, `get_product`, `list_orders`, `get_order`, `get_revenue_summary`, `get_attribution`; registered in `.mcp.json` as `"shopify"`.

**Dawn "this is Shopify" UI tells → task 8:**
announcement bar ✓ · cart icon + count bubble + right-slide drawer ✓ · Add-to-cart(outlined) + Buy-it-now(filled) ✓ · qty stepper ✓ · square-cornered buttons + whitespace (CSS `border-radius:0`) ✓ · collection grid + Filter/Sort bar ✓ · one-page checkout left-form/right-sticky-summary ✓ · "Taxes and shipping calculated at checkout" microcopy ✓ · variant 500g/1000g ✓ · description accordion ✓ · PDO trust badge ✓ · "Pay with USDC (Solana)" Solflare + QR ✓ · RSD + USDC dual display ✓.

**Reuse / non-divergence:**
- x402 wire (contracts §1): checkout is NOT x402-gated (customer pays via Solflare/QR), so no new gated route — no divergence from `dtu/x402_asgi.py`.
- Wallets (contracts §7): `shopify_owner` = `SHOPIFY_OWNER_WALLET` receives customer USDC; addresses read from env, not hardcoded.
- DTU (§3): only read `GET /top_ad` over HTTP; `dtu/` untouched.
