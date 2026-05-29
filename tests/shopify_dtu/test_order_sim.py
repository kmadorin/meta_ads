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
