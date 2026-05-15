from __future__ import annotations

import json
from typing import Any

from fastapi import Request


async def parse_meta_form(request: Request) -> dict[str, Any]:
    form = await request.form()
    parsed: dict[str, Any] = {}
    for key, value in form.multi_items():
        if isinstance(value, str):
            stripped = value.lstrip()
            if stripped.startswith("{") or stripped.startswith("["):
                try:
                    parsed[key] = json.loads(value)
                    continue
                except json.JSONDecodeError:
                    pass
        parsed[key] = value
    return parsed
