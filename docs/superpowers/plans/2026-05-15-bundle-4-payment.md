# Bundle 4 — x402 + image proxy + ows-pay integration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** x402 middleware on DTU `/topup` endpoint. Standalone image proxy service with x402-gated `/image/generate` calling OpenAI. Verify `ows pay request` round-trips correctly.

**Architecture:** Wrap DTU's `/act_X/topup` route with the official `x402` Python SDK `PaymentMiddlewareASGI`, configured for Solana devnet (CAIP-2 `solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1`) using `ExactSvmServerScheme` and the hosted facilitator at `https://x402.org/facilitator`. A separate FastAPI service on port 8001 (`image_proxy/main.py`) gates `/image/generate` behind a fixed $0.04 USDC charge, hashes prompts to SHA256 for an on-disk cache, calls OpenAI `gpt-image-1` on miss, and serves PNGs from `/img/<hash>.png`. Both endpoints settle on-chain; cache hits still settle (recorded in `tx_log.note`). `ows pay request` is the agent's transport — smoke-tested manually.

**Tech Stack:** Python 3.11+, FastAPI, pytest, SQLite (`sqlite3`), `httpx` for clients

**Spec reference:** `docs/superpowers/specs/2026-05-15-creative-roulette-design.md` §5 Bundle 4
**Contracts reference:** `docs/superpowers/specs/SHARED_CONTRACTS.md`

**Time budget:** 70m (25m x402 mw + 25m image proxy + 20m ows-pay integration)

---

## File structure

**Create:**
- `dtu/x402_middleware.py` — builds `PaymentMiddlewareASGI` with `ExactSvmServerScheme` + `HTTPFacilitatorClient` scoped to `/topup`.
- `dtu/routes/topup.py` — `POST /act_{account_id}/topup`; post-settlement increments `account_balance`, writes `tx_log` row, returns `{new_balance_cents, tx_signature}`.
- `image_proxy/main.py` — separate FastAPI app (port 8001). `POST /image/generate` x402-gated at $0.04 USDC; SHA256 cache; OpenAI `gpt-image-1` on miss; static mount `/img/<hash>.png`.
- `image_proxy/cache/.gitkeep` — keep cache dir in tree.
- `tests/dtu/test_topup_402.py` — asserts the 402 challenge body shape on `POST /act_X/topup` without payment.
- `tests/dtu/test_topup_settle.py` — bypasses middleware (calls route directly with fake settlement context) to verify balance increment + tx_log row.
- `tests/dtu/test_x402_middleware.py` — config object exposes facilitator URL, network CAIP, treasury, USDC mint.
- `tests/image_proxy/test_image_402.py` — asserts 402 shape on `POST /image/generate`.
- `tests/image_proxy/test_image_cache.py` — cache hit returns saved PNG URL, no OpenAI call; cache miss writes to disk.
- `tests/image_proxy/test_static_mount.py` — `GET /img/<hash>.png` returns 200 for cached file.
- `scripts/smoke_payment.sh` — manual `ows pay request` smoke for both endpoints; documents fallback.

**Modify:**
- `dtu/main.py` — registers `PaymentMiddlewareASGI` wrapped around the app, scoped to `/topup` route only; includes `topup` router after CRUD routers per SHARED_CONTRACTS §4 route ordering.

**Reference (from Bundle 2, do not redefine):**
- `dtu/db.py:get_conn()`, `dtu/db.py:snowflake()`, schema for `account_balance` and `tx_log`.
- `dtu/main.py:app` — FastAPI instance.

---

## Task 1: Add x402 middleware config module

**Files:**
- Create: `dtu/x402_middleware.py`
- Test: `tests/dtu/test_x402_middleware.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/dtu/test_x402_middleware.py
from __future__ import annotations

import os

import pytest


def test_build_topup_payment_option(monkeypatch):
    monkeypatch.setenv("X402_FACILITATOR_URL", "https://x402.org/facilitator")
    monkeypatch.setenv("SOLANA_NETWORK_CAIP", "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1")
    monkeypatch.setenv("USDC_MINT_DEVNET", "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU")
    monkeypatch.setenv("DTU_TREASURY", "TreasuryAddress11111111111111111111111111111")

    from dtu.x402_middleware import build_topup_payment_option, build_facilitator_client

    opt = build_topup_payment_option(max_amount_micro_usdc="25000000",
                                     resource="http://localhost:8000/act_X/topup",
                                     description="Top up ad account X with 25 USDC")
    assert opt.scheme == "exact"
    assert opt.network == "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1"
    assert opt.max_amount_required == "25000000"
    assert opt.asset == "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU"
    assert opt.pay_to == "TreasuryAddress11111111111111111111111111111"

    fac = build_facilitator_client()
    assert "x402.org/facilitator" in fac.config.url
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/dtu/test_x402_middleware.py -v
```

Expected: FAIL with `ModuleNotFoundError: No module named 'dtu.x402_middleware'`.

- [ ] **Step 3: Implement minimal code to pass**

```python
# dtu/x402_middleware.py
from __future__ import annotations

import os

from x402.http import FacilitatorConfig, HTTPFacilitatorClient
from x402.http.types import PaymentOption


def build_facilitator_client() -> HTTPFacilitatorClient:
    url = os.environ.get("X402_FACILITATOR_URL", "https://x402.org/facilitator")
    return HTTPFacilitatorClient(FacilitatorConfig(url=url))


def build_topup_payment_option(*, max_amount_micro_usdc: str, resource: str, description: str) -> PaymentOption:
    return PaymentOption(
        scheme="exact",
        network=os.environ["SOLANA_NETWORK_CAIP"],
        max_amount_required=max_amount_micro_usdc,
        asset=os.environ["USDC_MINT_DEVNET"],
        pay_to=os.environ["DTU_TREASURY"],
        resource=resource,
        description=description,
        mime_type="application/json",
        max_timeout_seconds=60,
    )


def build_image_payment_option(*, resource: str) -> PaymentOption:
    # $0.04 USDC = 40_000 micro-USDC (6 decimals)
    return PaymentOption(
        scheme="exact",
        network=os.environ["SOLANA_NETWORK_CAIP"],
        max_amount_required="40000",
        asset=os.environ["USDC_MINT_DEVNET"],
        pay_to=os.environ["DTU_TREASURY"],
        resource=resource,
        description="AI image generation (gpt-image-1)",
        mime_type="application/json",
        max_timeout_seconds=60,
    )
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/dtu/test_x402_middleware.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add dtu/x402_middleware.py tests/dtu/test_x402_middleware.py
git commit -m "feat(payment): add x402 middleware config builders"
```

---

## Task 2: Add settle_topup helper (DB write logic, no middleware)

**Files:**
- Create: `dtu/routes/topup.py`
- Test: `tests/dtu/test_topup_settle.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/dtu/test_topup_settle.py
from __future__ import annotations

import pytest

from dtu.db import get_conn, init_db
from dtu.routes.topup import settle_topup


def test_settle_topup_increments_balance_and_logs(tmp_path, monkeypatch):
    monkeypatch.setenv("DTU_DB_PATH", str(tmp_path / "dtu.sqlite"))
    init_db()
    new_balance, log_id = settle_topup(account_id="X", amount_cents=2500, tx_signature="5j7sFakeSig")
    assert new_balance == 2500

    new_balance, _ = settle_topup(account_id="X", amount_cents=1000, tx_signature="6k8tFakeSig")
    assert new_balance == 3500

    conn = get_conn()
    rows = conn.execute("SELECT kind, amount_usdc_cents, tx_signature, note FROM tx_log ORDER BY id").fetchall()
    assert len(rows) == 2
    assert rows[0]["kind"] == "topup"
    assert rows[0]["amount_usdc_cents"] == 2500
    assert rows[0]["tx_signature"] == "5j7sFakeSig"
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/dtu/test_topup_settle.py -v
```

Expected: FAIL with `ModuleNotFoundError: No module named 'dtu.routes.topup'`.

- [ ] **Step 3: Implement minimal code to pass**

```python
# dtu/routes/topup.py
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request

from dtu.db import get_conn

router = APIRouter()


def settle_topup(*, account_id: str, amount_cents: int, tx_signature: str, note: str | None = None) -> tuple[int, int]:
    conn = get_conn()
    now = datetime.now(timezone.utc).isoformat()
    conn.execute(
        "INSERT INTO account_balance(account_id, balance_cents) VALUES(?, ?) "
        "ON CONFLICT(account_id) DO UPDATE SET balance_cents = balance_cents + excluded.balance_cents",
        (account_id, amount_cents),
    )
    cur = conn.execute(
        "INSERT INTO tx_log(kind, amount_usdc_cents, tx_signature, note, created_at) VALUES(?, ?, ?, ?, ?)",
        ("topup", amount_cents, tx_signature, note, now),
    )
    new_balance = conn.execute(
        "SELECT balance_cents FROM account_balance WHERE account_id = ?", (account_id,)
    ).fetchone()["balance_cents"]
    conn.commit()
    return new_balance, cur.lastrowid


@router.post("/act_{account_id}/topup")
async def topup(account_id: str, request: Request) -> dict:
    body = await request.json()
    amount_usdc = body.get("amount_usdc")
    if amount_usdc is None:
        raise HTTPException(status_code=400, detail="amount_usdc required")
    amount_cents = int(float(amount_usdc) * 100)
    # x402 middleware populates request.state.x402_settlement on success
    settlement = getattr(request.state, "x402_settlement", None)
    tx_signature = settlement.tx_signature if settlement is not None else "unsettled"
    new_balance, _ = settle_topup(account_id=account_id, amount_cents=amount_cents, tx_signature=tx_signature)
    return {"new_balance_cents": new_balance, "tx_signature": tx_signature}
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/dtu/test_topup_settle.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add dtu/routes/topup.py tests/dtu/test_topup_settle.py
git commit -m "feat(payment): add settle_topup helper writing balance + tx_log"
```

---

## Task 3: Register PaymentMiddlewareASGI on DTU app

**Files:**
- Modify: `dtu/main.py`
- Test: `tests/dtu/test_topup_402.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/dtu/test_topup_402.py
from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.mark.asyncio
async def test_topup_returns_402_without_payment(tmp_path, monkeypatch):
    monkeypatch.setenv("DTU_DB_PATH", str(tmp_path / "dtu.sqlite"))
    monkeypatch.setenv("X402_FACILITATOR_URL", "https://x402.org/facilitator")
    monkeypatch.setenv("SOLANA_NETWORK_CAIP", "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1")
    monkeypatch.setenv("USDC_MINT_DEVNET", "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU")
    monkeypatch.setenv("DTU_TREASURY", "TreasuryAddress11111111111111111111111111111")

    from dtu.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await client.post("/act_X/topup", json={"amount_usdc": "25"})
    assert r.status_code == 402
    body = r.json()
    assert body["x402Version"] == 1
    assert "accepts" in body and len(body["accepts"]) >= 1
    accept = body["accepts"][0]
    assert accept["scheme"] == "exact"
    assert accept["network"] == "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1"
    assert accept["asset"] == "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU"
    assert accept["payTo"] == "TreasuryAddress11111111111111111111111111111"
    assert accept["maxAmountRequired"] == "25000000"
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/dtu/test_topup_402.py -v
```

Expected: FAIL — either route returns 200/400 (no middleware) or 404 (router not wired).

- [ ] **Step 3: Implement minimal code to pass**

```python
# dtu/main.py (additions; keep existing Bundle 2 wiring intact)
from __future__ import annotations

import os
import re

from fastapi import FastAPI
from x402.http.middleware.fastapi import PaymentMiddlewareASGI
from x402.http.types import RouteConfig
from x402.mechanisms.svm.exact import ExactSvmServerScheme

from dtu.db import init_db
from dtu.routes import topup as topup_routes
from dtu.x402_middleware import build_facilitator_client, build_topup_payment_option

app = FastAPI()

# ... existing CRUD routers (campaigns, adsets, ads, adcreatives, insights, sim, decision_log, seed_peek)
app.include_router(topup_routes.router)


def _topup_route_config(request_path: str) -> RouteConfig | None:
    m = re.match(r"^/act_(?P<aid>[^/]+)/topup$", request_path)
    if not m:
        return None
    return RouteConfig(
        payment_options=[build_topup_payment_option(
            max_amount_micro_usdc="25000000",  # 25 USDC cap; middleware enforces, body parsed post-settle
            resource=f"http://localhost:{os.environ.get('DTU_PORT', '8000')}{request_path}",
            description=f"Top up ad account {m.group('aid')}",
        )]
    )


app.add_middleware(
    PaymentMiddlewareASGI,
    facilitator=build_facilitator_client(),
    scheme=ExactSvmServerScheme(),
    route_resolver=_topup_route_config,
)


@app.on_event("startup")
async def _startup() -> None:
    init_db()
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/dtu/test_topup_402.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add dtu/main.py tests/dtu/test_topup_402.py
git commit -m "feat(payment): wire PaymentMiddlewareASGI scoped to /topup"
```

---

## Task 4: Image proxy scaffold + 402 challenge

**Files:**
- Create: `image_proxy/main.py`, `image_proxy/cache/.gitkeep`
- Test: `tests/image_proxy/test_image_402.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/image_proxy/test_image_402.py
from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.mark.asyncio
async def test_image_generate_returns_402(monkeypatch, tmp_path):
    monkeypatch.setenv("X402_FACILITATOR_URL", "https://x402.org/facilitator")
    monkeypatch.setenv("SOLANA_NETWORK_CAIP", "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1")
    monkeypatch.setenv("USDC_MINT_DEVNET", "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU")
    monkeypatch.setenv("DTU_TREASURY", "TreasuryAddress11111111111111111111111111111")
    monkeypatch.setenv("IMAGE_PROXY_CACHE_DIR", str(tmp_path))

    from image_proxy.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await client.post("/image/generate", json={"prompt": "candle"})
    assert r.status_code == 402
    body = r.json()
    assert body["accepts"][0]["maxAmountRequired"] == "40000"
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/image_proxy/test_image_402.py -v
```

Expected: FAIL with `ModuleNotFoundError: No module named 'image_proxy.main'` (or missing app).

- [ ] **Step 3: Implement minimal code to pass**

```python
# image_proxy/main.py
from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from x402.http.middleware.fastapi import PaymentMiddlewareASGI
from x402.http.types import RouteConfig
from x402.mechanisms.svm.exact import ExactSvmServerScheme

from dtu.x402_middleware import build_facilitator_client, build_image_payment_option

app = FastAPI()
router = APIRouter()


def _cache_dir() -> Path:
    p = Path(os.environ.get("IMAGE_PROXY_CACHE_DIR", "image_proxy/cache"))
    p.mkdir(parents=True, exist_ok=True)
    return p


@router.post("/image/generate")
async def generate(request: Request) -> dict:
    body = await request.json()
    prompt = body.get("prompt")
    if not prompt:
        raise HTTPException(status_code=400, detail="prompt required")
    h = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
    cache_dir = _cache_dir()
    path = cache_dir / f"{h}.png"
    cache_hit = path.exists()
    if not cache_hit:
        from image_proxy.main import generate_via_openai  # late import for monkeypatching
        png_bytes = generate_via_openai(prompt)
        path.write_bytes(png_bytes)
    port = os.environ.get("IMAGE_PROXY_PORT", "8001")
    return {"url": f"http://localhost:{port}/img/{h}.png", "cache_hit": cache_hit}


def generate_via_openai(prompt: str) -> bytes:
    import base64
    from openai import OpenAI
    client = OpenAI()
    resp = client.images.generate(model="gpt-image-1", prompt=prompt, size="1024x1024")
    b64 = resp.data[0].b64_json
    return base64.b64decode(b64)


app.include_router(router)
app.mount("/img", StaticFiles(directory=str(_cache_dir())), name="img")


def _image_route_config(request_path: str) -> RouteConfig | None:
    if request_path != "/image/generate":
        return None
    port = os.environ.get("IMAGE_PROXY_PORT", "8001")
    return RouteConfig(payment_options=[
        build_image_payment_option(resource=f"http://localhost:{port}/image/generate")
    ])


app.add_middleware(
    PaymentMiddlewareASGI,
    facilitator=build_facilitator_client(),
    scheme=ExactSvmServerScheme(),
    route_resolver=_image_route_config,
)
```

- [ ] **Step 4: Run test, verify pass**

```bash
mkdir -p image_proxy/cache && touch image_proxy/cache/.gitkeep
pytest tests/image_proxy/test_image_402.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add image_proxy/main.py image_proxy/cache/.gitkeep tests/image_proxy/test_image_402.py
git commit -m "feat(payment): image proxy with x402 challenge at $0.04 USDC"
```

---

## Task 5: Image proxy cache hit / miss with mocked OpenAI

**Files:**
- Test: `tests/image_proxy/test_image_cache.py`
- (No new module — exercises existing `image_proxy/main.py`.)

- [ ] **Step 1: Write the failing test**

```python
# tests/image_proxy/test_image_cache.py
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest


def test_cache_miss_calls_openai_and_writes_file(monkeypatch, tmp_path):
    monkeypatch.setenv("IMAGE_PROXY_CACHE_DIR", str(tmp_path))
    import image_proxy.main as m

    calls = []

    def fake_openai(prompt: str) -> bytes:
        calls.append(prompt)
        return b"\x89PNG\r\n\x1a\nFAKE"

    monkeypatch.setattr(m, "generate_via_openai", fake_openai)

    h = hashlib.sha256(b"candle").hexdigest()
    out = (tmp_path / f"{h}.png")
    assert not out.exists()

    import asyncio
    from fastapi import Request

    async def run():
        from starlette.requests import Request as SReq
        scope = {"type": "http", "method": "POST", "headers": []}
        async def receive():
            return {"type": "http.request", "body": b'{"prompt":"candle"}', "more_body": False}
        req = SReq(scope, receive)
        return await m.generate(req)

    result = asyncio.run(run())
    assert result["cache_hit"] is False
    assert out.exists()
    assert calls == ["candle"]


def test_cache_hit_skips_openai(monkeypatch, tmp_path):
    monkeypatch.setenv("IMAGE_PROXY_CACHE_DIR", str(tmp_path))
    import image_proxy.main as m

    h = hashlib.sha256(b"candle").hexdigest()
    (tmp_path / f"{h}.png").write_bytes(b"prewarm")

    def boom(prompt: str) -> bytes:
        raise AssertionError("openai must not be called on cache hit")

    monkeypatch.setattr(m, "generate_via_openai", boom)

    import asyncio
    from starlette.requests import Request as SReq

    async def run():
        scope = {"type": "http", "method": "POST", "headers": []}
        async def receive():
            return {"type": "http.request", "body": b'{"prompt":"candle"}', "more_body": False}
        req = SReq(scope, receive)
        return await m.generate(req)

    result = asyncio.run(run())
    assert result["cache_hit"] is True
```

- [ ] **Step 2: Run test, verify it fails (then passes once import path resolves)**

```bash
pytest tests/image_proxy/test_image_cache.py -v
```

Expected on first run after Task 4: depending on Task 4 implementation, the late-import pattern in `generate` may not pick up the monkeypatch. If it fails, fix Step 3.

- [ ] **Step 3: Fix late-import so monkeypatch works**

Edit `image_proxy/main.py` `generate()` body — replace late import with module-level dispatch:

```python
# inside generate(), replace:
#     from image_proxy.main import generate_via_openai
#     png_bytes = generate_via_openai(prompt)
# with:
        import image_proxy.main as _self
        png_bytes = _self.generate_via_openai(prompt)
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/image_proxy/test_image_cache.py -v
```

Expected: PASS (both cases).

- [ ] **Step 5: Commit**

```bash
git add tests/image_proxy/test_image_cache.py image_proxy/main.py
git commit -m "test(payment): cache hit/miss for image proxy with mocked OpenAI"
```

---

## Task 6: Static mount serves cached PNG

**Files:**
- Test: `tests/image_proxy/test_static_mount.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/image_proxy/test_static_mount.py
from __future__ import annotations

import hashlib

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.mark.asyncio
async def test_static_mount_serves_cached_png(monkeypatch, tmp_path):
    monkeypatch.setenv("IMAGE_PROXY_CACHE_DIR", str(tmp_path))
    monkeypatch.setenv("X402_FACILITATOR_URL", "https://x402.org/facilitator")
    monkeypatch.setenv("SOLANA_NETWORK_CAIP", "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1")
    monkeypatch.setenv("USDC_MINT_DEVNET", "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU")
    monkeypatch.setenv("DTU_TREASURY", "TreasuryAddress11111111111111111111111111111")

    h = hashlib.sha256(b"hello").hexdigest()
    (tmp_path / f"{h}.png").write_bytes(b"\x89PNG\r\n\x1a\nHELLO")

    # Re-import to pick up env-scoped cache dir
    import importlib
    import image_proxy.main as m
    importlib.reload(m)

    async with AsyncClient(transport=ASGITransport(app=m.app), base_url="http://test") as client:
        r = await client.get(f"/img/{h}.png")
    assert r.status_code == 200
    assert r.content.startswith(b"\x89PNG")
```

- [ ] **Step 2: Run test, verify it fails or passes**

```bash
pytest tests/image_proxy/test_static_mount.py -v
```

Expected: PASS (StaticFiles already mounted in Task 4). If FAIL because the mount captured the wrong dir before env was set, fix Step 3.

- [ ] **Step 3: Make static mount re-resolve cache dir at request time**

If needed, edit `image_proxy/main.py` to compute the static directory inside a factory:

```python
# Replace:
# app.mount("/img", StaticFiles(directory=str(_cache_dir())), name="img")
# With:
app.mount("/img", StaticFiles(directory=str(_cache_dir()), check_dir=False), name="img")
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/image_proxy/test_static_mount.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add tests/image_proxy/test_static_mount.py image_proxy/main.py
git commit -m "feat(payment): serve cached PNGs via /img static mount"
```

---

## Task 7: Image-gen tx_log entry (paid even on cache hit)

**Files:**
- Modify: `image_proxy/main.py`
- Test: extend `tests/image_proxy/test_image_cache.py` (new function below)

- [ ] **Step 1: Write the failing test**

```python
# append to tests/image_proxy/test_image_cache.py

def test_image_gen_writes_tx_log_with_cache_note(monkeypatch, tmp_path):
    monkeypatch.setenv("IMAGE_PROXY_CACHE_DIR", str(tmp_path))
    monkeypatch.setenv("DTU_DB_PATH", str(tmp_path / "dtu.sqlite"))

    from dtu.db import get_conn, init_db
    init_db()

    import image_proxy.main as m
    monkeypatch.setattr(m, "generate_via_openai", lambda p: b"\x89PNGDATA")

    import asyncio
    from starlette.requests import Request as SReq

    async def call(prompt: bytes):
        scope = {"type": "http", "method": "POST", "headers": []}
        async def receive():
            return {"type": "http.request", "body": b'{"prompt":"' + prompt + b'"}', "more_body": False}
        # Inject fake settlement on request.state via a wrapping middleware-free path
        req = SReq(scope, receive)
        req.state.x402_settlement = type("S", (), {"tx_signature": "sigABC"})()
        return await m.generate(req)

    asyncio.run(call(b"candle"))  # miss
    asyncio.run(call(b"candle"))  # hit

    conn = get_conn()
    rows = conn.execute("SELECT kind, tx_signature, note FROM tx_log ORDER BY id").fetchall()
    assert len(rows) == 2
    assert rows[0]["kind"] == "image_gen"
    assert rows[0]["tx_signature"] == "sigABC"
    assert "miss" in rows[0]["note"]
    assert "hit" in rows[1]["note"]
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/image_proxy/test_image_cache.py::test_image_gen_writes_tx_log_with_cache_note -v
```

Expected: FAIL — no tx_log write yet.

- [ ] **Step 3: Implement tx_log write in `generate`**

Edit `image_proxy/main.py` — add inside `generate()` after computing `cache_hit`:

```python
    from datetime import datetime, timezone
    from dtu.db import get_conn
    settlement = getattr(request.state, "x402_settlement", None)
    tx_signature = settlement.tx_signature if settlement is not None else "unsettled"
    note = "cache_hit" if cache_hit else "cache_miss"
    conn = get_conn()
    conn.execute(
        "INSERT INTO tx_log(kind, amount_usdc_cents, tx_signature, note, created_at) VALUES(?, ?, ?, ?, ?)",
        ("image_gen", 4, tx_signature, note, datetime.now(timezone.utc).isoformat()),
    )
    conn.commit()
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/image_proxy/test_image_cache.py -v
```

Expected: PASS (all three tests in file).

- [ ] **Step 5: Commit**

```bash
git add image_proxy/main.py tests/image_proxy/test_image_cache.py
git commit -m "feat(payment): record image_gen tx_log with cache_hit note"
```

---

## Task 8: DTU topup 200-path integration test (bypass middleware)

**Files:**
- Test: extend `tests/dtu/test_topup_settle.py`

- [ ] **Step 1: Write the failing test**

```python
# append to tests/dtu/test_topup_settle.py

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.mark.asyncio
async def test_topup_200_path_with_injected_settlement(tmp_path, monkeypatch):
    monkeypatch.setenv("DTU_DB_PATH", str(tmp_path / "dtu.sqlite"))
    monkeypatch.setenv("X402_FACILITATOR_URL", "https://x402.org/facilitator")
    monkeypatch.setenv("SOLANA_NETWORK_CAIP", "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1")
    monkeypatch.setenv("USDC_MINT_DEVNET", "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU")
    monkeypatch.setenv("DTU_TREASURY", "TreasuryAddress11111111111111111111111111111")

    from dtu.routes.topup import router as topup_router
    from fastapi import FastAPI, Request

    bare_app = FastAPI()

    @bare_app.middleware("http")
    async def inject_settlement(request: Request, call_next):
        request.state.x402_settlement = type("S", (), {"tx_signature": "5j7sFakeSig"})()
        return await call_next(request)

    bare_app.include_router(topup_router)

    async with AsyncClient(transport=ASGITransport(app=bare_app), base_url="http://test") as client:
        r = await client.post("/act_X/topup", json={"amount_usdc": "25"})
    assert r.status_code == 200
    body = r.json()
    assert body["new_balance_cents"] == 2500
    assert body["tx_signature"] == "5j7sFakeSig"
```

- [ ] **Step 2: Run test, verify it fails or passes**

```bash
pytest tests/dtu/test_topup_settle.py::test_topup_200_path_with_injected_settlement -v
```

Expected: PASS if Task 2 implementation is correct. If FAIL, fix Step 3.

- [ ] **Step 3: Fix any discrepancy**

If `settle_topup` returns the wrong type or `init_db()` was not called, ensure the route handler calls `init_db()` on first use OR the test calls it:

```python
# inside test, before AsyncClient block:
from dtu.db import init_db
init_db()
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/dtu/test_topup_settle.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add tests/dtu/test_topup_settle.py
git commit -m "test(payment): integration test for /topup 200 path with injected settlement"
```

---

## Task 9: Smoke script for `ows pay request` against both endpoints

**Files:**
- Create: `scripts/smoke_payment.sh`

- [ ] **Step 1: Write the failing test (shellcheck + dry-run)**

```bash
# Verify the script is syntactically valid bash and contains the two ows calls.
test -f scripts/smoke_payment.sh && bash -n scripts/smoke_payment.sh \
  && grep -q 'ows pay request http://localhost:8000/act_X/topup' scripts/smoke_payment.sh \
  && grep -q 'ows pay request http://localhost:8001/image/generate' scripts/smoke_payment.sh
```

- [ ] **Step 2: Run check, verify it fails**

```bash
bash -c "test -f scripts/smoke_payment.sh && bash -n scripts/smoke_payment.sh && grep -q 'ows pay request http://localhost:8000/act_X/topup' scripts/smoke_payment.sh && grep -q 'ows pay request http://localhost:8001/image/generate' scripts/smoke_payment.sh"
```

Expected: FAIL — file does not exist yet.

- [ ] **Step 3: Implement the script**

```bash
# scripts/smoke_payment.sh
#!/usr/bin/env bash
set -euo pipefail

# Bundle 4 manual smoke: exercises ows pay request against /topup and /image/generate.
# Requires:
#   - DTU running on :8000
#   - image_proxy running on :8001
#   - Surfpool devnet RPC reachable (SOLANA_RPC)
#   - `ows` CLI on PATH, wallet "creative-roulette" funded, policy installed
#
# Fallback if `ows pay request` flakes:
#   1. Try `pay --sandbox curl` transport: `pay --sandbox curl http://localhost:8000/act_X/topup ...`.
#   2. If still failing, hand-build the X-PAYMENT header via the x402 Python SDK
#      `x402.client.sign_payment_payload()` and POST with `curl -H "X-PAYMENT: $B64"`.
#   3. Last resort: monkeypatch DTU middleware off, demo balance increment without on-chain settlement
#      (loses scorecard axis 4 — only do this if Surfpool is down at demo time).

echo "[smoke] /topup via ows pay request"
ows pay request http://localhost:8000/act_X/topup \
  --method POST \
  --body '{"amount_usdc":"25"}' \
  --wallet creative-roulette \
  --json

echo "[smoke] /image/generate via ows pay request"
ows pay request http://localhost:8001/image/generate \
  --method POST \
  --body '{"prompt":"cozy candle on coffee table"}' \
  --wallet creative-roulette \
  --json

echo "[smoke] OK"
```

- [ ] **Step 4: Run check, verify pass**

```bash
chmod +x scripts/smoke_payment.sh
bash -n scripts/smoke_payment.sh && grep -q 'ows pay request http://localhost:8000/act_X/topup' scripts/smoke_payment.sh && grep -q 'ows pay request http://localhost:8001/image/generate' scripts/smoke_payment.sh && echo OK
```

Expected: prints `OK`.

- [ ] **Step 5: Commit**

```bash
git add scripts/smoke_payment.sh
git commit -m "feat(payment): ows pay request smoke script with fallback notes"
```

---

## Task 10: Image proxy 200-path integration test (bypass middleware)

**Files:**
- Test: extend `tests/image_proxy/test_image_402.py`

- [ ] **Step 1: Write the failing test**

```python
# append to tests/image_proxy/test_image_402.py

@pytest.mark.asyncio
async def test_image_generate_200_path_with_injected_settlement(monkeypatch, tmp_path):
    monkeypatch.setenv("IMAGE_PROXY_CACHE_DIR", str(tmp_path))
    monkeypatch.setenv("DTU_DB_PATH", str(tmp_path / "dtu.sqlite"))
    monkeypatch.setenv("IMAGE_PROXY_PORT", "8001")

    from dtu.db import init_db
    init_db()

    from image_proxy.main import router as img_router
    import image_proxy.main as m
    monkeypatch.setattr(m, "generate_via_openai", lambda p: b"\x89PNGSEED")

    from fastapi import FastAPI, Request
    bare_app = FastAPI()

    @bare_app.middleware("http")
    async def inject(request: Request, call_next):
        request.state.x402_settlement = type("S", (), {"tx_signature": "sigZZZ"})()
        return await call_next(request)

    bare_app.include_router(img_router)

    async with AsyncClient(transport=ASGITransport(app=bare_app), base_url="http://test") as client:
        r = await client.post("/image/generate", json={"prompt": "candle test"})
    assert r.status_code == 200
    body = r.json()
    assert body["cache_hit"] is False
    assert body["url"].endswith(".png")
```

- [ ] **Step 2: Run test, verify it fails or passes**

```bash
pytest tests/image_proxy/test_image_402.py::test_image_generate_200_path_with_injected_settlement -v
```

Expected: PASS once Task 7 wrote tx_log path with settlement read.

- [ ] **Step 3: If it fails, ensure init_db is invoked**

If FAIL with sqlite "no such table: tx_log", add `from dtu.db import init_db; init_db()` at top of the test.

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/image_proxy/ -v
```

Expected: PASS (all image_proxy tests).

- [ ] **Step 5: Commit**

```bash
git add tests/image_proxy/test_image_402.py
git commit -m "test(payment): integration test for /image/generate 200 path"
```

---

## Task 11: Full pytest run + 402 shape regression guard

**Files:**
- (none new; validation step)

- [ ] **Step 1: Write a regression guard test**

```python
# tests/dtu/test_topup_402.py — append

@pytest.mark.asyncio
async def test_topup_402_shape_exact_match(tmp_path, monkeypatch):
    monkeypatch.setenv("DTU_DB_PATH", str(tmp_path / "dtu.sqlite"))
    monkeypatch.setenv("X402_FACILITATOR_URL", "https://x402.org/facilitator")
    monkeypatch.setenv("SOLANA_NETWORK_CAIP", "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1")
    monkeypatch.setenv("USDC_MINT_DEVNET", "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU")
    monkeypatch.setenv("DTU_TREASURY", "TreasuryAddress11111111111111111111111111111")

    from dtu.main import app
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await client.post("/act_X/topup", json={"amount_usdc": "25"})
    body = r.json()
    accept = body["accepts"][0]
    assert set(accept.keys()) >= {"scheme", "network", "maxAmountRequired", "asset", "payTo",
                                   "resource", "description", "mimeType", "maxTimeoutSeconds"}
    assert accept["mimeType"] == "application/json"
    assert accept["maxTimeoutSeconds"] == 60
```

- [ ] **Step 2: Run all bundle-4 tests**

```bash
pytest tests/dtu/test_x402_middleware.py tests/dtu/test_topup_402.py tests/dtu/test_topup_settle.py tests/image_proxy/ -v
```

Expected: all PASS.

- [ ] **Step 3: Fix any drift**

If the SDK serializes field names differently (e.g., `pay_to` vs `payTo`), normalize via a custom JSON response in `dtu/main.py` only if the SDK does not already emit camelCase. SHARED_CONTRACTS §4 mandates camelCase wire keys.

- [ ] **Step 4: Re-run full suite**

```bash
pytest tests/ -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add tests/dtu/test_topup_402.py
git commit -m "test(payment): regression guard for 402 wire shape"
```

---

## Task 12: Document manual smoke + update .gitignore

**Files:**
- Modify: `.gitignore` (ensure `image_proxy/cache/*` ignored, keep `.gitkeep`)
- Modify: `README.md` (add a 6-line Bundle 4 smoke recipe)

- [ ] **Step 1: Write the failing check**

```bash
grep -q 'image_proxy/cache/' .gitignore && grep -q '!image_proxy/cache/.gitkeep' .gitignore \
  && grep -q 'scripts/smoke_payment.sh' README.md
```

- [ ] **Step 2: Run check, verify it fails**

```bash
bash -c "grep -q 'image_proxy/cache/' .gitignore && grep -q '!image_proxy/cache/.gitkeep' .gitignore && grep -q 'scripts/smoke_payment.sh' README.md"
```

Expected: FAIL (one or more entries missing).

- [ ] **Step 3: Implement edits**

Append to `.gitignore`:

```
image_proxy/cache/*
!image_proxy/cache/.gitkeep
```

Append to `README.md` under a `## Bundle 4 smoke` heading:

```markdown
## Bundle 4 smoke

1. Start DTU on :8000 and image_proxy on :8001 (`bash scripts/start_all.sh`).
2. Verify `.env` has `DTU_TREASURY`, `OWS_KEY`, and `SOLANA_RPC` set.
3. Run `bash scripts/smoke_payment.sh` — expects 200 from both `/topup` and `/image/generate`.
4. Inspect `~/.ows/ledgers/creative-roulette.jsonl` for one entry per signed TX.
5. Fallback notes in `scripts/smoke_payment.sh` header if `ows pay request` flakes.
```

- [ ] **Step 4: Run check, verify pass**

```bash
bash -c "grep -q 'image_proxy/cache/' .gitignore && grep -q '!image_proxy/cache/.gitkeep' .gitignore && grep -q 'scripts/smoke_payment.sh' README.md && echo OK"
```

Expected: prints `OK`.

- [ ] **Step 5: Commit**

```bash
git add .gitignore README.md
git commit -m "docs(payment): document Bundle 4 smoke + ignore image cache"
```

---

## Final acceptance

(Copied verbatim from `docs/superpowers/specs/2026-05-15-creative-roulette-design.md` §5 Bundle 4 — Acceptance.)

1. `curl -X POST -d '{"amount_usdc":"25"}' -H "Content-Type: application/json" http://localhost:8000/act_X/topup` returns 402 with valid x402 body shape.
2. `ows pay request http://localhost:8000/act_X/topup --method POST --body '{"amount_usdc":"25"}' --wallet creative-roulette --json` returns 200, balance incremented, tx_signature populated, OWS policy fired (visible in `~/.ows/ledgers/...jsonl`).
3. `ows pay request http://localhost:8001/image/generate --method POST --body '{"prompt":"cozy candle on coffee table"}' --wallet creative-roulette` returns 200, PNG saved to cache.
4. Second call with same prompt returns `cache_hit: true` with no x402 challenge? No — payment still required (otherwise no TX). Cache hit means no OpenAI call, but x402 still settles. Document this in tx_log note.
