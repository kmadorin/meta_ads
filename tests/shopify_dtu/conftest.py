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
    db_module.load_seed()
    yield


@pytest_asyncio.fixture
async def client():
    from httpx import ASGITransport, AsyncClient

    from shopify_dtu.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        yield c
