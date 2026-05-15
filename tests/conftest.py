from __future__ import annotations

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
    from dtu.main import app
    from httpx import ASGITransport, AsyncClient

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as test_client:
        yield test_client
