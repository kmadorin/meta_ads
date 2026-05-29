"""One-shot: generate real product PNGs via OpenRouter, repoint storefront DB.

Demo helper. Generates one image per .svg slug into shopify_dtu/static/img/<slug>.png
and UPDATEs products.image_url to the .png path.
"""
from __future__ import annotations

import asyncio
import base64
import os
import sqlite3
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
IMG_DIR = ROOT / "shopify_dtu" / "static" / "img"
DB = ROOT / "shopify_dtu" / "shopify.sqlite"

PROMPTS = {
    "linden": "A glass jar of light golden linden honey on rustic wood, soft natural daylight, artisanal Eastern European apiary product, warm tones, UGC food photography, no text",
    "acacia": "A glass jar of crystal-clear pale acacia honey on a wooden table, bright daylight, premium artisanal product, no text",
    "sunflower": "A glass jar of rich golden sunflower honey with sunflowers in soft background, warm light, artisanal product photo, no text",
    "meadow": "A glass jar of amber wildflower meadow honey surrounded by dried wildflowers, rustic warm light, artisanal product photo, no text",
    "propolis": "A small amber dropper bottle of dark propolis tincture on rustic wood, moody warm light, natural wellness product, no text",
    "pollen": "A wooden bowl of golden raw bee pollen granules on linen, soft daylight, natural superfood product photo, no text",
    "perga": "A small dish of dark fermented bee bread perga granules on rustic wood, warm light, artisanal superfood photo, no text",
}


async def gen_one(client: httpx.AsyncClient, slug: str, prompt: str, key: str) -> str | None:
    try:
        resp = await client.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json={
                "model": "google/gemini-2.5-flash-image",
                "messages": [{"role": "user", "content": f"Generate an ad image: {prompt}"}],
                "modalities": ["image", "text"],
            },
            timeout=90,
        )
        resp.raise_for_status()
        data = resp.json()
        b64 = data["choices"][0]["message"]["images"][0]["image_url"]["url"].split(",", 1)[1]
        out = IMG_DIR / f"{slug}.png"
        out.write_bytes(base64.b64decode(b64))
        print(f"OK   {slug} -> {out} ({out.stat().st_size} bytes)")
        return slug
    except Exception as exc:
        print(f"FAIL {slug}: {exc}")
        return None


async def main() -> None:
    key = os.environ.get("OPENROUTER_API_KEY") or os.environ.get("OPENAI_API_KEY", "")
    if not key:
        raise SystemExit("no OPENROUTER_API_KEY / OPENAI_API_KEY")
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    async with httpx.AsyncClient() as client:
        done = await asyncio.gather(*(gen_one(client, s, p, key) for s, p in PROMPTS.items()))
    ok = [s for s in done if s]
    # repoint DB: .svg -> .png for every successfully generated slug
    con = sqlite3.connect(DB)
    for slug in ok:
        con.execute(
            "UPDATE products SET image_url=? WHERE image_url=?",
            (f"/storefront/static/img/{slug}.png", f"/storefront/static/img/{slug}.svg"),
        )
    con.commit()
    con.close()
    print(f"repointed {len(ok)} slugs in DB")


if __name__ == "__main__":
    asyncio.run(main())
