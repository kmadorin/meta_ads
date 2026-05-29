"""Inference proxy service (port 8001).

x402-gated `POST /v1/images/generate` — settles $0.039 USDC then returns a
cached or newly-generated PNG URL. Cache key is SHA256(prompt). Cache hits
still emit 402 then settle (recorded in tx_log.note by the caller; this
service does not write to the DTU DB).

Static mount: `/img/<hash>.png` serves files from IMAGE_PROXY_CACHE_DIR.
"""
from __future__ import annotations

import base64
import hashlib
import logging
import os
import struct
import zlib
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from dtu.x402_asgi import X402Middleware, inference_resolver

log = logging.getLogger("inference_proxy")


def _cache_dir() -> Path:
    p = Path(os.environ.get("IMAGE_PROXY_CACHE_DIR", "inference_proxy/cache"))
    p.mkdir(parents=True, exist_ok=True)
    return p


def _placeholder_png() -> bytes:
    """1x1 transparent PNG used as a fallback when no OpenAI key is configured."""
    sig = b"\x89PNG\r\n\x1a\n"

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    ihdr = chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0))
    raw = b"\x00\x00\x00\x00\x00"  # filter byte + RGBA
    idat = chunk(b"IDAT", zlib.compress(raw))
    iend = chunk(b"IEND", b"")
    return sig + ihdr + idat + iend


def generate_image_bytes(prompt: str) -> bytes:
    """Generate PNG bytes for a prompt.

    Calls OpenAI gpt-image-1 when OPENAI_API_KEY looks real. Otherwise logs a
    warning and returns a placeholder PNG (hackathon fallback).
    """
    key = os.environ.get("OPENAI_API_KEY", "")
    if not key or key.startswith("sk-...") or key == "REPLACE_ME":
        log.warning("OPENAI_API_KEY missing or placeholder — returning placeholder PNG")
        return _placeholder_png()
    try:
        from openai import OpenAI

        client = OpenAI(api_key=key)
        resp = client.images.generate(model="gpt-image-1", prompt=prompt, size="1024x1024", n=1)
        b64 = resp.data[0].b64_json
        return base64.b64decode(b64)
    except Exception as exc:  # pragma: no cover - network path
        log.exception("OpenAI generation failed: %s — falling back to placeholder", exc)
        return _placeholder_png()


app = FastAPI(title="inference_proxy")
app.add_middleware(X402Middleware, resolver=inference_resolver)


@app.get("/")
async def root() -> dict[str, str]:
    return {"service": "inference_proxy", "status": "ok"}


@app.post("/image/generate")
async def generate(request: Request) -> JSONResponse:
    body = await request.json()
    prompt = body.get("prompt")
    if not prompt or not isinstance(prompt, str):
        raise HTTPException(status_code=400, detail="prompt required")

    digest = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
    cache_dir = _cache_dir()
    path = cache_dir / f"{digest}.png"

    cache_hit = path.exists()
    if not cache_hit:
        png_bytes = generate_image_bytes(prompt)
        path.write_bytes(png_bytes)

    host = request.headers.get("host", "localhost:8001")
    scheme = request.url.scheme
    url = f"{scheme}://{host}/img/{digest}.png"
    return JSONResponse({"url": url, "cache_hit": cache_hit})


# Static mount must be added after route declarations so the route handler
# above wins on POST. GET /img/<hash>.png falls through to StaticFiles.
app.mount("/img", StaticFiles(directory=str(_cache_dir())), name="img")
