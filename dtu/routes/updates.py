from __future__ import annotations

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
            try:
                from dtu.lifecycle import reset_review_on_creative_change
            except ImportError:
                pass
            else:
                reset_review_on_creative_change(conn, node_id, new_creative_id)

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
