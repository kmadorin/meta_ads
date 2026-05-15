from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from dtu.db import get_conn, iso_now, snowflake
from dtu.parsers import parse_meta_form

router = APIRouter()


@router.post("/act_{account_id}/adcreatives")
async def create_adcreative(account_id: str, request: Request, conn=Depends(get_conn)) -> dict[str, str]:
    form = await parse_meta_form(request)
    if "name" not in form or "object_story_spec" not in form:
        raise HTTPException(status_code=400, detail="name and object_story_spec required")

    object_story_spec = form["object_story_spec"]
    if isinstance(object_story_spec, str):
        object_story_spec = {}

    link_data = object_story_spec.get("link_data", {}) if isinstance(object_story_spec, dict) else {}
    body_text = link_data.get("message") if isinstance(link_data, dict) else None
    image_url = link_data.get("picture") if isinstance(link_data, dict) else None
    creative_id = snowflake()

    conn.execute(
        "INSERT INTO adcreatives("
        "id, account_id, name, object_story_spec_json, image_url, body_text, hook_category, created_at"
        ") VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            creative_id,
            f"act_{account_id}",
            str(form["name"]),
            json.dumps(object_story_spec),
            image_url,
            body_text,
            None,
            iso_now(),
        ),
    )
    return {"id": creative_id}


@router.get("/act_{account_id}/adcreatives")
async def list_adcreatives(account_id: str, conn=Depends(get_conn)) -> dict[str, Any]:
    rows = conn.execute(
        "SELECT * FROM adcreatives WHERE account_id=? ORDER BY created_at",
        (f"act_{account_id}",),
    ).fetchall()
    data = [
        {
            "id": row["id"],
            "account_id": row["account_id"],
            "name": row["name"],
            "object_story_spec": json.loads(row["object_story_spec_json"]),
            "image_url": row["image_url"],
            "body_text": row["body_text"],
            "created_time": row["created_at"],
        }
        for row in rows
    ]
    return {"data": data, "paging": {"cursors": {"before": "", "after": ""}}}
