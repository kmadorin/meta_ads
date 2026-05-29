from __future__ import annotations

import json
import os
from collections import Counter
from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse

from dtu.db import get_conn

router = APIRouter()

ACCOUNT_NAME = "Apitherapy"
FALLBACK_ACCOUNT_ID = "act_1029384756"

# DTU lifecycle/status -> Ads Manager Delivery dot + label.
_DELIVERY = {
    "ACTIVE": ("Active", "dot--active"),
    "STEADY": ("Active", "dot--active"),
    "LEARNING": ("Learning", "dot--learning"),
    "FATIGUING": ("Active", "dot--active"),
    "PENDING_REVIEW": ("In review", "dot--review"),
    "REJECTED": ("Rejected", "dot--rejected"),
    "PAUSED": ("Off", "dot--off"),
}


def _resolve_account_id(conn) -> str:
    env = os.environ.get("DTU_ACCOUNT_ID")
    if env:
        return env
    ids: list[str] = []
    for table in ("campaigns", "adsets", "ads"):
        rows = conn.execute(f"SELECT account_id FROM {table}").fetchall()
        ids.extend(r["account_id"] for r in rows if r["account_id"])
    if ids:
        return Counter(ids).most_common(1)[0][0]
    return FALLBACK_ACCOUNT_ID


def _delivery(ad_row: dict) -> dict[str, str]:
    if (ad_row.get("status") or "").upper() == "PAUSED":
        label, cls = _DELIVERY["PAUSED"]
        return {"label": label, "dot_class": cls}
    state = (ad_row.get("lifecycle_state") or "ACTIVE").upper()
    label, cls = _DELIVERY.get(state, ("Active", "dot--active"))
    return {"label": label, "dot_class": cls}


def _num(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _metrics(ins: dict | None) -> dict[str, Any]:
    if not ins:
        ins = {}
    impressions = int(_num(ins.get("impressions")))
    spend = _num(ins.get("spend"))
    conv = ins.get("conversions") or []
    results = int(_num(conv[0]["value"])) if conv else 0
    roas_list = ins.get("purchase_roas") or []
    roas = _num(roas_list[0]["value"]) if roas_list else 0.0
    cpr = f"${spend / results:.2f}" if results else "—"
    return {
        "results": results,
        "reach": round(impressions * 0.78),
        "impressions": impressions,
        "cost_per_result": cpr,
        "amount_spent": f"${spend:.2f}",
        "roas": f"{roas:.2f}",
        "hook_rate": _num(ins.get("hook_rate")),
        "hold_rate": _num(ins.get("hold_rate")),
    }


def _creative(row: dict | None) -> dict[str, Any]:
    if not row:
        return {"image_url": None, "headline": "", "primary_text": "",
                "cta": "Shop Now", "page_name": ACCOUNT_NAME, "link": "#"}
    spec = {}
    try:
        spec = json.loads(row.get("object_story_spec_json") or "{}")
    except (TypeError, ValueError):
        spec = {}
    link_data = spec.get("link_data", {}) if isinstance(spec, dict) else {}
    return {
        "image_url": row.get("image_url") or link_data.get("picture"),
        "headline": link_data.get("name") or row.get("name") or "",
        "primary_text": link_data.get("message") or row.get("body_text") or "",
        "cta": (link_data.get("call_to_action") or {}).get("type", "SHOP_NOW")
        .replace("_", " ").title() if isinstance(link_data.get("call_to_action"), dict) else "Shop Now",
        "page_name": ACCOUNT_NAME,
        "link": link_data.get("link") or "#",
    }


def _build_snapshot(conn) -> dict[str, Any]:
    account_id = _resolve_account_id(conn)

    campaigns = [
        {"id": r["id"], "name": r["name"], "objective": r["objective"], "status": r["status"]}
        for r in conn.execute(
            "SELECT id,name,objective,status FROM campaigns WHERE account_id=? ORDER BY created_at",
            (account_id,),
        ).fetchall()
    ]
    adsets_rows = conn.execute(
        "SELECT id,campaign_id,name,daily_budget,status FROM adsets WHERE account_id=? ORDER BY created_at",
        (account_id,),
    ).fetchall()
    adsets = [dict(r) for r in adsets_rows]
    adset_to_campaign = {r["id"]: r["campaign_id"] for r in adsets_rows}

    creatives = {
        r["id"]: dict(r)
        for r in conn.execute("SELECT * FROM adcreatives WHERE account_id=?", (account_id,)).fetchall()
    }

    # Latest insight snapshot per ad (insights_snapshots is written on every poll by P0).
    insights: dict[str, dict] = {}
    for r in conn.execute(
        "SELECT * FROM insights_snapshots WHERE id IN "
        "(SELECT MAX(id) FROM insights_snapshots GROUP BY ad_id)"
    ).fetchall():
        d = dict(r)
        insights[d["ad_id"]] = {
            "impressions": d.get("impressions"),
            "spend": (d.get("spend_cents") or 0) / 100.0,
            "conversions": [{"value": d.get("conversions", 0)}],
            "purchase_roas": [{"value": d.get("purchase_roas", 0.0)}],
            "hook_rate": d.get("hook_rate", 0.0),
            "hold_rate": d.get("hold_rate", 0.0),
        }

    ads = []
    for r in conn.execute(
        "SELECT * FROM ads WHERE account_id=? ORDER BY created_at", (account_id,)
    ).fetchall():
        ad = dict(r)
        ads.append(
            {
                "id": ad["id"],
                "name": ad["name"],
                "adset_id": ad["adset_id"],
                "campaign_id": adset_to_campaign.get(ad["adset_id"]),
                "status": ad["status"],
                "lifecycle_state": ad["lifecycle_state"],
                "review_status": ad["review_status"],
                "review_feedback": ad["review_feedback"],
                "delivery": _delivery(ad),
                "creative": _creative(creatives.get(ad["creative_id"])),
                "metrics": _metrics(insights.get(ad["id"])),
            }
        )

    return {
        "account": {"id": account_id, "name": ACCOUNT_NAME},
        "campaigns": campaigns,
        "adsets": adsets,
        "ads": ads,
    }


@router.get("/manager/api/snapshot")
async def manager_snapshot(conn=Depends(get_conn)) -> dict[str, Any]:
    return _build_snapshot(conn)
