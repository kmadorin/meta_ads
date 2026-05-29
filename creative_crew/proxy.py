"""inference_proxy client for the Creator agent.

Production path: shell the pay MCP `curl` tool, which handles the x402
402->sign->settle handshake against inference_proxy /v1/images/generate
(shared-contracts §1, §2). P3 builds against `stub_generate_image`; real
wiring is finalized in P5.
"""
from __future__ import annotations

import asyncio
import json
import os

IMAGE_URL = os.environ.get("INFERENCE_PROXY_URL", "http://localhost:8001") + "/v1/images/generate"
IMAGE_COST_USDC = 0.039


async def stub_generate_image(prompt: str) -> dict:
    """Deterministic stand-in used in P3 tests / standalone dev."""
    return {"url": "http://localhost:8001/img/stub.png", "cache_hit": False, "cost_usdc": IMAGE_COST_USDC}


async def _run_argv(argv: list[str]) -> str:
    """Run a subprocess, return stdout. Seam for tests to monkeypatch."""
    proc = await asyncio.create_subprocess_exec(
        *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    out, err = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"pay curl failed ({proc.returncode}): {err.decode()[:400]}")
    return out.decode()


async def generate_image(prompt: str, account: str = "shopify_owner") -> dict:
    """Pay-per-image via the pay MCP curl tool. Returns {url, cache_hit, cost_usdc}."""
    body = json.dumps({"prompt": prompt, "size": "1024x1024"})
    argv = ["pay", "--account", account, "curl", "-s", "-X", "POST", IMAGE_URL,
            "-H", "Content-Type: application/json", "-d", body]
    raw = await _run_argv(argv)
    data = json.loads(raw)
    data.setdefault("cost_usdc", IMAGE_COST_USDC)
    return data
