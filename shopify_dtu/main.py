from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from shopify_dtu.db import init_db, load_seed
from shopify_dtu.errors import register_error_handlers

STATIC_DIR = Path(__file__).parent / "static"


def register_routes(app: FastAPI) -> None:
    from shopify_dtu.routes import attribution, checkout, orders, products, storefront_ui

    app.include_router(products.router)
    app.include_router(checkout.router)
    app.include_router(orders.router)
    app.include_router(attribution.router)
    app.include_router(storefront_ui.router)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    load_seed()
    from shopify_dtu.order_sim import order_sim_loop

    app.state.sim_task = asyncio.create_task(order_sim_loop())
    try:
        yield
    finally:
        task = getattr(app.state, "sim_task", None)
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass


app = FastAPI(title="shopify_dtu", lifespan=lifespan)
register_error_handlers(app)


@app.get("/healthz")
async def healthz() -> dict[str, bool]:
    return {"ok": True}


# Static assets (CSS/JS/placeholder images)
STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/storefront/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

register_routes(app)


@app.get("/", response_class=HTMLResponse)
async def _root_placeholder() -> str:
    # Replaced by storefront_ui.router GET / in Task 8; this is only reached
    # if storefront_ui has not yet registered a "/" route.
    return "<!doctype html><title>Apitherapy</title><h1>Apitherapy</h1>"
