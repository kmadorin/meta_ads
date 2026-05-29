from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI

from dtu.db import init_db
from dtu.errors import register_error_handlers
from dtu.lifecycle import lifecycle_loop
from dtu.x402_asgi import X402Middleware, topup_resolver


def register_routes(app: FastAPI) -> None:
    from dtu.routes import adcreatives, adsets, ads, campaigns, decision_log, seed_peek, sim

    app.include_router(sim.router)
    app.include_router(decision_log.router)
    app.include_router(seed_peek.router)
    app.include_router(campaigns.router)
    app.include_router(adsets.router)
    app.include_router(ads.router)
    app.include_router(adcreatives.router)
    try:
        from dtu.routes import insights
    except ImportError:
        pass
    else:
        app.include_router(insights.router)

    try:
        from dtu.routes import topup
    except ImportError:
        pass
    else:
        app.include_router(topup.router)
    try:
        from dtu.stretch import tiktok, youtube
    except ImportError:
        pass
    else:
        app.include_router(youtube.router)
        app.include_router(tiktok.router)
    from pathlib import Path

    from fastapi.staticfiles import StaticFiles

    from dtu.routes import manager

    app.include_router(manager.router)

    static_dir = Path(__file__).parent / "manager_static"
    static_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/manager/static", StaticFiles(directory=str(static_dir)), name="manager_static")

    # Register the Graph-style catch-all (GET /{node_id}) last so explicit /manager* routes win.
    from dtu.routes import updates

    app.include_router(updates.router)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    app.state.lifecycle_task = asyncio.create_task(lifecycle_loop())
    try:
        yield
    finally:
        task = getattr(app.state, "lifecycle_task", None)
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass


app = FastAPI(title="DTU", lifespan=lifespan)
register_error_handlers(app)
register_routes(app)
app.add_middleware(X402Middleware, resolver=topup_resolver)


@app.get("/")
async def root() -> dict[str, str]:
    return {"service": "dtu", "status": "ok"}
