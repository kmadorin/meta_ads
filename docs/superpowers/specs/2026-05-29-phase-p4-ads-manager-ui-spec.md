# Phase P4 — Meta Ads Manager Mimic UI — Spec

**Date:** 2026-05-29
**Phase:** P4 (parallel group A, after P0 merged)
**Master design:** `2026-05-29-creative-roulette-cleaned-design.md` §4.2
**Contracts:** `2026-05-29-shared-contracts.md` §0 (ports), §3 (DTU data this reads)

---

## 1. Goal

Serve a **read-only, recognizably-Facebook-Ads-Manager** web view at `http://localhost:8000/manager`, rendered from existing DTU data (campaigns / ad sets / ads / ad creatives / insights). It is the "proof the ads exist" judge surface: judges watch ad statuses flip (In review → Active → Learning → Paused/Rejected) and ROAS climb live, polling DTU every ~1.5s.

It is **NOT** pixel-perfect and adds **NO** new backend data. It reads existing DTU endpoints plus the P0-added `hook_rate` / `hold_rate` insight fields (§3 of shared contracts). One thin read-only helper endpoint (`GET /manager/api/snapshot`) aggregates the existing data so the page can do a single poll.

### Highest-signal trio to nail (per master §4.2)
1. **Account selector** top-left showing `Apitherapy (act_##########)` with a chevron.
2. **Campaigns | Ad sets | Ads** segmented tabs with a blue underline on the active tab.
3. **Delivery column** with a colored status dot + label.

---

## 2. Scope

In scope:
- A 3-zone Ads Manager shell (top bar, left nav rail, main table + tabs) served at `/manager`.
- A single read-only aggregation endpoint `GET /manager/api/snapshot` returning campaigns, ad sets, ads (joined to creatives + latest insights) as JSON.
- Vanilla-JS polling of that endpoint every ~1.5s; client-side re-render of the table.
- Tabs drill-down: select a campaign → filters ad sets; select an ad set → filters ads (breadcrumb chip).
- Per-row Off/On toggle (visual only), Name cell with creative thumbnail + status dot.
- Delivery status dot + label mapped from DTU lifecycle.
- Metrics columns (right-aligned): Results (w/ "Purchases" sub-label) · Reach · Impressions · Cost per result · Amount spent · Purchase ROAS.
- Ad preview card (Facebook feed anatomy) shown when an ad row is expanded/clicked.

Out of scope (non-goals):
- **Read-only.** No create/edit/delete/pause — the Off/On toggle and Create button are non-functional decoration.
- **Not pixel-perfect.** Recognizably Ads Manager, not a Meta clone.
- No new DTU tables, no schema changes, no x402, no auth.
- No build step / bundler / framework. Server-rendered HTML + a single static JS + inline CSS.

---

## 3. Inputs (DTU JSON this UI reads)

All already exist (see explored routes), except `hook_rate`/`hold_rate` which P0 adds to insights:

| Endpoint | Shape used | Source |
|---|---|---|
| `GET /act_{id}/campaigns` | `{data:[{id,name,objective,status,...}]}` | `dtu/routes/campaigns.py` |
| `GET /act_{id}/adsets` | `{data:[{id,campaign_id,name,daily_budget,status,...}]}` | `dtu/routes/adsets.py` |
| `GET /act_{id}/ads` | `{data:[{id,name,adset_id,creative_id,status,review_status,review_feedback,lifecycle_state,...}]}` | `dtu/routes/ads.py` |
| `GET /act_{id}/adcreatives` | `{data:[{id,name,object_story_spec,image_url,body_text,...}]}` | `dtu/routes/adcreatives.py` |
| `GET /act_{id}/insights?level=ad` | `{data:[{ad_id,impressions,clicks,ctr,cpm,spend,conversions:[{value}],purchase_roas:[{value}],hook_rate,hold_rate}]}` | `dtu/routes/insights.py` (+ P0) |

**Account discovery:** there is no fixed `act_` id in the codebase (routes take `act_{account_id}`). The snapshot endpoint picks the account by: env var `DTU_ACCOUNT_ID` if set; else the most-common `account_id` across the `campaigns`/`adsets`/`ads` tables; else fallback constant `act_1029384756` with name `Apitherapy`. The account name is `Apitherapy` (hardcoded label; the master design says the page reads "Apitherapy (act_##########)").

### Delivery status mapping (DTU lifecycle → dot + label)
Driven by `ads.lifecycle_state` (and `status`/`review_status` for Off):

| DTU value | Dot | Label | CSS class |
|---|---|---|---|
| `ACTIVE` | 🟢 green | Active | `dot--active` |
| `STEADY` | 🟢 green | Active | `dot--active` |
| `LEARNING` | 🟢 green | Learning | `dot--learning` |
| `FATIGUING` | 🟢 green | Active | `dot--active` (amber note "Fatiguing" allowed) |
| `PENDING_REVIEW` | ⚪ gray | In review | `dot--review` |
| `REJECTED` | 🔴 red | Rejected | `dot--rejected` |
| `PAUSED` / `status==PAUSED` / toggle Off | ⚪ gray | Off | `dot--off` |

### Metric derivation (from insights row)
- **Results** = `int(conversions[0].value)`; sub-label literally `Purchases`.
- **Reach** ≈ `round(impressions * 0.78)` (display proxy; no backend change).
- **Impressions** = `impressions`.
- **Cost per result** = `spend / results` (`—` if results == 0), formatted `$X.XX`.
- **Amount spent** = `$spend`.
- **Purchase ROAS** = `purchase_roas[0].value` formatted to 2 dp (e.g. `3.10`).

---

## 4. Outputs

- `GET /manager` → `text/html` 200, the full server-rendered shell (includes the account `act_` id, the three tab labels, the nav rail, the table header incl. "Delivery", and a `<script>` tag loading the static JS).
- `GET /manager/static/manager.js` → the polling + render JS (served via a `StaticFiles` mount, mirroring image_proxy's `/img` mount pattern).
- `GET /manager/api/snapshot` → `application/json`, the aggregated read-only payload:

```json
{
  "account": {"id": "act_1029384756", "name": "Apitherapy"},
  "campaigns": [{"id":"...","name":"...","objective":"...","status":"ACTIVE"}],
  "adsets": [{"id":"...","campaign_id":"...","name":"...","daily_budget":5000,"status":"ACTIVE"}],
  "ads": [{
    "id":"...","name":"...","adset_id":"...","campaign_id":"...",
    "status":"ACTIVE","lifecycle_state":"LEARNING","review_status":"...","review_feedback":null,
    "delivery":{"label":"Learning","dot_class":"dot--learning"},
    "creative":{"image_url":"...","headline":"...","primary_text":"...","cta":"Shop Now","page_name":"Apitherapy","link":"..."},
    "metrics":{"results":12,"reach":3900,"impressions":5000,"cost_per_result":"$1.20","amount_spent":"$14.40","roas":"3.10","hook_rate":0.31,"hold_rate":0.22}
  }]
}
```

`campaign_id` for ads is resolved by joining `ads.adset_id → adsets.campaign_id`. Creative headline/primary_text/cta come from `adcreatives.object_story_spec.link_data` (`name`/`message`/`call_to_action`); fall back to `body_text` and `Shop Now`.

---

## 5. File structure (exact paths)

```
dtu/
  routes/
    manager.py            # NEW: router. GET /manager (HTML), GET /manager/api/snapshot (JSON)
  manager_static/
    manager.js            # NEW: polling + render (mounted at /manager/static)
  main.py                 # EDIT: include manager router + mount manager_static
tests/dtu/
  test_manager_ui.py      # NEW: GETs /manager + /manager/api/snapshot, asserts substrings
```

The HTML (with inline CSS) is a Python string constant in `dtu/routes/manager.py` (single page, no template engine). JS is a static file mounted exactly like `image_proxy` mounts `/img`.

---

## 6. Acceptance criteria

1. `curl -s http://localhost:8000/manager` returns **200** and the body contains:
   - the account id substring `act_` (and the name `Apitherapy`),
   - all three tab labels `Campaigns`, `Ad sets`, `Ads`,
   - the column header `Delivery`,
   - the nav-rail label `Audiences`,
   - a status-dot CSS class token (`status-dot`),
   - the green Create button text `Create`.
2. `curl -s http://localhost:8000/manager/api/snapshot` returns **200** JSON with keys `account`, `campaigns`, `adsets`, `ads`; `account.id` starts with `act_`.
3. With an ad whose `lifecycle_state == REJECTED` in the DB, the snapshot's ad `delivery.label == "Rejected"` and `delivery.dot_class == "dot--rejected"`; the rendered manager (or snapshot) carries the red Rejected mapping.
4. The ad preview markup renders the headline + the CTA button text `Shop Now` (verified in the JS template string / a DOM assertion or substring of the JS file).
5. `pytest tests/dtu/test_manager_ui.py` passes: `/manager` 200 and contains `act_`, `Campaigns`, `Delivery`, `status-dot`; `/manager/api/snapshot` 200 with the four keys; a REJECTED ad yields the Rejected delivery mapping.
6. `pytest` stays fully green (no regressions to the existing suite).

---

## 7. References
- Master §4.2 (Ads Manager mimic — trio, columns, preview card, palette).
- Shared contracts §0 (serve at `:8000/manager`), §3 (DTU data + `hook_rate`/`hold_rate`).
- Palette (exact): canvas `#F0F2F5`, white cards `#FFFFFF`, text `#1C1E21`, muted `#65676B`, borders `#DADDE1`, Meta blue `#0866FF`, green Create `#42B72A`.
