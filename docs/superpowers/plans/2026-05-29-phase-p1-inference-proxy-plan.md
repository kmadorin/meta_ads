# P1 inference_proxy Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

## Goal

Refactor `image_proxy/` → `inference_proxy/` on `:8001`, exposing `POST /v1/images/generate` x402-gated at a fixed **$0.039 USDC (39000 micro)**, conforming exactly to shared-contracts §2 (this phase owns it) and reusing the §1 x402 wire pattern in `dtu/x402_asgi.py` verbatim. SHA256 cache by prompt (cache hit still emits 402 → settle). Bytes at `GET /img/{sha256}.png`. `GET /healthz` → `{"ok": true}`. Images only — no video, no text proxy. Full `pytest` stays green.

Spec: `docs/superpowers/specs/2026-05-29-phase-p1-inference-proxy-spec.md`.

## Architecture

A FastAPI app (`inference_proxy/main.py`) wrapped by `dtu.x402_asgi.X402Middleware` with a new `inference_resolver`. The middleware (unchanged class) buffers the body, emits the §1 402 challenge when no/invalid payment header is present, and on a valid `PAYMENT-SIGNATURE`/`X-PAYMENT` header forwards to the facilitator `/verify` + `/settle` (translating `maxAmountRequired` → `amount`), then sets `scope["x402_settlement_tx"]` and calls the route. The route hashes the prompt (SHA256), serves from / writes to the cache dir, and returns `{url, cache_hit, cost_usdc, prompt_sha256}`. PNG bytes are served by a `StaticFiles` mount at `/img`. Upstream image bytes come from OpenRouter `google/gemini-2.5-flash-image` when a key is set, else a 67-byte placeholder PNG.

## Tech Stack

Python 3.11+, FastAPI, Starlette ASGI, `httpx` (facilitator calls + tests via `ASGITransport`), `pytest` + `pytest-asyncio` (`asyncio_mode = auto` in `pyproject.toml`). x402 wire is hand-rolled in `dtu/x402_asgi.py` (do not swap for the SDK). Cache = SHA256(prompt) PNG files on disk.

**Worktree:** feat/p1-inference-proxy · **Parallel:** YES (group A) · **Depends on:** P0 merged · **Review gate:** superpowers:requesting-code-review before merge.

---

## Pre-flight

- [ ] Create the worktree per superpowers:using-git-worktrees on branch `feat/p1-inference-proxy` off the P0-merged `main`.
- [ ] Confirm baseline: `python -m pytest -q tests/image_proxy/` currently shows the two cache tests FAILING (the middleware now calls the real facilitator on a fake header). This is expected; Task 4 fixes it with a facilitator mock. Note `tests/dtu/test_x402_middleware.py` targets `dtu.x402_middleware` (a different module) — leave it alone.

---

## Task 1 — Add `inference_resolver` to `dtu/x402_asgi.py` ($0.039, new path, INFERENCE_TREASURY)

**Files**
- Modify: `dtu/x402_asgi.py`
- Test: `tests/dtu/test_inference_resolver.py` (CREATE)

Steps:

- [ ] **Failing test.** Create `tests/dtu/test_inference_resolver.py`:
```python
from __future__ import annotations

import os


def test_inference_resolver_shape(monkeypatch):
    monkeypatch.setenv("SOLANA_NETWORK_CAIP", "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1")
    monkeypatch.setenv("USDC_MINT_DEVNET", "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU")
    monkeypatch.setenv("DTU_TREASURY", "TreasuryAddress11111111111111111111111111111")
    monkeypatch.delenv("INFERENCE_TREASURY", raising=False)

    from dtu.x402_asgi import inference_resolver

    assert inference_resolver("GET", "/v1/images/generate", {}) is None
    assert inference_resolver("POST", "/other", {}) is None

    req = inference_resolver("POST", "/v1/images/generate", {"prompt": "cat"})
    assert req is not None
    assert req["scheme"] == "exact"
    assert req["maxAmountRequired"] == "39000"
    assert req["asset"] == "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU"
    assert req["payTo"] == "TreasuryAddress11111111111111111111111111111"  # falls back to DTU_TREASURY
    assert req["mimeType"] == "application/json"
    assert req["maxTimeoutSeconds"] == 60
    assert req["extra"]["feePayer"]  # present and non-empty

    monkeypatch.setenv("INFERENCE_TREASURY", "InferenceTreasury2222222222222222222222222")
    req2 = inference_resolver("POST", "/v1/images/generate", {"prompt": "cat"})
    assert req2["payTo"] == "InferenceTreasury2222222222222222222222222"
```
- [ ] **Run-fail.** `python -m pytest tests/dtu/test_inference_resolver.py -q` — expected: `ImportError: cannot import name 'inference_resolver'`.
- [ ] **Minimal impl.** In `dtu/x402_asgi.py`, replace the existing `image_resolver` with `inference_resolver` (the path/price change; keep the same feePayer constant already in the file):
```python
def inference_resolver(method: str, path: str, body: "dict[str, Any]") -> "dict[str, Any] | None":
    if method != "POST" or path != "/v1/images/generate":
        return None
    return {
        "scheme": "exact",
        "network": os.environ["SOLANA_NETWORK_CAIP"],
        "maxAmountRequired": "39000",
        "asset": os.environ["USDC_MINT_DEVNET"],
        "payTo": os.environ.get("INFERENCE_TREASURY") or os.environ["DTU_TREASURY"],
        "resource": None,  # filled in by middleware (uses Host header)
        "description": "AI image generation (google/gemini-2.5-flash-image)",
        "mimeType": "application/json",
        "maxTimeoutSeconds": 60,
        "extra": {"feePayer": "CKPKJWNdJEqa81x7CkZ14BVPiY6y16Sxs7owznqtWYp5"},
    }
```
- [ ] **Run-pass.** `python -m pytest tests/dtu/test_inference_resolver.py -q` — expected: `2 passed` (1 test, 0 fail). If the value `2 passed` differs, it's the single test function — expect `1 passed`.
- [ ] **Commit.**
```
git add dtu/x402_asgi.py tests/dtu/test_inference_resolver.py
git commit -m "$(cat <<'EOF'
feat(p1): add inference_resolver ($0.039, /v1/images/generate) to x402_asgi

Replaces image_resolver. Price 39000 micro per shared-contracts §2.
payTo reads INFERENCE_TREASURY with DTU_TREASURY fallback (§7).

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
EOF
)"
```

---

## Task 2 — Move package `image_proxy/` → `inference_proxy/` (no behavior change yet)

**Files**
- Create: `inference_proxy/__init__.py`, `inference_proxy/main.py` (git-moved)
- Modify: `inference_proxy/main.py` (import `inference_resolver`; service name string)
- Delete: `image_proxy/` (whole dir)
- Test: `tests/test_image_proxy_hello.py` (MODIFY)

Steps:

- [ ] **Failing test.** Edit `tests/test_image_proxy_hello.py` to import the new module and expect the new service name:
```python
from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from inference_proxy.main import app


@pytest.mark.asyncio
async def test_inference_proxy_root_returns_hello():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/")
    assert resp.status_code == 200
    assert resp.json() == {"service": "inference_proxy", "status": "ok"}
```
- [ ] **Run-fail.** `python -m pytest tests/test_image_proxy_hello.py -q` — expected: `ModuleNotFoundError: No module named 'inference_proxy'`.
- [ ] **Minimal impl.** Move files with git and update names:
```bash
git mv image_proxy/__init__.py inference_proxy/__init__.py 2>/dev/null || (mkdir -p inference_proxy && git mv image_proxy/main.py inference_proxy/main.py && : > inference_proxy/__init__.py && git add inference_proxy/__init__.py)
git mv image_proxy/main.py inference_proxy/main.py 2>/dev/null || true
git rm -r --ignore-unmatch image_proxy
mkdir -p inference_proxy/cache
```
  Then in `inference_proxy/main.py`:
  - change `from dtu.x402_asgi import X402Middleware, image_resolver` → `from dtu.x402_asgi import X402Middleware, inference_resolver`
  - change `app.add_middleware(X402Middleware, resolver=image_resolver)` → `resolver=inference_resolver`
  - change the logger name and `FastAPI(title=...)` and the `GET /` body to `inference_proxy`
  - change the cache-dir default `image_proxy/cache` → `inference_proxy/cache` and the log name in `_cache_dir`.
  (Endpoint path / response shape are changed in Task 3 — keep `/image/generate` working here only if it helps you keep intermediate green; otherwise proceed straight to Task 3. The hello test does not touch the POST route.)
- [ ] **Run-pass.** `python -m pytest tests/test_image_proxy_hello.py -q` — expected: `1 passed`.
- [ ] **Commit.**
```
git add -A
git commit -m "$(cat <<'EOF'
refactor(p1): move image_proxy/ -> inference_proxy/ package

Renames module + cache dir, points middleware at inference_resolver,
updates GET / service name. Endpoint shape changes in next task.

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
EOF
)"
```

---

## Task 3 — New endpoint `POST /v1/images/generate` + response shape + healthz + OpenRouter upstream

**Files**
- Modify: `inference_proxy/main.py`
- Test: `tests/inference_proxy/test_inference_402.py` (MOVE from `tests/image_proxy/test_image_402.py`), `tests/inference_proxy/test_healthz.py` (CREATE), `tests/inference_proxy/__init__.py` (CREATE)

Steps:

- [ ] **Failing test.** Move the test dir and rewrite the 402 test for the new path/price; add healthz:
```bash
git mv tests/image_proxy tests/inference_proxy
git mv tests/inference_proxy/test_image_402.py tests/inference_proxy/test_inference_402.py
git mv tests/inference_proxy/test_image_cache.py tests/inference_proxy/test_inference_cache.py
```
  `tests/inference_proxy/test_inference_402.py`:
```python
from __future__ import annotations

import importlib

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.mark.asyncio
async def test_generate_returns_402(tmp_path, monkeypatch):
    monkeypatch.setenv("X402_FACILITATOR_URL", "https://x402.org/facilitator")
    monkeypatch.setenv("SOLANA_NETWORK_CAIP", "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1")
    monkeypatch.setenv("USDC_MINT_DEVNET", "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU")
    monkeypatch.setenv("DTU_TREASURY", "TreasuryAddress11111111111111111111111111111")
    monkeypatch.delenv("INFERENCE_TREASURY", raising=False)
    monkeypatch.setenv("IMAGE_PROXY_CACHE_DIR", str(tmp_path))

    import inference_proxy.main as mod

    importlib.reload(mod)

    async with AsyncClient(transport=ASGITransport(app=mod.app), base_url="http://test") as client:
        r = await client.post("/v1/images/generate", json={"prompt": "cat", "size": "1024x1024"})

    assert r.status_code == 402
    body = r.json()
    assert body["x402Version"] == 2
    accept = body["accepts"][0]
    assert accept["scheme"] == "exact"
    assert accept["maxAmountRequired"] == "39000"
    assert accept["payTo"] == "TreasuryAddress11111111111111111111111111111"
    assert accept["asset"] == "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU"
    assert accept["mimeType"] == "application/json"
    assert accept["maxTimeoutSeconds"] == 60
    assert accept["extra"]["feePayer"]  # §1 invariant: feePayer required
    assert accept["resource"] == "http://test/v1/images/generate"
```
  `tests/inference_proxy/__init__.py`: empty.
  `tests/inference_proxy/test_healthz.py`:
```python
from __future__ import annotations

import importlib

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.mark.asyncio
async def test_healthz(tmp_path, monkeypatch):
    monkeypatch.setenv("IMAGE_PROXY_CACHE_DIR", str(tmp_path))
    import inference_proxy.main as mod

    importlib.reload(mod)
    async with AsyncClient(transport=ASGITransport(app=mod.app), base_url="http://test") as client:
        r = await client.get("/healthz")
    assert r.status_code == 200
    assert r.json() == {"ok": True}
```
- [ ] **Run-fail.** `python -m pytest tests/inference_proxy/test_inference_402.py tests/inference_proxy/test_healthz.py -q` — expected: 402 test fails with `404` (path not yet `/v1/images/generate`) and healthz fails with `404`.
- [ ] **Minimal impl.** In `inference_proxy/main.py`:
  - Rename `generate_image_bytes` to call OpenRouter when a key is present, else placeholder. Replace the OpenAI block:
```python
def generate_image_bytes(prompt: str, size: str = "1024x1024") -> bytes:
    """PNG bytes for a prompt.

    Uses OpenRouter google/gemini-2.5-flash-image when OPENROUTER_API_KEY or
    OPENAI_API_KEY is set to a real value; otherwise returns the 67-byte
    placeholder PNG (hackathon fallback).
    """
    key = os.environ.get("OPENROUTER_API_KEY") or os.environ.get("OPENAI_API_KEY", "")
    if not key or key.startswith("sk-...") or key == "REPLACE_ME":
        log.warning("no real image key set — returning placeholder PNG")
        return _placeholder_png()
    try:
        import httpx

        resp = httpx.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json={
                "model": "google/gemini-2.5-flash-image",
                "messages": [{"role": "user", "content": f"Generate an ad image: {prompt}"}],
                "modalities": ["image", "text"],
            },
            timeout=60,
        )
        resp.raise_for_status()
        data = resp.json()
        images = data["choices"][0]["message"]["images"]
        b64 = images[0]["image_url"]["url"].split(",", 1)[1]
        return base64.b64decode(b64)
    except Exception as exc:  # pragma: no cover - network path
        log.exception("OpenRouter generation failed: %s — placeholder", exc)
        return _placeholder_png()
```
  - Replace the route:
```python
@app.get("/healthz")
async def healthz() -> dict[str, bool]:
    return {"ok": True}


@app.post("/v1/images/generate")
async def generate(request: Request) -> JSONResponse:
    body = await request.json()
    prompt = body.get("prompt")
    size = body.get("size", "1024x1024")
    if not prompt or not isinstance(prompt, str):
        raise HTTPException(status_code=400, detail="prompt required")

    digest = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
    cache_dir = _cache_dir()
    path = cache_dir / f"{digest}.png"

    cache_hit = path.exists()
    if not cache_hit:
        png_bytes = generate_image_bytes(prompt, size)
        path.write_bytes(png_bytes)

    host = request.headers.get("host", "localhost:8001")
    scheme = request.url.scheme
    url = f"{scheme}://{host}/img/{digest}.png"
    return JSONResponse(
        {"url": url, "cache_hit": cache_hit, "cost_usdc": 0.039, "prompt_sha256": digest}
    )
```
  - Update the `GET /` body / `FastAPI(title=...)` / logger to `inference_proxy` (if not already done in Task 2). Keep the `app.mount("/img", StaticFiles(...))` after routes.
- [ ] **Run-pass.** `python -m pytest tests/inference_proxy/test_inference_402.py tests/inference_proxy/test_healthz.py -q` — expected: `2 passed`.
- [ ] **Commit.**
```
git add -A
git commit -m "$(cat <<'EOF'
feat(p1): POST /v1/images/generate + /healthz, OpenRouter upstream

Response {url, cache_hit, cost_usdc:0.039, prompt_sha256} per
shared-contracts §2. Upstream google/gemini-2.5-flash-image via
OpenRouter; 67-byte placeholder fallback unchanged.

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
EOF
)"
```

---

## Task 4 — Settle path tests with a MOCKED facilitator (cache miss + cache hit)

The existing cache tests fail because the middleware now hits the real facilitator on a fake header. Mock it: monkeypatch `dtu.x402_asgi.httpx.AsyncClient` with a fake async client whose `post()` returns OK `/verify` + `/settle` responses. Do **not** hit the network. This mirrors the SDK-agnostic settle assertions; it is the project's first proxy-level facilitator mock.

**Files**
- Test: `tests/inference_proxy/test_inference_cache.py` (MODIFY), `tests/inference_proxy/test_static_mount.py` (MODIFY import), `tests/inference_proxy/test_placeholder.py` (CREATE)

Steps:

- [ ] **Failing test.** Rewrite `tests/inference_proxy/test_inference_cache.py`:
```python
from __future__ import annotations

import hashlib
import importlib
import json

import pytest
from httpx import ASGITransport, AsyncClient


class _FakeResp:
    def __init__(self, payload):
        self.status_code = 200
        self._payload = payload
        self.text = json.dumps(payload)
        self.headers = {"content-type": "application/json"}

    def json(self):
        return self._payload


class _FakeAsyncClient:
    """Stands in for httpx.AsyncClient inside x402_asgi: /verify ok, /settle ok."""

    def __init__(self, *a, **k):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def post(self, url, json=None):
        if url.endswith("/verify"):
            return _FakeResp({"isValid": True})
        if url.endswith("/settle"):
            return _FakeResp({"success": True, "transaction": "FakeSettleSig111"})
        raise AssertionError(f"unexpected facilitator call: {url}")


def _env(monkeypatch, tmp_path):
    monkeypatch.setenv("X402_FACILITATOR_URL", "https://x402.org/facilitator")
    monkeypatch.setenv("SOLANA_NETWORK_CAIP", "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1")
    monkeypatch.setenv("USDC_MINT_DEVNET", "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU")
    monkeypatch.setenv("DTU_TREASURY", "TreasuryAddress11111111111111111111111111111")
    monkeypatch.setenv("IMAGE_PROXY_CACHE_DIR", str(tmp_path))


@pytest.mark.asyncio
async def test_cache_miss_settles_and_writes(tmp_path, monkeypatch):
    _env(monkeypatch, tmp_path)
    import dtu.x402_asgi as x402
    import inference_proxy.main as mod

    importlib.reload(mod)
    monkeypatch.setattr(x402.httpx, "AsyncClient", _FakeAsyncClient)
    monkeypatch.setattr(mod, "generate_image_bytes", lambda p, s="1024x1024": b"\x89PNG\r\n\x1a\nNEW")

    prompt = "a robot riding a bicycle"
    h = hashlib.sha256(prompt.encode()).hexdigest()

    async with AsyncClient(transport=ASGITransport(app=mod.app), base_url="http://test") as client:
        r = await client.post(
            "/v1/images/generate",
            json={"prompt": prompt, "size": "1024x1024"},
            headers={"X-PAYMENT": "ZmFrZQ=="},  # base64("fake"); payload only needs to decode
        )

    assert r.status_code == 200
    data = r.json()
    assert data["cache_hit"] is False
    assert data["cost_usdc"] == 0.039
    assert data["prompt_sha256"] == h
    assert data["url"].endswith(f"/img/{h}.png")
    assert (tmp_path / f"{h}.png").read_bytes().endswith(b"NEW")


@pytest.mark.asyncio
async def test_cache_hit_still_settles_skips_generate(tmp_path, monkeypatch):
    _env(monkeypatch, tmp_path)
    import dtu.x402_asgi as x402
    import inference_proxy.main as mod

    importlib.reload(mod)
    monkeypatch.setattr(x402.httpx, "AsyncClient", _FakeAsyncClient)

    prompt = "a cat in a hat"
    h = hashlib.sha256(prompt.encode()).hexdigest()
    (tmp_path / f"{h}.png").write_bytes(b"\x89PNG\r\n\x1a\nCACHED")

    sentinel = {"called": False}

    def fake_generate(p, s="1024x1024"):
        sentinel["called"] = True
        return b""

    monkeypatch.setattr(mod, "generate_image_bytes", fake_generate)

    async with AsyncClient(transport=ASGITransport(app=mod.app), base_url="http://test") as client:
        r = await client.post(
            "/v1/images/generate",
            json={"prompt": prompt},
            headers={"X-PAYMENT": "ZmFrZQ=="},
        )

    assert r.status_code == 200
    data = r.json()
    assert data["cache_hit"] is True
    assert data["prompt_sha256"] == h
    assert sentinel["called"] is False
```
  > Note on the `X-PAYMENT` value: the middleware does `json.loads(base64.b64decode(header))`. `"ZmFrZQ=="` decodes to `"fake"`, which is **not** valid JSON, so the middleware would emit a malformed-payment 402 before reaching the facilitator. Use a base64-encoded JSON object instead — `base64.b64encode(b'{}').decode()` = `"e30="`. Update the header to `"e30="` in both tests so decode→`{}` succeeds and the mocked `/verify` + `/settle` run.

  Also update `tests/inference_proxy/test_static_mount.py`: change `import image_proxy.main as mod` → `import inference_proxy.main as mod` (assertions unchanged).

  Create `tests/inference_proxy/test_placeholder.py`:
```python
from __future__ import annotations

import importlib


def test_placeholder_is_67_bytes_and_png(monkeypatch, tmp_path):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("IMAGE_PROXY_CACHE_DIR", str(tmp_path))
    import inference_proxy.main as mod

    importlib.reload(mod)
    b = mod.generate_image_bytes("anything")
    assert b == mod._placeholder_png()
    assert b.startswith(b"\x89PNG")
```
  (If the placeholder is documented as 67 bytes, assert `len(b) == len(mod._placeholder_png())`; do not hardcode 67 unless you confirm `len(_placeholder_png())` — adjust the test name/assert to match the actual length you observe.)
- [ ] **Run-fail.** `python -m pytest tests/inference_proxy/test_inference_cache.py -q` — expected: fails (without the `x402.httpx.AsyncClient` monkeypatch in place yet, or with the wrong header) — confirm it's red before fixing the header to `"e30="`.
- [ ] **Minimal impl.** Apply the `"e30="` header fix noted above in both cache tests. No production code change is required if Task 3 is correct — the mock + valid base64-JSON header exercises the real middleware settle path.
- [ ] **Run-pass.** `python -m pytest tests/inference_proxy/ -q` — expected: all inference_proxy tests pass (402, healthz, cache miss, cache hit, static, placeholder).
- [ ] **Commit.**
```
git add -A
git commit -m "$(cat <<'EOF'
test(p1): settle-path tests with mocked facilitator (no network)

Cache-miss settles+writes; cache-hit still settles, skips generate.
Monkeypatches dtu.x402_asgi.httpx.AsyncClient for verify+settle.

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
EOF
)"
```

---

## Task 5 — Update scripts (start_all.sh, smoke.sh, smoke_payment.sh)

**Files**
- Modify: `scripts/start_all.sh`, `scripts/smoke.sh`, `scripts/smoke_payment.sh`

Steps:

- [ ] **Failing check (manual).** `grep -rn "image_proxy" scripts/` — expected: matches in `start_all.sh` (uvicorn target, pidfile/log names) and `smoke_payment.sh` (`/image/generate`). This is the red state.
- [ ] **Minimal impl.**
  - `scripts/start_all.sh`: change `image_proxy.main:app` → `inference_proxy.main:app` (both the tmux pane and the background path); rename pidfile/log `image_proxy.pid`/`image_proxy.log` → `inference_proxy.pid`/`inference_proxy.log`; update the `stop_pidfile` call and the closing `echo "image_proxy -> ..."` → `echo "inference_proxy -> ..."`. Keep the `IMAGE_PROXY_PORT` env var (default 8001) as the port source.
  - `scripts/smoke.sh`: rename the `img_code` var/comment to `inference_code` (cosmetic) — it still curls `:${IMAGE_PROXY_PORT}/`; the `GET /` returns 200, so the 3-way pass check is unchanged.
  - `scripts/smoke_payment.sh`: change both `/image/generate` occurrences → `/v1/images/generate`; the trailing `echo "$IMG_URL/img/$(... shasum ...).png"` line stays correct.
- [ ] **Run-pass (manual).** `grep -rn "image_proxy\|/image/generate" scripts/` — expected: no matches except the `IMAGE_PROXY_PORT` env var name. `bash -n scripts/start_all.sh && bash -n scripts/smoke.sh && bash -n scripts/smoke_payment.sh` — expected: no syntax errors.
- [ ] **Commit.**
```
git add scripts/start_all.sh scripts/smoke.sh scripts/smoke_payment.sh
git commit -m "$(cat <<'EOF'
chore(p1): point scripts at inference_proxy + /v1/images/generate

start_all launches inference_proxy.main:app; smoke_payment posts to
/v1/images/generate. IMAGE_PROXY_PORT (8001) retained as port var.

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
EOF
)"
```

---

## Task 6 — Full-suite green + dependency check + final review gate

**Files**
- Modify: `requirements.txt` only if OpenRouter needs a new dep (it does not — uses `httpx`, already pinned).

Steps:

- [ ] **Run.** `python -m pytest -q` — expected: full suite passes (the pre-existing 111 green + new P1 tests; zero `image_proxy` import errors). If any test still imports `image_proxy`, fix the import.
- [ ] **Grep guard.** `grep -rn "image_proxy" . --include="*.py" --include="*.sh" | grep -v __pycache__ | grep -v IMAGE_PROXY_PORT | grep -v IMAGE_PROXY_CACHE_DIR` — expected: no matches. (The two env-var names are intentionally retained.)
- [ ] **Smoke (if services runnable).** Start the proxy `PYTHONPATH=. uvicorn inference_proxy.main:app --port 8001` and `curl -s localhost:8001/healthz` → `{"ok":true}`; bare `curl -X POST localhost:8001/v1/images/generate -d '{"prompt":"x"}' -H 'content-type: application/json'` → 402 with `x402Version:2` and `extra.feePayer`.
- [ ] **Commit (if requirements touched).** Otherwise skip.
- [ ] **Review gate.** Run superpowers:requesting-code-review. Address findings, then per superpowers:finishing-a-development-branch open the PR / merge to `main`. `pytest` must be green at merge.

---

## Self-Review — shared-contracts §2 → task mapping

| §2 contract item | Covered by |
|---|---|
| `inference_proxy/` on `:8001` (refactor of `image_proxy/`) | Task 2 (package move), Task 5 (`start_all.sh` launches it on `IMAGE_PROXY_PORT`=8001) |
| `POST /v1/images/generate` body `{prompt, size}` | Task 3 (route + body parse), Task 3 test (402 path) |
| x402-gated, fixed $0.039 = 39000 micro, §1 wire reuse | Task 1 (`inference_resolver` 39000 + feePayer), reuses `dtu/x402_asgi.X402Middleware` unchanged |
| §1: `PAYMENT-SIGNATURE` + `X-PAYMENT`, `extra.feePayer`, `maxAmountRequired`→`amount`, `x402Version:2` | Inherited from canonical `dtu/x402_asgi.py` (middleware unchanged); asserted in Task 3 (feePayer, x402Version) + Task 4 (settle forwarding via mock) |
| On settle returns `{url, cache_hit, cost_usdc:0.039, prompt_sha256}` | Task 3 (response), Task 4 (cache-miss + cache-hit assertions) |
| SHA256 cache by prompt; cache hit STILL emits 402 then returns cached bytes | Task 3 (sha digest), Task 4 `test_cache_hit_still_settles_skips_generate` |
| Bytes at `GET /img/{sha256}.png` | Task 2/3 (StaticFiles mount retained), Task 4 (`test_static_mount.py`) |
| Upstream OpenRouter `google/gemini-2.5-flash-image` if key set; else 67-byte placeholder | Task 3 (`generate_image_bytes` OpenRouter), Task 4 (`test_placeholder.py`) |
| `GET /healthz` → `{ok:true}` | Task 3 (`test_healthz.py`) |
| Images only — no video, no text proxy | Scope: no video/text routes added |
| pytest stays green | Task 6 (full-suite run + grep guard) |

§1 reuse is verbatim: no edit to `X402Middleware`; only `inference_resolver` added (Task 1). §7 wallet (`inference-treasury`) honored via `INFERENCE_TREASURY` env with `DTU_TREASURY` fallback (Task 1).
