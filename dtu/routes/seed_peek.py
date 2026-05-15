from __future__ import annotations

import json
import os
import random
from typing import Any

from fastapi import APIRouter

router = APIRouter()

DEFAULT_SEED_PATH = os.environ.get("SEED_PATH", "seed/seed_ads.json")


@router.get("/seed/peek")
async def peek_seed(n: int = 5, hook: str | None = None) -> dict[str, list[dict[str, Any]]]:
    if not os.path.exists(DEFAULT_SEED_PATH):
        return {"data": []}

    with open(DEFAULT_SEED_PATH) as handle:
        payload = json.load(handle)

    if not isinstance(payload, list):
        return {"data": []}

    rows = payload
    if hook:
        rows = [row for row in rows if row.get("hook_category") == hook]
    random.shuffle(rows)

    data = [
        {
            "page_name": row.get("page_name"),
            "body_text": row.get("body_text"),
            "hook_category": row.get("hook_category"),
            "image_path": row.get("image_path"),
            "approx_ctr": row.get("approx_ctr"),
            "approx_roas": row.get("approx_roas"),
        }
        for row in rows[:n]
    ]
    return {"data": data}
