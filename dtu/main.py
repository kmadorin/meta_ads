from __future__ import annotations

from fastapi import FastAPI

app = FastAPI(title="DTU")


@app.get("/")
async def root() -> dict[str, str]:
    return {"service": "dtu", "status": "ok"}
