from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi import Request
from fastapi.responses import FileResponse
from fastapi.responses import JSONResponse
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

from cockpit import wallet
from cockpit.bus import bus

app = FastAPI(title="Creative Roulette Cockpit")
STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "cockpit.html", media_type="text/html")


@app.get("/healthz")
async def healthz() -> dict[str, bool]:
    return {"ok": True}


@app.post("/api/timeline", status_code=202)
async def ingest(event: dict[str, Any]) -> JSONResponse:
    bus.publish(event)
    return JSONResponse({"ok": True}, status_code=202)


@app.get("/api/timeline")
async def timeline(request: Request) -> StreamingResponse:
    queue, replay = bus.subscribe_with_replay()

    async def gen():
        try:
            for past in replay:
                yield f"data: {json.dumps(past)}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield f"data: {json.dumps(event)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            bus.unsubscribe(queue)

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/wallet")
async def wallet_endpoint() -> dict[str, object]:
    return {
        "account": wallet.PAY_ACCOUNT,
        "balance_usdc": wallet.read_balance_usdc(),
        "revenue_usdc": wallet.read_revenue_usdc(),
        "per_call_cap_usdc": wallet.PER_CALL_CAP_USDC,
    }
