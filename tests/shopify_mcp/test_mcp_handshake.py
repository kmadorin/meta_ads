from __future__ import annotations

import httpx
import pytest
import pytest_asyncio

from shopify_mcp import server as srv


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
