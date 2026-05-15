from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Request

from dtu.db import get_conn, iso_now
from dtu.parsers import parse_meta_form

router = APIRouter()

CAMPAIGN_FIELDS = {"name", "status"}
ADSET_FIELDS = {"name", "status", "daily_budget"}
AD_FIELDS = {"name", "status", "creative_id", "creative"}
CREATIVE_FIELDS = {"name"}


def _find_table(conn, node_id: str) -> str | None:
    for table in ("campaigns", "adsets", "ads", "adcreatives"):
        row = conn.execute(f"SELECT id FROM {table} WHERE id=?", (node_id,)).fetchone()
        if row:
            return table
    return None


def _normalize_ad_creative_update(form: dict[str, object]) -> str | None:
    creative = form.get("creative")
    if isinstance(creative, dict) and creative.get("creative_id"):
        return str(creative["creative_id"])

    creative_id = form.get("creative_id")
    if creative_id:
        return str(creative_id)
    return None


def _serialize_row(table: str, row) -> dict[str, object]:
    if table == "campaigns":
        return {
            "id": row["id"],
            "account_id": row["account_id"],
            "name": row["name"],
            "objective": row["objective"],
            "status": row["status"],
            "buying_type": row["buying_type"],
            "special_ad_categories": json.loads(row["special_ad_categories_json"]),
            "created_time": row["created_at"],
        }
    if table == "adsets":
        return {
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
    if table == "ads":
        return {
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
    return {
        "id": row["id"],
        "account_id": row["account_id"],
        "name": row["name"],
        "object_story_spec": json.loads(row["object_story_spec_json"]),
        "image_url": row["image_url"],
        "body_text": row["body_text"],
        "created_time": row["created_at"],
    }


@router.post("/{node_id}")
async def update_node(node_id: str, request: Request, conn=Depends(get_conn)) -> dict[str, bool]:
    if not node_id.isdigit():
        raise HTTPException(status_code=404, detail=f"node not found: {node_id}")

    table = _find_table(conn, node_id)
    if table is None:
        raise HTTPException(status_code=404, detail=f"node not found: {node_id}")

    form = await parse_meta_form(request)
    if table == "campaigns":
        allowed = CAMPAIGN_FIELDS
    elif table == "adsets":
        allowed = ADSET_FIELDS
    elif table == "ads":
        allowed = AD_FIELDS
    else:
        allowed = CREATIVE_FIELDS

    assignments: list[str] = []
    values: list[object] = []

    if table == "ads":
        new_creative_id = _normalize_ad_creative_update(form)
        if new_creative_id is not None:
            try:
                from dtu.lifecycle import reset_review_on_creative_change
            except ImportError:
                assignments.extend(
                    [
                        "creative_id=?",
                        "review_status=?",
                        "review_feedback=?",
                        "lifecycle_state=?",
                        "state_entered_at=?",
                    ]
                )
                values.extend(
                    [
                        new_creative_id,
                        "PENDING_REVIEW",
                        None,
                        "PENDING_REVIEW",
                        iso_now(),
                    ]
                )
            else:
                reset_review_on_creative_change(node_id, new_creative_id)

    for key, value in form.items():
        if key not in allowed or key in {"creative", "creative_id"}:
            continue
        if key == "daily_budget":
            assignments.append("daily_budget=?")
            values.append(int(value))
        else:
            assignments.append(f"{key}=?")
            values.append(str(value))

    if not assignments:
        return {"success": True}

    values.append(node_id)
    conn.execute(f"UPDATE {table} SET {', '.join(assignments)} WHERE id=?", values)
    return {"success": True}


@router.get("/{node_id}")
async def get_node(node_id: str, conn=Depends(get_conn)) -> dict[str, object]:
    if not node_id.isdigit():
        raise HTTPException(status_code=404, detail=f"node not found: {node_id}")

    table = _find_table(conn, node_id)
    if table is None:
        raise HTTPException(status_code=404, detail=f"node not found: {node_id}")

    row = conn.execute(f"SELECT * FROM {table} WHERE id=?", (node_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"node not found: {node_id}")
    return _serialize_row(table, row)
