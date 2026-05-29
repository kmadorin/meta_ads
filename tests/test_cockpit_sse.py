from __future__ import annotations

import json

import httpx
import pytest

import cockpit.main as cockpit_main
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


def test_bus_subscribe_with_replay_does_not_duplicate_startup_event():
    from cockpit.bus import EventBus

    bus = EventBus()
    queue, replay = bus.subscribe_with_replay()
    event = {"action": "order_seen", "result": {"amount_usdc": 3.0}}

    bus.publish(event)

    assert replay == []
    assert queue.get_nowait() == event


@pytest.mark.asyncio
async def test_timeline_content_type_and_replay():
    cockpit_main.bus._buffer.clear()
    ev = {
        "ts": "2026-05-29T00:00:00Z",
        "agent": "ads-manager",
        "action": "plan",
        "thought": "thinking",
        "cost_usdc": 0.0,
    }
    post = await cockpit_main.ingest(ev)
    assert post.status_code == 202
    resp = await cockpit_main.timeline(_NeverDisconnectedRequest())
    assert resp.media_type == "text/event-stream"
    try:
        text = await anext(resp.body_iterator)
    finally:
        await resp.body_iterator.aclose()
    assert text.startswith("data: ")
    payload = json.loads(text[len("data: ") :].split("\n\n")[0])
    assert payload["action"] == "plan"
    assert payload["thought"] == "thinking"


@pytest.mark.asyncio
async def test_timeline_http_post_appends_event():
    cockpit_main.bus._buffer.clear()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        posted = {"ts": "2026-05-29T00:02:00Z", "agent": "ads-manager", "action": "plan"}
        r = await c.post("/api/timeline", json=posted)

    assert r.status_code == 202
    assert cockpit_main.bus.recent()[-1]["action"] == "plan"


@pytest.mark.asyncio
async def test_posted_event_reaches_open_stream():
    bus = cockpit_main.bus
    bus._buffer.clear()
    resp = await cockpit_main.timeline(_NeverDisconnectedRequest())
    posted = {
        "ts": "2026-05-29T00:01:00Z",
        "agent": "ads-manager",
        "action": "shipped",
        "thought": "shipping 5 ads",
        "args": {"ad_id": "ad_1"},
        "cost_usdc": 0.0,
    }
    await cockpit_main.ingest(posted)
    try:
        frame = await anext(resp.body_iterator)
    finally:
        await resp.body_iterator.aclose()
    assert "shipped" in frame
    assert "ad_1" in frame


class _NeverDisconnectedRequest:
    async def is_disconnected(self) -> bool:
        return False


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

    assert _parse_usdc("shopify_owner  devnet  12.50 USDC") == 12.5
    assert _parse_usdc("no balance here") is None


def test_read_revenue_usdc_accepts_shopify_admin_orders_shape(monkeypatch):
    import cockpit.wallet as wallet

    class Resp:
        def raise_for_status(self):
            return None

        def json(self):
            return {"data": [{"amount_usdc": "3.0"}, {"amount_usdc": 2}]}

    monkeypatch.setattr(wallet.httpx, "get", lambda *a, **kw: Resp())

    assert wallet.read_revenue_usdc() == 5.0


@pytest.mark.asyncio
async def test_index_contains_all_panel_ids():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        r = await c.get("/")
    assert r.status_code == 200
    html = r.text
    for pid in [
        "cockpit-wallet-balance",
        "cockpit-revenue",
        "cockpit-spend-image",
        "cockpit-spend-budget",
        "cockpit-cap",
        "cockpit-crew-strategist",
        "cockpit-crew-creator",
        "cockpit-crew-editor",
        "cockpit-thought",
        "cockpit-ad-grid",
        "cockpit-feed",
        "cockpit-profit-card",
        "cockpit-open-debugger",
    ]:
        assert pid in html, f"missing panel id: {pid}"
    assert "http://127.0.0.1:1402/" in html
    assert "EventSource('/api/timeline')" in html
    assert "applyWalletDelta(-Number(e.cost_usdc || 0))" in html
    assert "applyWalletDelta(amount)" in html
