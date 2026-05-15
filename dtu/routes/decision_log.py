from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from dtu.db import get_conn, iso_now

router = APIRouter()


@router.post("/decision")
async def write_decision(payload: dict[str, Any], conn=Depends(get_conn)) -> dict[str, int]:
    action = payload.get("action")
    reasoning = payload.get("reasoning")
    if not action or not reasoning:
        raise HTTPException(status_code=400, detail="action and reasoning required")

    now = iso_now()
    cursor = conn.execute(
        "INSERT INTO decision_log(sim_time, action, target_id, reasoning, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (
            now,
            str(action),
            str(payload.get("target_id")) if payload.get("target_id") else None,
            str(reasoning),
            now,
        ),
    )
    return {"id": int(cursor.lastrowid)}
