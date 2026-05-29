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
