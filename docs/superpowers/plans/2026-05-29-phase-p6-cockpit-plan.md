# P6 Agent Cockpit Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Resurrect the HTML prototype's Monitor screen (`dashboard-prototype/index.html`, `section.screen[data-screen="4"]`) on `:8501`, wired to live data. Serve a small FastAPI app exposing `GET /` (the page), `GET /api/timeline` (SSE of `emit_action` events, shared-contracts §4), `POST /api/timeline` (P5's ingest sink), `GET /api/wallet` (pay balance), and `GET /healthz`. The page subscribes to `EventSource('/api/timeline')` and re-renders the six cockpit panels (master §4.3) by DOM id. Replace the old Streamlit `dashboard/` launch in `scripts/start_all.sh`.

**Architecture:** A thin presenter. `cockpit/bus.py` holds an in-memory ring buffer + async pub/sub fan-out. `POST /api/timeline` appends an event and publishes to every open SSE subscriber. `GET /api/timeline` replays the buffer then streams new events as `data: <json>\n\n` frames via Starlette `StreamingResponse`. `cockpit/wallet.py` reads the wallet balance by shelling out to the `pay` CLI (account from `COCKPIT_PAY_ACCOUNT`, default `shopify_owner`), with optional best-effort revenue reconcile against Shopify DTU `:8002`. The page (`cockpit/static/cockpit.html`) reuses the prototype's `<style>` + Monitor markup verbatim, adds stable `cockpit-*` ids, and ships a wiring `<script>` that consumes the stream. No agent logic; no simulation; no persistence.

**Tech Stack:** Python 3.13, FastAPI + `uvicorn[standard]` (already in `requirements.txt`), Starlette `StreamingResponse` for SSE (no new dep), `httpx` (already present) for the optional revenue reconcile, `pytest` + `httpx.ASGITransport` for tests. Vanilla JS `EventSource` on the frontend (no build step). Palette/classes copied from `dashboard-prototype/index.html`.

**Worktree:** feat/p6-cockpit · **Parallel:** NO — sequential · **Depends on:** P5 merged · **Review gate:** superpowers:requesting-code-review before merge.

---

## Task 1 — Package skeleton + healthz + event bus

**Files:** `cockpit/__init__.py` (new), `cockpit/bus.py` (new), `cockpit/main.py` (new), `tests/test_cockpit_sse.py` (new)

**Test (write first, must fail):** in `tests/test_cockpit_sse.py`
```python
import json
import httpx
import pytest

from cockpit.main import app


@pytest.mark.asyncio
async def test_healthz():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        r = await c.get("/healthz")
    assert r.status_code == 200
    assert r.json() == {"ok": True}


def test_bus_ring_buffer_caps():
    from cockpit.bus import EventBus
    bus = EventBus(maxlen=3)
    for i in range(5):
        bus.append({"action": "sim_advanced", "i": i})
    recent = bus.recent()
    assert [e["i"] for e in recent] == [2, 3, 4]
```

**Impl:** `cockpit/__init__.py` is empty. `cockpit/bus.py`:
```python
from __future__ import annotations

import asyncio
from collections import deque
from typing import Any


class EventBus:
    """In-memory ring buffer + async fan-out for SSE subscribers."""

    def __init__(self, maxlen: int = 500) -> None:
        self._buffer: deque[dict[str, Any]] = deque(maxlen=maxlen)
        self._subscribers: set[asyncio.Queue[dict[str, Any]]] = set()

    def append(self, event: dict[str, Any]) -> None:
        self._buffer.append(event)

    def recent(self) -> list[dict[str, Any]]:
        return list(self._buffer)

    def publish(self, event: dict[str, Any]) -> None:
        self.append(event)
        for q in list(self._subscribers):
            q.put_nowait(event)

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._subscribers.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue[dict[str, Any]]) -> None:
        self._subscribers.discard(q)


bus = EventBus()
```
`cockpit/main.py` (minimal for this task; grows in later tasks):
```python
from __future__ import annotations

from fastapi import FastAPI

from cockpit.bus import bus

app = FastAPI(title="Creative Roulette Cockpit")


@app.get("/healthz")
async def healthz() -> dict[str, bool]:
    return {"ok": True}
```
Ensure `pytest.ini` has `asyncio_mode = auto` or add `pytest.mark.asyncio`; check existing `pytest.ini` and match its style (the repo already runs async tests).

**Pass:** `pytest tests/test_cockpit_sse.py -q` green for both tests.

**Commit:** `feat(cockpit): event bus + healthz skeleton on :8501

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`

---

## Task 2 — SSE endpoint + ingest endpoint (the core wire)

**Files:** `cockpit/main.py` (edit), `tests/test_cockpit_sse.py` (edit)

**Test (write first):** append to `tests/test_cockpit_sse.py`
```python
@pytest.mark.asyncio
async def test_timeline_content_type_and_replay():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        # ingest one event first so the replay buffer is non-empty
        ev = {"ts": "2026-05-29T00:00:00Z", "agent": "ads-manager",
              "action": "plan", "thought": "thinking", "cost_usdc": 0.0}
        post = await c.post("/api/timeline", json=ev)
        assert post.status_code == 202
        async with c.stream("GET", "/api/timeline") as resp:
            assert resp.status_code == 200
            assert resp.headers["content-type"].startswith("text/event-stream")
            chunk = b""
            async for raw in resp.aiter_raw():
                chunk += raw
                if b"\n\n" in chunk:
                    break
    text = chunk.decode()
    assert text.startswith("data: ")
    payload = json.loads(text[len("data: "):].split("\n\n")[0])
    assert payload["action"] == "plan"
    assert payload["thought"] == "thinking"


@pytest.mark.asyncio
async def test_posted_event_reaches_open_stream():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        async with c.stream("GET", "/api/timeline") as resp:
            # drain any replayed frames quickly, then post a fresh event
            posted = {"ts": "2026-05-29T00:01:00Z", "agent": "ads-manager",
                      "action": "shipped", "thought": "shipping 5 ads",
                      "args": {"ad_id": "ad_1"}, "cost_usdc": 0.0}
            await c.post("/api/timeline", json=posted)
            buf = b""
            async for raw in resp.aiter_raw():
                buf += raw
                if b"shipped" in buf:
                    break
            assert b"shipped" in buf
            assert b"ad_1" in buf
```

**Impl:** edit `cockpit/main.py`:
```python
from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

from cockpit.bus import bus

app = FastAPI(title="Creative Roulette Cockpit")


@app.get("/healthz")
async def healthz() -> dict[str, bool]:
    return {"ok": True}


@app.post("/api/timeline", status_code=202)
async def ingest(event: dict[str, Any]) -> JSONResponse:
    bus.publish(event)
    return JSONResponse({"ok": True}, status_code=202)


@app.get("/api/timeline")
async def timeline(request: Request) -> StreamingResponse:
    queue = bus.subscribe()

    async def gen():
        try:
            for past in bus.recent():
                yield f"data: {json.dumps(past)}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield f"data: {json.dumps(event)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            bus.unsubscribe(queue)

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
```

**Pass:** `pytest tests/test_cockpit_sse.py -q` — all four tests green. Manual: `uvicorn cockpit.main:app --port 8501 &` then `curl -sI http://127.0.0.1:8501/api/timeline | grep -i content-type` shows `text/event-stream`.

**Commit:** `feat(cockpit): SSE /api/timeline stream + POST ingest fan-out

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`

---

## Task 3 — Wallet endpoint (pay get_balance + revenue reconcile)

**Files:** `cockpit/wallet.py` (new), `cockpit/main.py` (edit), `tests/test_cockpit_sse.py` (edit)

**Test (write first):** append
```python
@pytest.mark.asyncio
async def test_wallet_endpoint_mocked(monkeypatch):
    import cockpit.wallet as wallet
    monkeypatch.setattr(wallet, "read_balance_usdc", lambda: 50.0)
    monkeypatch.setattr(wallet, "read_revenue_usdc", lambda: None)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        r = await c.get("/api/wallet")
    body = r.json()
    assert r.status_code == 200
    assert body["balance_usdc"] == 50.0
    assert body["per_call_cap_usdc"] > 0
    assert body["account"]


def test_parse_pay_balance_output():
    from cockpit.wallet import _parse_usdc
    # pay account list / whoami prints a USDC figure; parser is tolerant
    assert _parse_usdc("shopify_owner  devnet  12.50 USDC") == 12.5
    assert _parse_usdc("no balance here") is None
```

**Impl:** `cockpit/wallet.py`:
```python
from __future__ import annotations

import os
import re
import subprocess

import httpx

PAY_ACCOUNT = os.environ.get("COCKPIT_PAY_ACCOUNT", "shopify_owner")
PER_CALL_CAP_USDC = float(os.environ.get("COCKPIT_PER_CALL_CAP_USDC", "0.50"))
SHOPIFY_DTU_URL = os.environ.get("COCKPIT_SHOPIFY_DTU_URL", "http://localhost:8002")

_USDC_RE = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*USDC", re.IGNORECASE)


def _parse_usdc(text: str) -> float | None:
    match = _USDC_RE.search(text)
    return float(match.group(1)) if match else None


def read_balance_usdc() -> float | None:
    """Best-effort balance read via the pay CLI for the configured account."""
    try:
        proc = subprocess.run(
            ["pay", "--account", PAY_ACCOUNT, "account", "list"],
            capture_output=True, text=True, timeout=8,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return _parse_usdc(proc.stdout or "")


def read_revenue_usdc() -> float | None:
    """Optional reconcile against Shopify DTU (:8002). Best-effort."""
    try:
        resp = httpx.get(f"{SHOPIFY_DTU_URL}/admin/orders", timeout=2.0)
        resp.raise_for_status()
        orders = resp.json()
    except Exception:
        return None
    if not isinstance(orders, list):
        return None
    total = 0.0
    for o in orders:
        try:
            total += float(o.get("amount_usdc", 0) or 0)
        except (TypeError, ValueError):
            continue
    return total


def wallet_snapshot() -> dict[str, object]:
    return {
        "account": PAY_ACCOUNT,
        "balance_usdc": read_balance_usdc(),
        "revenue_usdc": read_revenue_usdc(),
        "per_call_cap_usdc": PER_CALL_CAP_USDC,
    }
```
Edit `cockpit/main.py` to add the route (import the *module*, not the functions, so monkeypatch on the module attributes is honored):
```python
from cockpit import wallet


@app.get("/api/wallet")
async def wallet_endpoint() -> dict[str, object]:
    return {
        "account": wallet.PAY_ACCOUNT,
        "balance_usdc": wallet.read_balance_usdc(),
        "revenue_usdc": wallet.read_revenue_usdc(),
        "per_call_cap_usdc": wallet.PER_CALL_CAP_USDC,
    }
```

**Pass:** `pytest tests/test_cockpit_sse.py -q` all green.

**Commit:** `feat(cockpit): /api/wallet via pay CLI balance + revenue reconcile

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`

---

## Task 4 — Resurrect the Monitor page (static HTML with stable ids)

**Files:** `cockpit/static/cockpit.html` (new), `cockpit/main.py` (edit), `tests/test_cockpit_sse.py` (edit)

Source the markup + full `<style>` from `dashboard-prototype/index.html`. Copy the entire `<style>` block (lines ~14–1351) verbatim — it defines the palette (`--bg`, `--accent`, `--ok`, `--bad`, `--warn`) and every class this page uses: `.topbar`, `.wallet-chip`, `#walletBalance`, `.hero`, `.hero-sentence`, `.stats`, `.stat`, `.stat-big`, `.bar`, `.winners`, `.ad`, `.ad-thumb`, `.ad-body`, `.ad-state` (`state-winning`/`state-tiring`/`state-stopped`/`state-rejected`/`state-review`), `.ad-hook`, `.metrics`, `.others`, `.split`, `.panel`, `.feed` (`icon shipped`/`scaled`/`killed`/`rotated`/`regen`/`blocked`), `.guard`, `.big-stats`, `.big-stat`, `.toast`.

Take the Monitor markup from `section.screen[data-screen="4"]` (prototype lines ~1459–1632) as the page body. **Add these stable ids** (none exist in the prototype Monitor markup today, so add them):

- Topbar chip balance: reuse existing `id="walletBalance"` (prototype line 1374); make the chip always visible.
- Wallet panel (new `card` block inserted into `.stats`): `id="cockpit-wallet-balance"`, `id="cockpit-revenue"`, `id="cockpit-spend-image"` (a `.bar > span`), `id="cockpit-spend-budget"` (a `.bar > span`), `id="cockpit-cap"`.
- Crew panel (new `.panel` in the `.split`): rows `id="cockpit-crew-strategist"`, `id="cockpit-crew-creator"`, `id="cockpit-crew-editor"` (each shows last-fired · calls · cost).
- Thought ticker: the `.hero-sentence` element gets `id="cockpit-thought"`.
- Ad grid: the `.winners` section gets `id="cockpit-ad-grid"` and is emptied (cards injected by JS).
- Activity feed: the `.feed` `<ul>` gets `id="cockpit-feed"` and is emptied.
- Profit card: a hidden `.big-stats` block `id="cockpit-profit-card"` with `style="display:none"` containing `id="cockpit-profit-spent"`, `id="cockpit-profit-earned"`, `id="cockpit-profit-surplus"`, `id="cockpit-profit-tx"`.
- Payment Debugger: `<a id="cockpit-open-debugger" class="btn accent" href="http://127.0.0.1:1402/" target="_blank" rel="noopener">Open Payment Debugger</a>` placed in the Monitor header button row (replacing the prototype's "Adjust budget"/"Pause agent" pair).

Strip the prototype's demo `<script>` (state machine, `submitUrl`, `mockPay`, keyboard nav). The wiring script comes in Task 5. Keep only screen 4 markup; the other screens may be omitted entirely (non-goal §7) — the page is a single Monitor view. Keep the `<header class="topbar">` with the always-visible wallet chip.

Add to `cockpit/main.py`:
```python
from pathlib import Path

from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "cockpit.html", media_type="text/html")
```

**Test (write first):** append
```python
@pytest.mark.asyncio
async def test_index_contains_all_panel_ids():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        r = await c.get("/")
    assert r.status_code == 200
    html = r.text
    for pid in [
        "cockpit-wallet-balance", "cockpit-revenue", "cockpit-spend-image",
        "cockpit-spend-budget", "cockpit-cap", "cockpit-crew-strategist",
        "cockpit-crew-creator", "cockpit-crew-editor", "cockpit-thought",
        "cockpit-ad-grid", "cockpit-feed", "cockpit-profit-card",
        "cockpit-open-debugger",
    ]:
        assert pid in html, f"missing panel id: {pid}"
    assert "http://127.0.0.1:1402/" in html
    assert "EventSource('/api/timeline')" in html or 'EventSource("/api/timeline")' in html
```
(The `EventSource` assertion will fail until Task 5 adds the script — write Task 4 markup now; this test goes green after Task 5. Split: assert ids in Task 4, add the EventSource assertion in Task 5. For Task 4's commit, drop the last assertion; re-add it in Task 5.)

**Verification:** `curl -s http://127.0.0.1:8501/ | grep -c "cockpit-ad-grid"` returns `1`; page renders with the prototype's cream/amber palette.

**Pass:** `pytest tests/test_cockpit_sse.py::test_index_contains_all_panel_ids -q` green (id assertions only).

**Commit:** `feat(cockpit): resurrect prototype Monitor screen with stable panel ids

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`

---

## Task 5 — Wire the page: EventSource subscriber + per-panel renderers

**Files:** `cockpit/static/cockpit.html` (edit — append wiring `<script>`), `tests/test_cockpit_sse.py` (edit — re-enable EventSource assertion)

**Impl:** append this exact `<script>` before `</body>` in `cockpit/static/cockpit.html`. It is the complete wiring. Field access matches shared-contracts §4 (`event.agent`, `event.action`, `event.thought`, `event.cost_usdc`, `event.tx_sig`, `event.args`, `event.result`). Ad id resolves from `args.ad_id ?? result.ad_id`. Revenue/profit amounts read from `result`/`args` with fallbacks.

```html
<script>
(function () {
  // ── live state ──────────────────────────────────────────
  const ICON = { shipped:"shipped", scaled:"scaled", killed:"killed",
                 rotated:"rotated", regenerated:"regen", creative_rejected:"blocked" };
  const STATE_CLASS = { scaled:"state-winning", killed:"state-stopped",
                        rotated:"state-tiring", regenerated:"state-review",
                        creative_rejected:"state-rejected", shipped:"state-review" };
  const STATE_LABEL = { scaled:"SCALE", killed:"KILL", rotated:"ROTATE",
                        regenerated:"REGEN", creative_rejected:"REJECTED",
                        shipped:"In review" };
  const spend = { image: 0, budget: 0 };
  let revenue = 0;
  const cards = {};                 // ad_id -> {el, hook}
  const crew = { strategist:{n:0,cost:0,last:""}, creator:{n:0,cost:0,last:""},
                 editor:{n:0,cost:0,last:""} };

  const $ = (id) => document.getElementById(id);
  const usd = (n) => "$" + Number(n || 0).toFixed(2);
  const adId = (e) => (e.args && e.args.ad_id) || (e.result && e.result.ad_id) || null;

  // ── wallet poll ─────────────────────────────────────────
  async function pollWallet() {
    try {
      const w = await (await fetch("/api/wallet")).json();
      if (w.balance_usdc != null) {
        $("cockpit-wallet-balance").textContent = usd(w.balance_usdc);
        const chip = $("walletBalance");
        if (chip) chip.textContent = usd(w.balance_usdc);
      }
      if (w.revenue_usdc != null) { revenue = Math.max(revenue, w.revenue_usdc); }
      if (w.per_call_cap_usdc != null) $("cockpit-cap").textContent = usd(w.per_call_cap_usdc);
      renderRevenue();
    } catch (_) {}
  }
  function renderRevenue() { $("cockpit-revenue").textContent = usd(revenue); }
  function renderSpend() {
    const tot = Math.max(0.01, spend.image + spend.budget);
    const imgEl = $("cockpit-spend-image"), budEl = $("cockpit-spend-budget");
    if (imgEl) imgEl.style.width = (100 * spend.image / tot).toFixed(0) + "%";
    if (budEl) budEl.style.width = (100 * spend.budget / tot).toFixed(0) + "%";
  }

  // ── type-on thought ticker ──────────────────────────────
  let typeTimer = null;
  function typeThought(text) {
    const el = $("cockpit-thought");
    if (!el || !text) return;
    clearInterval(typeTimer);
    el.textContent = "";
    let i = 0;
    typeTimer = setInterval(() => {
      el.textContent = text.slice(0, ++i);
      if (i >= text.length) clearInterval(typeTimer);
    }, 18);
  }

  // ── crew panel ──────────────────────────────────────────
  function renderCrew(role) {
    const el = $("cockpit-crew-" + role);
    if (!el) return;
    const c = crew[role];
    el.querySelector(".v").textContent = `${c.n} calls · ${usd(c.cost)} · ${c.last || "—"}`;
  }

  // ── ad grid ─────────────────────────────────────────────
  function ensureCard(id, e) {
    if (cards[id]) return cards[id];
    const grid = $("cockpit-ad-grid");
    const art = document.createElement("article");
    art.className = "ad";
    const hook = (e.result && e.result.hook) || (e.args && e.args.hook) || id;
    art.innerHTML = `
      <div class="ad-thumb">${e.asset_preview ? `<img src="${e.asset_preview}" alt="ad">` : id}</div>
      <div class="ad-body">
        <span class="ad-state state-review">In review</span>
        <div class="ad-hook">${hook}</div>
      </div>`;
    grid.appendChild(art);
    cards[id] = { el: art, hook };
    return cards[id];
  }
  function badgeCard(id, action, e) {
    const card = ensureCard(id, e);
    const state = card.el.querySelector(".ad-state");
    state.className = "ad-state " + (STATE_CLASS[action] || "state-review");
    state.textContent = STATE_LABEL[action] || action;
    if (action === "killed" || action === "creative_rejected") card.el.style.opacity = "0.5";
  }

  // ── activity feed ───────────────────────────────────────
  function pushFeed(e) {
    const ul = $("cockpit-feed");
    if (!ul) return;
    const li = document.createElement("li");
    const icon = ICON[e.action];
    const cost = e.cost_usdc ? usd(e.cost_usdc) : (e.tx_sig ? "on-chain" : "—");
    li.innerHTML = `
      <span class="when">now</span>
      <span class="what">${icon ? `<span class="icon ${icon}">${e.action}</span>` : ""}${e.thought || e.action}</span>
      <span class="cost">${cost}</span>`;
    ul.insertBefore(li, ul.firstChild);
    while (ul.children.length > 30) ul.removeChild(ul.lastChild);
  }

  // ── profit card ─────────────────────────────────────────
  function renderProfit(e) {
    const card = $("cockpit-profit-card");
    if (!card) return;
    card.style.display = "grid";
    if (e.action === "run_complete") {
      const r = e.result || {};
      if (r.spent_usdc != null) $("cockpit-profit-spent").textContent = usd(r.spent_usdc);
      if (r.earned_usdc != null) $("cockpit-profit-earned").textContent = usd(r.earned_usdc);
    }
    if (e.action === "surplus_returned") {
      const r = e.result || {};
      if (r.surplus_usdc != null) $("cockpit-profit-surplus").textContent = usd(r.surplus_usdc);
      if (e.tx_sig) $("cockpit-profit-tx").textContent = e.tx_sig;
    }
  }

  // ── dispatch one event ──────────────────────────────────
  function handle(e) {
    if (e.agent && crew[e.agent]) {
      crew[e.agent].n += 1;
      crew[e.agent].cost += Number(e.cost_usdc || 0);
      crew[e.agent].last = (e.ts || "").slice(11, 19) || "now";
      renderCrew(e.agent);
    }
    if (e.agent === "ads-manager" && e.thought) typeThought(e.thought);

    switch (e.action) {
      case "creative_generated": spend.image += Number(e.cost_usdc || 0); renderSpend(); break;
      case "topup": spend.budget += Number(e.cost_usdc || 0); renderSpend(); break;
      case "order_seen":
        revenue += Number((e.result && e.result.amount_usdc) || (e.args && e.args.amount_usdc) || 0);
        renderRevenue(); break;
      case "shipped": { const id = adId(e); if (id) ensureCard(id, e); break; }
      case "killed": case "scaled": case "rotated":
      case "regenerated": case "creative_rejected": {
        const id = adId(e); if (id) badgeCard(id, e.action, e); break; }
      case "run_complete": case "surplus_returned": renderProfit(e); break;
    }
    if (ICON[e.action] || e.thought) pushFeed(e);
  }

  // ── subscribe ───────────────────────────────────────────
  const es = new EventSource('/api/timeline');
  es.onmessage = (msg) => { try { handle(JSON.parse(msg.data)); } catch (_) {} };

  pollWallet();
  setInterval(pollWallet, 4000);
})();
</script>
```

Re-enable the final assertion in `tests/test_cockpit_sse.py::test_index_contains_all_panel_ids`:
```python
    assert "EventSource('/api/timeline')" in html
```

**Verification:**
1. `curl -s http://127.0.0.1:8501/ | grep -o "EventSource('/api/timeline')"` → matches.
2. End-to-end (manual): start `uvicorn cockpit.main:app --port 8501`, open `http://127.0.0.1:8501/`, then
   `curl -s -X POST http://127.0.0.1:8501/api/timeline -H 'content-type: application/json' -d '{"ts":"2026-05-29T12:00:00Z","agent":"ads-manager","action":"shipped","thought":"Shipped 5 ad variants after reading the brand.","args":{"ad_id":"ad_1","hook":"The candle that turns your couch into a retreat."},"cost_usdc":0.0}'`
   → the thought types into `#cockpit-thought`, a card appears in `#cockpit-ad-grid`, a row appears in `#cockpit-feed`.
   Then `... -d '{"agent":"ads-manager","action":"scaled","args":{"ad_id":"ad_1"}}'` → the card flips to SCALE/state-winning.
   Then `... -d '{"agent":"ads-manager","action":"run_complete","result":{"spent_usdc":47.30,"earned_usdc":162.0}}'` and `... -d '{"agent":"ads-manager","action":"surplus_returned","result":{"surplus_usdc":114.70},"tx_sig":"5xy...abc"}'` → `#cockpit-profit-card` becomes visible with spent/earned/surplus/tx.

**Pass:** `pytest tests/test_cockpit_sse.py -q` fully green.

**Commit:** `feat(cockpit): wire Monitor panels to EventSource('/api/timeline')

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`

---

## Task 6 — Decommission Streamlit; launch cockpit in start_all.sh

**Files:** `scripts/start_all.sh` (edit)

**Impl:** in `scripts/start_all.sh`, replace every Streamlit launch of `dashboard/app.py` with a uvicorn launch of `cockpit.main:app` on `$DASHBOARD_PORT` (default 8501). Two call sites:

- `start_background()` — replace:
  ```bash
  PYTHONPATH="$ROOT" nohup "$streamlit_bin" run dashboard/app.py --server.port "$DASHBOARD_PORT" --server.headless true >"$RUN_DIR/dashboard.log" 2>&1 &
  echo "$!" >"$RUN_DIR/dashboard.pid"
  ```
  with:
  ```bash
  PYTHONPATH="$ROOT" nohup "$uvicorn_bin" cockpit.main:app --port "$DASHBOARD_PORT" >"$RUN_DIR/cockpit.log" 2>&1 &
  echo "$!" >"$RUN_DIR/dashboard.pid"
  ```
  Drop the now-unused `streamlit_bin` resolution line (`streamlit_bin="$(resolve_bin streamlit)"`).

- `start_tmux()` — replace the third `split-window` body:
  ```bash
  "cd '$ROOT' && PYTHONPATH='$ROOT' $(resolve_bin streamlit) run dashboard/app.py --server.port $DASHBOARD_PORT --server.headless true"
  ```
  with:
  ```bash
  "cd '$ROOT' && PYTHONPATH='$ROOT' $(resolve_bin uvicorn) cockpit.main:app --port $DASHBOARD_PORT"
  ```

Keep the final `echo "dashboard -> http://localhost:$DASHBOARD_PORT"` line (it now points at the cockpit). Leave `dashboard/` source in the tree (decommissioned, not deleted) so nothing else breaks.

**Verification:**
- `bash -n scripts/start_all.sh` (syntax check) passes.
- `grep -c "streamlit" scripts/start_all.sh` returns `0`.
- `grep -c "cockpit.main:app" scripts/start_all.sh` returns `2`.
- Smoke: run `scripts/start_all.sh`, then `curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8501/` returns `200` and `curl -sI http://127.0.0.1:8501/api/timeline | grep -i content-type` shows `text/event-stream`.

**Pass:** `pytest -q` (full suite) stays green — cockpit added no breakage; old `dashboard/` tests (if any under `tests/`) still pass because the source remains.

**Commit:** `chore(cockpit): launch FastAPI cockpit on :8501, retire Streamlit dashboard

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`

---

## Self-Review — panel → task mapping

| Cockpit panel (master §4.3) | DOM id(s) | Driving event(s) (shared-contracts §4) | Task(s) |
|---|---|---|---|
| **Wallet** — balance, per-call cap | `#cockpit-wallet-balance`, `#cockpit-cap`, topbar `#walletBalance` | `GET /api/wallet` poll (`pay get_balance`) | 3 (endpoint), 5 (`pollWallet`) |
| **Wallet** — spend-by-category bars | `#cockpit-spend-image`, `#cockpit-spend-budget` | `creative_generated` (image), `topup` (ad-budget) `cost_usdc` | 5 (`renderSpend`) |
| **Wallet** — REVENUE | `#cockpit-revenue` | `order_seen` (+ best-effort `/api/wallet` reconcile) | 3, 5 (`renderRevenue`) |
| **Crew** — Strategist/Creator/Editor | `#cockpit-crew-strategist`, `#cockpit-crew-creator`, `#cockpit-crew-editor` | every event's `agent` field (last-fired, calls, cost) | 5 (`renderCrew`) |
| **Current-thought ticker** | `#cockpit-thought` | `ads-manager` events' `thought` (type-on) | 5 (`typeThought`) |
| **Ad grid** — lifecycle + KILL/SCALE/REGEN/ROTATE badges | `#cockpit-ad-grid` | `shipped` (add), `killed`/`scaled`/`rotated`/`regenerated`/`creative_rejected` (badge) | 5 (`ensureCard`/`badgeCard`) |
| **Profit card** — spent/earned/surplus | `#cockpit-profit-card` (+ `-spent`/`-earned`/`-surplus`/`-tx`) | `run_complete`, `surplus_returned` | 4 (markup), 5 (`renderProfit`) |
| **Open Payment Debugger** | `#cockpit-open-debugger` → `http://127.0.0.1:1402/` | static anchor `target="_blank"` | 4 |
| **Activity feed** (bonus, reuses `.feed`) | `#cockpit-feed` | all badge-able actions + any `thought` | 5 (`pushFeed`) |
| **SSE endpoint** `GET /api/timeline` (+ `POST` ingest) | — | serves shared-contracts §4 sink #1 | 1 (bus), 2 (stream + ingest) |

Every master §4.3 panel and the §4 SSE endpoint maps to a task with a test or verification. Acceptance A1–A8 (spec §6) are covered: A1 page+ids → T4; A2 content-type → T2; A3 injected event on stream → T2; A4 thought/ad-grid update → T5; A5 wallet balance → T3/T5; A6 profit card → T4/T5; A7 debugger button → T4; A8 decommission → T6.
