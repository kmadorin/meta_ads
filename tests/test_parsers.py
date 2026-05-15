from __future__ import annotations

import pytest
from fastapi import FastAPI, Request
from httpx import ASGITransport, AsyncClient

from dtu.parsers import parse_meta_form


@pytest.fixture
def app():
    app = FastAPI()

    @app.post("/echo")
    async def echo(request: Request):
        return await parse_meta_form(request)

    return app


@pytest.mark.asyncio
async def test_plain_form_field_passes_through(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as client:
        response = await client.post("/echo", data={"name": "Hello"})
    assert response.json() == {"name": "Hello"}


@pytest.mark.asyncio
async def test_json_object_string_is_decoded(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as client:
        response = await client.post(
            "/echo",
            data={"targeting": '{"geo_locations":{"countries":["US"]}}'},
        )
    assert response.json() == {"targeting": {"geo_locations": {"countries": ["US"]}}}


@pytest.mark.asyncio
async def test_json_array_string_is_decoded(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as client:
        response = await client.post("/echo", data={"special_ad_categories": '["HOUSING"]'})
    assert response.json() == {"special_ad_categories": ["HOUSING"]}


@pytest.mark.asyncio
async def test_invalid_json_string_left_as_string(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as client:
        response = await client.post("/echo", data={"name": "{not-json"})
    assert response.json() == {"name": "{not-json"}
