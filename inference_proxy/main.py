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
    """68-byte 1x1 transparent PNG used as a fallback when no image key is set."""
    sig = b"\x89PNG\r\n\x1a\n"

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    ihdr = chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0))
    raw = b"\x00\x00\x00\x00\x00"  # filter byte + RGBA
    idat = chunk(b"IDAT", zlib.compress(raw))
    iend = chunk(b"IEND", b"")
    return sig + ihdr + idat + iend


def generate_image_bytes(prompt: str, size: str = "1024x1024") -> bytes:
    """PNG bytes for a prompt.

    Uses OpenRouter google/gemini-2.5-flash-image when OPENROUTER_API_KEY or
    OPENAI_API_KEY is set to a real value; otherwise returns the 68-byte
    placeholder PNG (hackathon fallback). `size` is accepted for API
    compatibility but not yet forwarded to the model (single size only).
    """
    key = os.environ.get("OPENROUTER_API_KEY") or os.environ.get("OPENAI_API_KEY", "")
    if not key or key.startswith("sk-...") or key == "REPLACE_ME":
        log.warning("no real image key set — returning placeholder PNG")
        return _placeholder_png()
    try:
        import httpx

        resp = httpx.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json={
                "model": "google/gemini-2.5-flash-image",
                "messages": [{"role": "user", "content": f"Generate an ad image: {prompt}"}],
                "modalities": ["image", "text"],
            },
            timeout=60,
        )
        resp.raise_for_status()
        data = resp.json()
        images = data["choices"][0]["message"]["images"]
        b64 = images[0]["image_url"]["url"].split(",", 1)[1]
        return base64.b64decode(b64)
    except Exception as exc:  # pragma: no cover - network path
        log.exception("OpenRouter generation failed: %s — placeholder", exc)
        return _placeholder_png()


app = FastAPI(title="inference_proxy")
app.add_middleware(X402Middleware, resolver=inference_resolver)


@app.get("/")
async def root() -> dict[str, str]:
    return {"service": "inference_proxy", "status": "ok"}


@app.get("/healthz")
async def healthz() -> dict[str, bool]:
    return {"ok": True}


@app.post("/v1/images/generate")
async def generate(request: Request) -> JSONResponse:
    body = await request.json()
    prompt = body.get("prompt")
    size = body.get("size", "1024x1024")
    if not prompt or not isinstance(prompt, str):
        raise HTTPException(status_code=400, detail="prompt required")

    digest = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
    cache_dir = _cache_dir()
    path = cache_dir / f"{digest}.png"

    cache_hit = path.exists()
    if not cache_hit:
        png_bytes = generate_image_bytes(prompt, size)
        path.write_bytes(png_bytes)

    host = request.headers.get("host", "localhost:8001")
    scheme = request.url.scheme
    url = f"{scheme}://{host}/img/{digest}.png"
    return JSONResponse(
        {"url": url, "cache_hit": cache_hit, "cost_usdc": 0.039, "prompt_sha256": digest}
    )


# Static mount must be added after route declarations so the route handler
# above wins on POST. GET /img/<hash>.png falls through to StaticFiles.
app.mount("/img", StaticFiles(directory=str(_cache_dir())), name="img")
