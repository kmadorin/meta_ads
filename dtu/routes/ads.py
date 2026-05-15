from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from dtu.db import get_conn, iso_now, snowflake
from dtu.parsers import parse_meta_form

router = APIRouter()


@router.post("/act_{account_id}/ads")
async def create_ad(account_id: str, request: Request, conn=Depends(get_conn)) -> dict[str, str]:
    form = await parse_meta_form(request)
    if not form.get("name") or not form.get("adset_id") or "creative" not in form:
        raise HTTPException(status_code=400, detail="name, adset_id, creative required")

    creative = form["creative"]
    if not isinstance(creative, dict) or "creative_id" not in creative:
        raise HTTPException(status_code=400, detail="creative must include creative_id")

    ad_id = snowflake()
    now = iso_now()
    conn.execute(
        "INSERT INTO ads("
        "id, account_id, name, adset_id, creative_id, status, review_status, review_feedback, "
        "lifecycle_state, state_entered_at, fingerprint, created_at"
        ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            ad_id,
            f"act_{account_id}",
            str(form["name"]),
            str(form["adset_id"]),
            str(creative["creative_id"]),
            str(form.get("status", "PAUSED")),
            "PENDING_REVIEW",
            None,
            "PENDING_REVIEW",
            now,
            None,
            now,
        ),
    )
    return {"id": ad_id, "review_status": "PENDING_REVIEW"}


@router.get("/act_{account_id}/ads")
async def list_ads(account_id: str, conn=Depends(get_conn)) -> dict[str, Any]:
    rows = conn.execute(
        "SELECT * FROM ads WHERE account_id=? ORDER BY created_at",
        (f"act_{account_id}",),
    ).fetchall()
    data = [
        {
            "id": row["id"],
            "account_id": row["account_id"],
            "name": row["name"],
            "adset_id": row["adset_id"],
            "creative_id": row["creative_id"],
            "status": row["status"],
            "review_status": row["review_status"],
            "review_feedback": row["review_feedback"],
            "lifecycle_state": row["lifecycle_state"],
            "created_time": row["created_at"],
        }
        for row in rows
    ]
    return {"data": data, "paging": {"cursors": {"before": "", "after": ""}}}
