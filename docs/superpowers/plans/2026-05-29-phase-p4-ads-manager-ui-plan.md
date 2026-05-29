# P4 Meta Ads Manager UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Serve a read-only, recognizably-Facebook-Ads-Manager view at `http://localhost:8000/manager`, rendered from existing DTU data (campaigns / ad sets / ads / creatives / insights + the P0 `hook_rate`/`hold_rate` fields). Judges watch statuses flip and ROAS climb via ~1.5s polling. No new backend data, read-only, not pixel-perfect.

**Architecture:** One new FastAPI router `dtu/routes/manager.py` mounted on the existing DTU app. It serves: (a) `GET /manager` — a server-rendered HTML shell (inline CSS, Python string constant); (b) `GET /manager/api/snapshot` — a read-only JSON aggregation that joins campaigns→adsets→ads→creatives→insights into one payload; (c) a static mount `/manager/static` serving `dtu/manager_static/manager.js` (mirrors how `image_proxy` mounts `/img` via `StaticFiles`). The browser polls the snapshot endpoint every 1.5s and re-renders the table + drill-down + ad-preview client-side in vanilla JS. No framework, no build step.

**Tech Stack:** Python 3.12 + FastAPI (existing DTU app), `fastapi.staticfiles.StaticFiles`, sqlite via `dtu.db`, vanilla JS + inline CSS. Tests: pytest + httpx `AsyncClient` against `dtu.main.app` (existing `tests/conftest.py` fixtures `client` + autouse `isolate_db`).

**Worktree:** feat/p4-ads-manager-ui · **Parallel:** YES (group A) · **Depends on:** P0 merged · **Review gate:** superpowers:requesting-code-review before merge.

---

## Notes for the implementer (zero context)

- DTU is a FastAPI app at `dtu/main.py`. Routes are registered in `register_routes(app)`. Routes use the path style `/act_{account_id}/...`. There is **no fixed account id** in the repo — discover it (env `DTU_ACCOUNT_ID` → most common `account_id` in tables → fallback `act_1029384756`).
- Insights are Meta-shaped: `conversions` and `purchase_roas` are **lists of `{action_type, value}`** where `value` is a numeric **string**. `impressions`/`clicks`/`spend` are also strings. `hook_rate`/`hold_rate` are floats added by P0 (default to `0.0` if absent so this phase works standalone).
- Creative copy lives in `adcreatives.object_story_spec_json` → `link_data` (`name`=headline, `message`=primary_text, `call_to_action`=cta, `link`=url, `picture`=image). Also `adcreatives.image_url` / `body_text` columns exist as fallbacks.
- Tests must keep the whole suite green. Run `pytest` from repo root.

---

## Task 1 — Create the snapshot aggregation router (JSON only)

- [ ] Create `dtu/routes/manager.py` with the read-only aggregation logic and the snapshot endpoint. Paste exactly:

```python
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
```

- [ ] Register the router in `dtu/main.py`. Inside `register_routes`, after the `updates` include, add:

```python
    from dtu.routes import manager

    app.include_router(manager.router)
```

- [ ] Verify the snapshot endpoint responds. Run:

```bash
cd /Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/meta_ads && \
python -c "import asyncio; from httpx import ASGITransport, AsyncClient; from dtu.db import init_db; init_db(); from dtu.main import app
async def go():
    async with AsyncClient(transport=ASGITransport(app=app), base_url='http://t') as c:
        r = await c.get('/manager/api/snapshot'); print(r.status_code); print(sorted(r.json().keys())); print(r.json()['account']['id'][:4])
asyncio.run(go())"
```

Expected output contains: `200`, `['account', 'adsets', 'ads', 'campaigns']`, `act_`.

- [ ] Commit:

```bash
git add dtu/routes/manager.py dtu/main.py && \
git commit -m "feat(p4): add read-only /manager/api/snapshot aggregation

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 2 — Serve the Ads Manager HTML shell at GET /manager

This is the server-rendered shell: top bar (account selector + green Create), left nav rail, the three segmented tabs, breadcrumb chip, and the table header incl. **Delivery**. The empty table body + ad-preview container are filled by JS in Task 4.

- [ ] In `dtu/routes/manager.py`, append the HTML constant and the route. Paste exactly:

```python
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
```

- [ ] Verify the page renders with the trio + Delivery + nav. Run:

```bash
cd /Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/meta_ads && \
python -c "import asyncio; from httpx import ASGITransport, AsyncClient; from dtu.db import init_db; init_db(); from dtu.main import app
async def go():
    async with AsyncClient(transport=ASGITransport(app=app), base_url='http://t') as c:
        r = await c.get('/manager'); b = r.text
        print(r.status_code, all(s in b for s in ['act_','Campaigns','Ad sets','Ads','Delivery','Audiences','status-dot','+ Create']))
asyncio.run(go())"
```

Note: the literal `Delivery` header text is injected by the JS thead in Task 4, but the static substrings above (`Campaigns`, `Ad sets`, `Ads`, `Audiences`, `status-dot`, `+ Create`, `act_`) must already be present. Expected: `200 True` for those (drop `Delivery` from this check until Task 4; the pytest in Task 5 asserts `Delivery` after the JS exists as a served file).

- [ ] Commit:

```bash
git add dtu/routes/manager.py && \
git commit -m "feat(p4): server-render Ads Manager shell at GET /manager

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 3 — Mount the static JS directory

Mirror image_proxy's `app.mount("/img", StaticFiles(...))`.

- [ ] Create the directory and an empty placeholder so the mount has a target: create `dtu/manager_static/manager.js` (filled in Task 4) with a single comment line `// P4 Ads Manager UI` for now.

- [ ] In `dtu/main.py`, mount the static dir. At the end of `register_routes(app)` (after the manager router include) add:

```python
    from pathlib import Path

    from fastapi.staticfiles import StaticFiles

    static_dir = Path(__file__).parent / "manager_static"
    static_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/manager/static", StaticFiles(directory=str(static_dir)), name="manager_static")
```

- [ ] Verify the static file is served. Run:

```bash
cd /Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/meta_ads && \
python -c "import asyncio; from httpx import ASGITransport, AsyncClient; from dtu.db import init_db; init_db(); from dtu.main import app
async def go():
    async with AsyncClient(transport=ASGITransport(app=app), base_url='http://t') as c:
        r = await c.get('/manager/static/manager.js'); print(r.status_code, 'P4 Ads Manager UI' in r.text)
asyncio.run(go())"
```

Expected: `200 True`.

- [ ] Commit:

```bash
git add dtu/manager_static/manager.js dtu/main.py && \
git commit -m "feat(p4): mount /manager/static StaticFiles dir

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 4 — Write the polling + render JS (table, tabs drill-down, ad preview)

Replace `dtu/manager_static/manager.js` entirely with the full client. This builds the thead (incl. **Delivery**), the rows (Off/On toggle col 2, Name cell with thumbnail + status dot, Delivery dot+label, right-aligned metrics), the tabs drill-down with breadcrumb chip, and the Facebook-anatomy ad preview card with bold headline + "Shop Now" CTA.

- [ ] Overwrite `dtu/manager_static/manager.js` with exactly:

```javascript
// P4 Ads Manager UI
const state = { level: "campaigns", campaignId: null, adsetId: null, openAdId: null, data: null };

const HEADERS = ["Off/On", "Name", "Delivery", "Results", "Reach", "Impressions",
  "Cost per result", "Amount spent", "Purchase ROAS"];
const NUMCOLS = new Set([3, 4, 5, 6, 7, 8]);

function el(tag, cls, html) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (html != null) e.innerHTML = html;
  return e;
}

async function poll() {
  try {
    const r = await fetch("/manager/api/snapshot");
    state.data = await r.json();
    render();
  } catch (e) { /* keep last render on transient error */ }
}

function setTab(level) {
  state.level = level;
  document.querySelectorAll(".tab").forEach(t =>
    t.classList.toggle("active", t.dataset.level === level));
  render();
}

function renderCrumbs() {
  const c = document.getElementById("crumbs");
  c.innerHTML = "";
  const d = state.data;
  if (state.campaignId) {
    const camp = (d.campaigns || []).find(x => x.id === state.campaignId);
    const chip = el("span", "chip", "Campaign: " + (camp ? camp.name : state.campaignId) + " ×");
    chip.onclick = () => { state.campaignId = null; state.adsetId = null; render(); };
    c.appendChild(chip);
  }
  if (state.adsetId) {
    const a = (d.adsets || []).find(x => x.id === state.adsetId);
    const chip = el("span", "chip", "Ad set: " + (a ? a.name : state.adsetId) + " ×");
    chip.onclick = () => { state.adsetId = null; render(); };
    c.appendChild(chip);
  }
}

function renderHead() {
  const tr = document.getElementById("thead");
  tr.innerHTML = "";
  HEADERS.forEach((h, i) => {
    const th = el("th", NUMCOLS.has(i) ? "num" : null, h);
    tr.appendChild(th);
  });
}

function metricCells(m) {
  return [
    `<div>${m.results}</div><div class="sub">Purchases</div>`,
    m.reach.toLocaleString(),
    m.impressions.toLocaleString(),
    m.cost_per_result,
    m.amount_spent,
    m.roas,
  ];
}

function deliveryCell(delivery) {
  return `<span class="delivery"><span class="status-dot ${delivery.dot_class}"></span>${delivery.label}</span>`;
}

function row(name, delivery, metrics, on, onClick, thumb) {
  const tr = el("tr");
  tr.appendChild(el("td", null, `<span class="toggle ${on ? "on" : ""}"></span>`));
  const img = thumb ? `<img class="thumb" src="${thumb}" alt="">` : `<span class="thumb"></span>`;
  const dot = delivery ? `<span class="status-dot ${delivery.dot_class}"></span>` : "";
  tr.appendChild(el("td", null, `<div class="namecell">${img}<span>${dot}${name}</span></div>`));
  tr.appendChild(el("td", null, delivery ? deliveryCell(delivery) : "—"));
  metricCells(metrics).forEach(cell => tr.appendChild(el("td", "num", cell)));
  if (onClick) tr.onclick = onClick;
  return tr;
}

function zeroMetrics() {
  return { results: 0, reach: 0, impressions: 0, cost_per_result: "—", amount_spent: "$0.00", roas: "0.00" };
}

function aggMetrics(ads) {
  const m = zeroMetrics();
  let spend = 0, results = 0, impressions = 0, reach = 0, roasSum = 0;
  ads.forEach(a => {
    results += a.metrics.results; impressions += a.metrics.impressions;
    reach += a.metrics.reach; spend += parseFloat(a.metrics.amount_spent.replace("$", "")) || 0;
    roasSum += parseFloat(a.metrics.roas) || 0;
  });
  m.results = results; m.impressions = impressions; m.reach = reach;
  m.amount_spent = "$" + spend.toFixed(2);
  m.cost_per_result = results ? "$" + (spend / results).toFixed(2) : "—";
  m.roas = ads.length ? (roasSum / ads.length).toFixed(2) : "0.00";
  return m;
}

function render() {
  if (!state.data) return;
  const d = state.data;
  document.getElementById("acct-id").textContent = "(" + d.account.id + ")";
  renderHead();
  renderCrumbs();
  const tbody = document.getElementById("tbody");
  tbody.innerHTML = "";
  document.getElementById("preview").classList.remove("show");

  if (state.level === "campaigns") {
    (d.campaigns || []).forEach(c => {
      const ads = (d.ads || []).filter(a => a.campaign_id === c.id);
      const tr = row(c.name, null, aggMetrics(ads), c.status === "ACTIVE", () => {
        state.campaignId = c.id; setTab("adsets");
      });
      tbody.appendChild(tr);
    });
  } else if (state.level === "adsets") {
    (d.adsets || []).filter(a => !state.campaignId || a.campaign_id === state.campaignId)
      .forEach(s => {
        const ads = (d.ads || []).filter(a => a.adset_id === s.id);
        const tr = row(s.name, null, aggMetrics(ads), s.status === "ACTIVE", () => {
          state.adsetId = s.id; setTab("ads");
        });
        tbody.appendChild(tr);
      });
  } else {
    (d.ads || []).filter(a =>
      (!state.campaignId || a.campaign_id === state.campaignId) &&
      (!state.adsetId || a.adset_id === state.adsetId))
      .forEach(a => {
        const on = a.status === "ACTIVE";
        const tr = row(a.name, a.delivery, a.metrics, on,
          () => showPreview(a), a.creative.image_url);
        tbody.appendChild(tr);
      });
  }
}

function showPreview(ad) {
  state.openAdId = ad.id;
  const c = ad.creative;
  const p = document.getElementById("preview");
  const img = c.image_url ? `<img class="pv-img" src="${c.image_url}" alt="">` : `<div class="pv-img"></div>`;
  p.innerHTML = `
    <div class="pv-head">
      <span class="pv-avatar"></span>
      <span><div class="pv-page">${c.page_name}</div><div class="pv-spon">Sponsored</div></span>
    </div>
    <div class="pv-text">${c.primary_text || ""}</div>
    ${img}
    <div class="pv-link">
      <span class="pv-headline">${c.headline || ""}</span>
      <button class="pv-cta">${c.cta || "Shop Now"}</button>
    </div>
    <div class="pv-foot"><span>Like</span><span>Comment</span><span>Share</span></div>`;
  p.classList.add("show");
}

document.querySelectorAll(".tab").forEach(t =>
  t.addEventListener("click", () => setTab(t.dataset.level)));

poll();
setInterval(poll, 1500);
```

- [ ] Verify the served JS carries the load-bearing tokens (Delivery header, status-dot, Shop Now CTA, 1500ms poll). Run:

```bash
cd /Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/meta_ads && \
python -c "import asyncio; from httpx import ASGITransport, AsyncClient; from dtu.db import init_db; init_db(); from dtu.main import app
async def go():
    async with AsyncClient(transport=ASGITransport(app=app), base_url='http://t') as c:
        r = await c.get('/manager/static/manager.js'); j = r.text
        print(r.status_code, all(s in j for s in ['Delivery','status-dot','Shop Now','Sponsored','1500','dot--rejected']))
asyncio.run(go())"
```

Expected: `200 True`.

- [ ] Commit:

```bash
git add dtu/manager_static/manager.js && \
git commit -m "feat(p4): polling JS — table, tabs drill-down, ad preview card

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 5 — Add the acceptance test

- [ ] Create `tests/dtu/test_manager_ui.py`. Paste exactly:

```python
from __future__ import annotations

import json

import pytest

from dtu.db import db, iso_now, snowflake


def _insert_rejected_ad():
    """Seed one campaign/adset/creative/ad with a REJECTED lifecycle, on act_X."""
    now = iso_now()
    with db() as conn:
        camp = snowflake()
        conn.execute(
            "INSERT INTO campaigns(id,account_id,name,objective,status,buying_type,"
            "special_ad_categories_json,created_at) VALUES (?,?,?,?,?,?,?,?)",
            (camp, "act_X", "Honey Sales", "OUTCOME_SALES", "ACTIVE", "AUCTION", "[]", now),
        )
        adset = snowflake()
        conn.execute(
            "INSERT INTO adsets(id,account_id,campaign_id,name,daily_budget,billing_event,"
            "optimization_goal,bid_strategy,targeting_json,status,start_time,created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (adset, "act_X", camp, "Broad", 5000, "IMPRESSIONS", "OFFSITE_CONVERSIONS",
             "LOWEST_COST_WITHOUT_CAP", "{}", "ACTIVE", now, now),
        )
        creative = snowflake()
        spec = {"page_id": "1", "link_data": {
            "name": "Pure Linden Honey", "message": "Raw from Fruska Gora.",
            "call_to_action": {"type": "SHOP_NOW"}, "link": "http://localhost:8002/p/honey",
            "picture": "http://localhost:8001/img/x.png"}}
        conn.execute(
            "INSERT INTO adcreatives(id,account_id,name,object_story_spec_json,image_url,"
            "body_text,hook_category,created_at) VALUES (?,?,?,?,?,?,?,?)",
            (creative, "act_X", "C1", json.dumps(spec), spec["link_data"]["picture"],
             "Raw from Fruska Gora.", None, now),
        )
        ad = snowflake()
        conn.execute(
            "INSERT INTO ads(id,account_id,name,adset_id,creative_id,status,review_status,"
            "review_feedback,lifecycle_state,state_entered_at,fingerprint,created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (ad, "act_X", "Ad Rejected", adset, creative, "ACTIVE", "DISAPPROVED",
             "Misleading claim", "REJECTED", now, None, now),
        )
    return ad


@pytest.mark.asyncio
async def test_manager_page_200_and_trio(client):
    r = await client.get("/manager")
    assert r.status_code == 200
    body = r.text
    for token in ["act_", "Campaigns", "Ad sets", "Ads", "Audiences", "+ Create"]:
        assert token in body, token


@pytest.mark.asyncio
async def test_manager_js_has_delivery_and_dot(client):
    r = await client.get("/manager/static/manager.js")
    assert r.status_code == 200
    for token in ["Delivery", "status-dot", "Shop Now", "dot--rejected"]:
        assert token in r.text, token


@pytest.mark.asyncio
async def test_snapshot_keys_and_account(client):
    r = await client.get("/manager/api/snapshot")
    assert r.status_code == 200
    data = r.json()
    assert set(["account", "campaigns", "adsets", "ads"]).issubset(data.keys())
    assert data["account"]["id"].startswith("act_")


@pytest.mark.asyncio
async def test_rejected_ad_renders_rejected_delivery(client, monkeypatch):
    monkeypatch.setenv("DTU_ACCOUNT_ID", "act_X")
    _insert_rejected_ad()
    r = await client.get("/manager/api/snapshot")
    assert r.status_code == 200
    ads = r.json()["ads"]
    assert ads, "expected at least one ad"
    rejected = [a for a in ads if a["delivery"]["label"] == "Rejected"]
    assert rejected, "expected a Rejected delivery label"
    assert rejected[0]["delivery"]["dot_class"] == "dot--rejected"
    assert rejected[0]["creative"]["headline"] == "Pure Linden Honey"
    assert rejected[0]["creative"]["cta"] == "Shop Now"
```

- [ ] Run the new test plus the full suite to confirm no regressions:

```bash
cd /Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/meta_ads && \
pytest tests/dtu/test_manager_ui.py -q && pytest -q
```

Expected: the new file passes (4 tests) and the overall suite stays green.

- [ ] Commit:

```bash
git add tests/dtu/test_manager_ui.py && \
git commit -m "test(p4): /manager 200 + trio, Delivery/dot, REJECTED mapping

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 6 — Review gate

- [ ] Run superpowers:requesting-code-review on the branch before merge. Confirm: read-only (no writes/POSTs introduced), no schema changes, `hook_rate`/`hold_rate` default safely when P0 fields are absent, and the full `pytest` suite is green.

---

## Self-Review — coverage map

**Highest-signal trio:**
- (1) Account selector `Apitherapy (act_##########)` + chevron → Task 2 (`.acct` markup, `#acct-id`) + Task 4 (`#acct-id` filled from snapshot `account.id`) + Task 1 (`_resolve_account_id`). Asserted: Task 5 `test_manager_page_200_and_trio` (`act_`) + `test_snapshot_keys_and_account`.
- (2) Campaigns | Ad sets | Ads tabs with blue underline on active → Task 2 (`.tabs/.tab.active` CSS, `border-bottom-color:var(--blue)`) + Task 4 (`setTab` toggles `.active`). Asserted: Task 5 (`Campaigns`, `Ad sets`, `Ads`).
- (3) Delivery column with colored status dot + label → Task 1 (`_DELIVERY` map, `_delivery`) + Task 4 (`deliveryCell`, `HEADERS` includes `Delivery`) + Task 2 (`.status-dot`, `.dot--*` CSS). Asserted: Task 5 `test_manager_js_has_delivery_and_dot` + `test_rejected_ad_renders_rejected_delivery`.

**Shell + chrome:** 3-zone canvas/colors → Task 2 `:root` palette (exact hex). Left nav rail (Campaigns active + Audiences/Events Manager/Billing) → Task 2 `.nav`. Green Create button → Task 2 `.btn-create` (`--green #42B72A`). Per-row Off/On toggle (col 2) → Task 4 `row()` + Task 2 `.toggle/.toggle.on`. Name cell thumbnail + status dot → Task 4 `row()` `.namecell`.

**Delivery mapping (all lifecycle states):** Task 1 `_DELIVERY` (ACTIVE/STEADY/FATIGUING→Active, LEARNING→Learning, PENDING_REVIEW→In review, REJECTED→Rejected, PAUSED/Off→Off). REJECTED path asserted in Task 5.

**Metrics columns (right-aligned, exact order):** Results (+"Purchases" sub-label) · Reach · Impressions · Cost per result · Amount spent · Purchase ROAS → Task 1 `_metrics` + Task 4 `HEADERS`/`metricCells`/`NUMCOLS`.

**Ad preview card (Facebook feed anatomy):** page avatar + "Apitherapy" + "Sponsored", primary_text, AI image, link bar with bold headline (left) + "Shop Now" CTA (right), Like/Comment/Share footer → Task 4 `showPreview` + Task 2 `.preview/.pv-*` CSS. CTA + headline asserted in Task 5.

**Tabs drill-down + breadcrumb chip:** campaign→adsets→ads filtering + removable chips → Task 4 `render` filters + `renderCrumbs`.
