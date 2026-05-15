from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from dtu.db import get_conn, iso_now, snowflake
from dtu.parsers import parse_meta_form

router = APIRouter()


@router.post("/act_{account_id}/campaigns")
async def create_campaign(account_id: str, request: Request, conn=Depends(get_conn)) -> dict[str, str]:
    form = await parse_meta_form(request)
    name = form.get("name")
    objective = form.get("objective")
    if not name or not objective:
        raise HTTPException(status_code=400, detail="name and objective are required")

    campaign_id = snowflake()
    special_ad_categories = form.get("special_ad_categories", [])
    if isinstance(special_ad_categories, str):
        special_ad_categories = []

    conn.execute(
        "INSERT INTO campaigns("
        "id, account_id, name, objective, status, buying_type, special_ad_categories_json, created_at"
        ") VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            campaign_id,
            f"act_{account_id}",
            str(name),
            str(objective),
            str(form.get("status", "PAUSED")),
            str(form.get("buying_type", "AUCTION")),
            json.dumps(special_ad_categories),
            iso_now(),
        ),
    )
    return {"id": campaign_id}


@router.get("/act_{account_id}/campaigns")
async def list_campaigns(account_id: str, conn=Depends(get_conn)) -> dict[str, Any]:
    rows = conn.execute(
        "SELECT * FROM campaigns WHERE account_id=? ORDER BY created_at",
        (f"act_{account_id}",),
    ).fetchall()
    data = [
        {
            "id": row["id"],
            "account_id": row["account_id"],
            "name": row["name"],
            "objective": row["objective"],
            "status": row["status"],
            "buying_type": row["buying_type"],
            "special_ad_categories": json.loads(row["special_ad_categories_json"]),
            "created_time": row["created_at"],
        }
        for row in rows
    ]
    return {"data": data, "paging": {"cursors": {"before": "", "after": ""}}}
