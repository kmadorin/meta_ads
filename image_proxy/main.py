from __future__ import annotations

from fastapi import FastAPI

app = FastAPI(title="image_proxy")


@app.get("/")
async def root() -> dict[str, str]:
    return {"service": "image_proxy", "status": "ok"}
