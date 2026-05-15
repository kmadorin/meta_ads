from __future__ import annotations

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from httpx import ASGITransport, AsyncClient

from dtu.errors import register_error_handlers


@pytest.fixture
def app():
    app = FastAPI()
    register_error_handlers(app)

    @app.get("/raise")
    async def raise_http():
        raise HTTPException(status_code=400, detail="bad thing")

    @app.get("/validate")
    async def validate():
        raise RequestValidationError([])

    return app


@pytest.mark.asyncio
async def test_404_returns_meta_shape(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as client:
        response = await client.get("/does-not-exist")
    assert response.status_code == 404
    body = response.json()
    assert set(body["error"].keys()) == {"message", "code", "error_subcode"}
    assert body["error"]["code"] == 100


@pytest.mark.asyncio
async def test_http_exception_returns_meta_shape(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as client:
        response = await client.get("/raise")
    assert response.status_code == 400
    assert response.json() == {
        "error": {
            "message": "bad thing",
            "code": 100,
            "error_subcode": None,
        }
    }


@pytest.mark.asyncio
async def test_validation_error_returns_meta_shape(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as client:
        response = await client.get("/validate")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == 100
