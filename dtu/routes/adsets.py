from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from dtu.db import get_conn, iso_now, snowflake
from dtu.parsers import parse_meta_form

router = APIRouter()

REQUIRED_FIELDS = (
    "name",
    "campaign_id",
    "daily_budget",
    "billing_event",
    "optimization_goal",
)


@router.post("/act_{account_id}/adsets")
async def create_adset(account_id: str, request: Request, conn=Depends(get_conn)) -> dict[str, str]:
    form = await parse_meta_form(request)
    for field in REQUIRED_FIELDS:
        if field not in form:
            raise HTTPException(status_code=400, detail=f"missing required field: {field}")

    targeting = form.get("targeting", {})
    if isinstance(targeting, str):
        targeting = {}

    adset_id = snowflake()
    conn.execute(
        "INSERT INTO adsets("
        "id, account_id, campaign_id, name, daily_budget, billing_event, optimization_goal, "
        "bid_strategy, targeting_json, status, start_time, created_at"
        ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            adset_id,
            f"act_{account_id}",
            str(form["campaign_id"]),
            str(form["name"]),
            int(form["daily_budget"]),
            str(form["billing_event"]),
            str(form["optimization_goal"]),
            str(form.get("bid_strategy", "LOWEST_COST_WITHOUT_CAP")),
            json.dumps(targeting),
            str(form.get("status", "PAUSED")),
            form.get("start_time"),
            iso_now(),
        ),
    )
    return {"id": adset_id}


@router.get("/act_{account_id}/adsets")
async def list_adsets(account_id: str, conn=Depends(get_conn)) -> dict[str, Any]:
    rows = conn.execute(
        "SELECT * FROM adsets WHERE account_id=? ORDER BY created_at",
        (f"act_{account_id}",),
    ).fetchall()
    data = [
        {
            "id": row["id"],
            "account_id": row["account_id"],
            "campaign_id": row["campaign_id"],
            "name": row["name"],
            "daily_budget": row["daily_budget"],
            "billing_event": row["billing_event"],
            "optimization_goal": row["optimization_goal"],
            "bid_strategy": row["bid_strategy"],
            "targeting": json.loads(row["targeting_json"]),
            "status": row["status"],
            "start_time": row["start_time"],
            "created_time": row["created_at"],
        }
        for row in rows
    ]
    return {"data": data, "paging": {"cursors": {"before": "", "after": ""}}}
