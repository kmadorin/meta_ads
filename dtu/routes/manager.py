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


PAGE_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Ads Manager — Apitherapy</title>
<style>
:root{
  --canvas:#F0F2F5; --card:#FFFFFF; --text:#1C1E21; --muted:#65676B;
  --border:#DADDE1; --blue:#0866FF; --green:#42B72A;
}
*{box-sizing:border-box;}
body{margin:0;background:var(--canvas);color:var(--text);
  font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif;font-size:13px;}
.topbar{display:flex;align-items:center;gap:16px;background:var(--card);
  border-bottom:1px solid var(--border);padding:8px 16px;position:sticky;top:0;z-index:10;}
.acct{display:flex;align-items:center;gap:8px;font-weight:600;cursor:pointer;}
.acct .avatar{width:28px;height:28px;border-radius:50%;background:linear-gradient(135deg,#f7b733,#fc4a1a);}
.acct .chevron{color:var(--muted);font-size:11px;}
.acct .actid{color:var(--muted);font-weight:400;}
.spacer{flex:1;}
.btn-create{background:var(--green);color:#fff;border:none;border-radius:6px;
  padding:8px 14px;font-weight:600;cursor:pointer;}
.layout{display:flex;}
.nav{width:200px;min-height:calc(100vh - 45px);background:var(--card);
  border-right:1px solid var(--border);padding:12px 0;}
.nav a{display:block;padding:9px 18px;color:var(--text);text-decoration:none;font-weight:500;}
.nav a.active{color:var(--blue);background:#E7F0FF;border-left:3px solid var(--blue);padding-left:15px;}
.nav a:hover{background:#F0F2F5;}
.main{flex:1;padding:16px;}
.tabs{display:flex;gap:24px;border-bottom:1px solid var(--border);margin-bottom:12px;}
.tab{padding:10px 2px;cursor:pointer;color:var(--muted);font-weight:600;
  border-bottom:3px solid transparent;}
.tab.active{color:var(--blue);border-bottom-color:var(--blue);}
.crumbs{margin-bottom:10px;min-height:22px;}
.chip{display:inline-flex;align-items:center;gap:6px;background:#E7F0FF;color:var(--blue);
  border-radius:14px;padding:3px 10px;font-weight:600;margin-right:6px;cursor:pointer;}
table{width:100%;border-collapse:collapse;background:var(--card);
  border:1px solid var(--border);border-radius:8px;overflow:hidden;}
th,td{text-align:left;padding:10px 12px;border-bottom:1px solid var(--border);white-space:nowrap;}
th{color:var(--muted);font-weight:600;font-size:12px;background:#F7F8FA;}
th.num,td.num{text-align:right;}
tbody tr:hover{background:#F7F8FA;cursor:pointer;}
.toggle{width:34px;height:18px;border-radius:9px;background:#BCC0C4;position:relative;display:inline-block;}
.toggle.on{background:var(--blue);}
.toggle::after{content:"";position:absolute;top:2px;left:2px;width:14px;height:14px;
  border-radius:50%;background:#fff;transition:left .15s;}
.toggle.on::after{left:18px;}
.namecell{display:flex;align-items:center;gap:10px;}
.thumb{width:36px;height:36px;border-radius:6px;background:#E4E6EB;object-fit:cover;flex:none;}
.delivery{display:flex;align-items:center;gap:7px;}
.status-dot{width:9px;height:9px;border-radius:50%;display:inline-block;flex:none;}
.dot--active{background:#31A24C;}
.dot--learning{background:#31A24C;}
.dot--review{background:#BCC0C4;}
.dot--rejected{background:#FA383E;}
.dot--off{background:#BCC0C4;}
.sub{color:var(--muted);font-size:11px;}
/* Ad preview (Facebook feed anatomy) */
.preview{max-width:380px;margin-top:16px;background:var(--card);border:1px solid var(--border);
  border-radius:10px;overflow:hidden;display:none;}
.preview.show{display:block;}
.pv-head{display:flex;align-items:center;gap:8px;padding:12px;}
.pv-avatar{width:40px;height:40px;border-radius:50%;background:linear-gradient(135deg,#f7b733,#fc4a1a);flex:none;}
.pv-page{font-weight:600;}
.pv-spon{color:var(--muted);font-size:11px;}
.pv-text{padding:0 12px 10px;}
.pv-img{width:100%;display:block;background:#E4E6EB;aspect-ratio:1/1;object-fit:cover;}
.pv-link{display:flex;align-items:center;justify-content:space-between;
  background:#F0F2F5;padding:10px 12px;gap:10px;}
.pv-headline{font-weight:700;}
.pv-cta{background:#E4E6EB;border:none;border-radius:6px;padding:8px 12px;font-weight:600;cursor:pointer;}
.pv-foot{display:flex;justify-content:space-around;padding:8px 0;border-top:1px solid var(--border);color:var(--muted);font-weight:600;}
</style>
</head>
<body>
<div class="topbar">
  <div class="acct">
    <span class="avatar"></span>
    <span>Apitherapy</span>
    <span class="actid" id="acct-id">(act_…)</span>
    <span class="chevron">▼</span>
  </div>
  <div class="spacer"></div>
  <button class="btn-create">+ Create</button>
</div>
<div class="layout">
  <nav class="nav">
    <a href="#" class="active">Campaigns</a>
    <a href="#">Audiences</a>
    <a href="#">Events Manager</a>
    <a href="#">Billing</a>
  </nav>
  <main class="main">
    <div class="tabs">
      <div class="tab active" data-level="campaigns">Campaigns</div>
      <div class="tab" data-level="adsets">Ad sets</div>
      <div class="tab" data-level="ads">Ads</div>
    </div>
    <div class="crumbs" id="crumbs"></div>
    <table>
      <thead><tr id="thead"></tr></thead>
      <tbody id="tbody"></tbody>
    </table>
    <div class="preview" id="preview"></div>
  </main>
</div>
<script src="/manager/static/manager.js"></script>
</body>
</html>"""


@router.get("/manager", response_class=HTMLResponse)
async def manager_page() -> HTMLResponse:
    return HTMLResponse(PAGE_HTML)
