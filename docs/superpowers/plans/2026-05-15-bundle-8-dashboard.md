# Bundle 8 — Streamlit Dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One-page Streamlit dashboard polling SQLite every 500ms showing ad cards with state badges and current insights, wallet balance gauge, TX feed (last 20 from `tx_log`), decision log (last 10 from `decision_log`), and sim-time clock.

**Architecture:** Streamlit app reads `dtu/dtu.sqlite` directly in READ-ONLY mode (WAL set by DTU). Auto-refresh every 500ms via `streamlit-autorefresh` (fallback `time.sleep(0.5)+st.rerun()`). Pure-Python component functions render ad cards, tx rows, decision rows from dict-shaped rows so they are testable with `streamlit.testing.v1.AppTest`.

**Tech Stack:** Python 3.11+, Streamlit 1.30+, `streamlit-autorefresh`, `sqlite3` (stdlib), pytest, `streamlit.testing.v1.AppTest`

**Spec reference:** `docs/superpowers/specs/2026-05-15-creative-roulette-design.md` §5 Bundle 8
**Contracts reference:** `docs/superpowers/specs/SHARED_CONTRACTS.md`

**Time budget:** 40 min

---

## File structure

- `dashboard/__init__.py` — package marker.
- `dashboard/db.py` — `open_ro()` read-only SQLite connection; query helpers (`fetch_ads`, `fetch_latest_insights_map`, `fetch_balance_cents`, `fetch_tx_log`, `fetch_decision_log`, `fetch_sim_time`).
- `dashboard/components.py` — pure render helpers: `ad_card(row, latest_insights)`, `tx_row(row)`, `decision_row(row)`, `lifecycle_badge_html(state)`, `wallet_gauge(balance_cents)`.
- `dashboard/app.py` — Streamlit entrypoint, layout, auto-refresh.
- `tests/dashboard/__init__.py`
- `tests/dashboard/test_db.py` — query helper tests against a fixture SQLite.
- `tests/dashboard/test_components.py` — component output tests (HTML substrings + AppTest render).
- `tests/dashboard/test_app.py` — full-app smoke via `AppTest.from_file`.

---

## Task 1: Create dashboard package + read-only DB helpers

**Files:**
- Create: `dashboard/__init__.py`
- Create: `dashboard/db.py`
- Test: `tests/dashboard/__init__.py`, `tests/dashboard/test_db.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/dashboard/test_db.py
from __future__ import annotations

import os
import sqlite3
from pathlib import Path

import pytest

from dashboard.db import (
    open_ro,
    fetch_ads,
    fetch_latest_insights_map,
    fetch_balance_cents,
    fetch_tx_log,
    fetch_decision_log,
)


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    p = tmp_path / "dtu.sqlite"
    conn = sqlite3.connect(p)
    conn.executescript(
        """
        CREATE TABLE ads (
            id TEXT PRIMARY KEY, account_id TEXT, name TEXT, adset_id TEXT,
            creative_id TEXT, status TEXT, review_status TEXT, review_feedback TEXT,
            lifecycle_state TEXT, state_entered_at TEXT, fingerprint TEXT,
            created_at TEXT
        );
        CREATE TABLE adcreatives (
            id TEXT PRIMARY KEY, account_id TEXT, name TEXT,
            object_story_spec_json TEXT, image_url TEXT, body_text TEXT,
            hook_category TEXT, created_at TEXT
        );
        CREATE TABLE adsets (
            id TEXT PRIMARY KEY, account_id TEXT, campaign_id TEXT, name TEXT,
            daily_budget INTEGER, billing_event TEXT, optimization_goal TEXT,
            bid_strategy TEXT, targeting_json TEXT, status TEXT,
            start_time TEXT, created_at TEXT
        );
        CREATE TABLE insights_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT, ad_id TEXT, sim_day INTEGER,
            impressions INTEGER, clicks INTEGER, ctr REAL, cpm REAL,
            spend_cents INTEGER, conversions INTEGER, purchase_roas REAL,
            captured_at TEXT
        );
        CREATE TABLE account_balance (account_id TEXT PRIMARY KEY, balance_cents INTEGER);
        CREATE TABLE tx_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT,
            amount_usdc_cents INTEGER, tx_signature TEXT, note TEXT, created_at TEXT
        );
        CREATE TABLE decision_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT, sim_time TEXT, action TEXT,
            target_id TEXT, reasoning TEXT, created_at TEXT
        );
        INSERT INTO adsets VALUES ('as1','act_X','c1','AS1',1000,'IMPRESSIONS','OFFSITE_CONVERSIONS','LOWEST_COST_WITHOUT_CAP','{}','ACTIVE','2026-05-15T10:00:00','2026-05-15T10:00:00');
        INSERT INTO adcreatives VALUES ('cr1','act_X','C1','{}','http://x','body','transformation','2026-05-15T10:00:00');
        INSERT INTO ads VALUES ('1202000000000a1','act_X','Ad1','as1','cr1','ACTIVE','APPROVED',NULL,'STEADY','2026-05-15T10:00:00','fp_abc123','2026-05-15T10:00:00');
        INSERT INTO insights_snapshots(ad_id,sim_day,impressions,clicks,ctr,cpm,spend_cents,conversions,purchase_roas,captured_at)
            VALUES ('1202000000000a1',1,1000,20,2.0,8.4,1500,4,3.2,'2026-05-15T10:30:00');
        INSERT INTO account_balance VALUES ('act_X',4200);
        INSERT INTO tx_log(kind,amount_usdc_cents,tx_signature,note,created_at)
            VALUES ('topup',2500,'sig1','topup 25 USDC','2026-05-15T10:05:00');
        INSERT INTO decision_log(sim_time,action,target_id,reasoning,created_at)
            VALUES ('2026-05-15T11:00:00','kill_ad','1202000000000a1','CTR low','2026-05-15T11:00:00');
        """
    )
    conn.commit()
    conn.close()
    return p


def test_open_ro_is_read_only(db_path: Path) -> None:
    conn = open_ro(str(db_path))
    with pytest.raises(sqlite3.OperationalError):
        conn.execute("INSERT INTO ads(id,account_id,name,adset_id,creative_id,status,review_status,lifecycle_state,state_entered_at,created_at) VALUES ('x','a','n','as1','cr1','PAUSED','PENDING_REVIEW','PENDING_REVIEW','t','t')")
    conn.close()


def test_fetch_ads_returns_joined_rows(db_path: Path) -> None:
    conn = open_ro(str(db_path))
    rows = fetch_ads(conn, limit=10)
    assert len(rows) == 1
    row = rows[0]
    assert row["id"] == "1202000000000a1"
    assert row["hook_category"] == "transformation"
    assert row["lifecycle_state"] == "STEADY"
    assert row["daily_budget"] == 1000
    assert row["fingerprint"] == "fp_abc123"
    conn.close()


def test_fetch_latest_insights_map(db_path: Path) -> None:
    conn = open_ro(str(db_path))
    m = fetch_latest_insights_map(conn)
    assert m["1202000000000a1"]["ctr"] == 2.0
    assert m["1202000000000a1"]["purchase_roas"] == 3.2
    conn.close()


def test_fetch_balance_tx_decision(db_path: Path) -> None:
    conn = open_ro(str(db_path))
    assert fetch_balance_cents(conn, "act_X") == 4200
    txs = fetch_tx_log(conn, limit=20)
    assert txs[0]["kind"] == "topup"
    decs = fetch_decision_log(conn, limit=10)
    assert decs[0]["action"] == "kill_ad"
    conn.close()
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/dashboard/test_db.py -v
```

Expected: FAIL with `ModuleNotFoundError: No module named 'dashboard.db'`.

- [ ] **Step 3: Implement minimal code to pass**

```python
# dashboard/__init__.py
```

```python
# dashboard/db.py
from __future__ import annotations

import sqlite3
from typing import Any


def open_ro(path: str) -> sqlite3.Connection:
    """Open SQLite in URI read-only mode. DTU sets WAL on its own connection."""
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def _rows(cur: sqlite3.Cursor) -> list[dict[str, Any]]:
    return [dict(r) for r in cur.fetchall()]


def fetch_ads(conn: sqlite3.Connection, limit: int = 10) -> list[dict[str, Any]]:
    cur = conn.execute(
        """
        SELECT
            ads.id, ads.account_id, ads.name, ads.adset_id, ads.creative_id,
            ads.status, ads.review_status, ads.review_feedback,
            ads.lifecycle_state, ads.state_entered_at, ads.fingerprint,
            ads.created_at,
            adcreatives.hook_category AS hook_category,
            adsets.daily_budget AS daily_budget
        FROM ads
        LEFT JOIN adcreatives ON adcreatives.id = ads.creative_id
        LEFT JOIN adsets ON adsets.id = ads.adset_id
        ORDER BY ads.created_at DESC
        LIMIT ?
        """,
        (limit,),
    )
    return _rows(cur)


def fetch_latest_insights_map(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    cur = conn.execute(
        """
        SELECT i.ad_id, i.impressions, i.clicks, i.ctr, i.cpm,
               i.spend_cents, i.conversions, i.purchase_roas, i.captured_at
        FROM insights_snapshots i
        JOIN (
            SELECT ad_id, MAX(id) AS max_id FROM insights_snapshots GROUP BY ad_id
        ) latest ON latest.ad_id = i.ad_id AND latest.max_id = i.id
        """
    )
    out: dict[str, dict[str, Any]] = {}
    for r in cur.fetchall():
        d = dict(r)
        out[d["ad_id"]] = d
    return out


def fetch_balance_cents(conn: sqlite3.Connection, account_id: str) -> int:
    cur = conn.execute(
        "SELECT balance_cents FROM account_balance WHERE account_id = ?", (account_id,)
    )
    row = cur.fetchone()
    return int(row["balance_cents"]) if row else 0


def fetch_tx_log(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    cur = conn.execute(
        "SELECT id, kind, amount_usdc_cents, tx_signature, note, created_at "
        "FROM tx_log ORDER BY id DESC LIMIT ?",
        (limit,),
    )
    return _rows(cur)


def fetch_decision_log(conn: sqlite3.Connection, limit: int = 10) -> list[dict[str, Any]]:
    cur = conn.execute(
        "SELECT id, sim_time, action, target_id, reasoning, created_at "
        "FROM decision_log ORDER BY id DESC LIMIT ?",
        (limit,),
    )
    return _rows(cur)


def fetch_sim_time(conn: sqlite3.Connection) -> dict[str, Any]:
    """Best-effort read from sim_state. Returns {epoch_real, multiplier} or empty."""
    try:
        cur = conn.execute("SELECT key, value FROM sim_state")
        return {r["key"]: r["value"] for r in cur.fetchall()}
    except sqlite3.OperationalError:
        return {}
```

```python
# tests/dashboard/__init__.py
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/dashboard/test_db.py -v
```

Expected: PASS (4 tests).

- [ ] **Step 5: Commit**

```bash
git add dashboard/__init__.py dashboard/db.py tests/dashboard/__init__.py tests/dashboard/test_db.py
git commit -m "feat(dashboard): read-only SQLite query helpers"
```

---

## Task 2: Lifecycle badge + ad_card component

**Files:**
- Create: `dashboard/components.py`
- Test: `tests/dashboard/test_components.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/dashboard/test_components.py
from __future__ import annotations

import pytest

from dashboard.components import (
    lifecycle_badge_html,
    ad_card_html,
    tx_row_html,
    decision_row_html,
    wallet_color,
)


def test_lifecycle_badge_colors() -> None:
    assert "#10b981" in lifecycle_badge_html("STEADY")        # green
    assert "#f59e0b" in lifecycle_badge_html("LEARNING")      # amber
    assert "#ef4444" in lifecycle_badge_html("REJECTED")      # red
    assert "#6b7280" in lifecycle_badge_html("PENDING_REVIEW")  # gray
    assert "#ef4444" in lifecycle_badge_html("KILLED")        # red
    assert "#f59e0b" in lifecycle_badge_html("FATIGUING")     # amber
    assert "STEADY" in lifecycle_badge_html("STEADY")


def test_ad_card_html_contents() -> None:
    row = {
        "id": "1202000000000a1",
        "hook_category": "transformation",
        "lifecycle_state": "STEADY",
        "daily_budget": 1500,
        "fingerprint": "fp_abcdef123",
    }
    insights = {"ctr": 2.34, "purchase_roas": 3.21}
    html = ad_card_html(row, insights)
    # last 4 of ad id
    assert "00a1" in html
    assert "transformation" in html
    assert "STEADY" in html
    # CTR formatted
    assert "2.34" in html
    # ROAS formatted
    assert "3.21" in html
    # budget shown as dollars
    assert "$15.00" in html
    # fingerprint truncated
    assert "fp_abcde" in html


def test_ad_card_html_handles_missing_insights() -> None:
    row = {
        "id": "1202000000000b2",
        "hook_category": None,
        "lifecycle_state": "PENDING_REVIEW",
        "daily_budget": None,
        "fingerprint": None,
    }
    html = ad_card_html(row, None)
    assert "00b2" in html
    assert "PENDING_REVIEW" in html
    assert "—" in html  # em-dash for missing


def test_tx_row_html() -> None:
    row = {
        "id": 1,
        "kind": "topup",
        "amount_usdc_cents": 2500,
        "tx_signature": "5j7sABCDEFGHIJKLMNOP",
        "note": "topup 25 USDC",
        "created_at": "2026-05-15T10:05:00",
    }
    html = tx_row_html(row)
    assert "topup" in html
    assert "$25.00" in html
    assert "5j7sABCD" in html  # truncated signature


def test_decision_row_html() -> None:
    row = {
        "id": 1,
        "sim_time": "2026-05-15T11:00:00",
        "action": "kill_ad",
        "target_id": "1202000000000a1",
        "reasoning": "CTR < 0.8% after LEARNING",
        "created_at": "2026-05-15T11:00:00",
    }
    html = decision_row_html(row)
    assert "kill_ad" in html
    assert "00a1" in html
    assert "CTR" in html


def test_wallet_color_bands() -> None:
    # cents thresholds: >$25 green, $10-25 amber, <$10 red
    assert wallet_color(3000) == "#10b981"  # $30 green
    assert wallet_color(2500) == "#f59e0b"  # exactly $25 -> amber band
    assert wallet_color(1500) == "#f59e0b"  # amber
    assert wallet_color(900) == "#ef4444"   # red
    assert wallet_color(0) == "#ef4444"
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/dashboard/test_components.py -v
```

Expected: FAIL with `ModuleNotFoundError` / `ImportError`.

- [ ] **Step 3: Implement minimal code to pass**

```python
# dashboard/components.py
from __future__ import annotations

from typing import Any

import streamlit as st

_LIFECYCLE_COLOR: dict[str, str] = {
    "PENDING_REVIEW": "#6b7280",  # gray
    "ACTIVE": "#10b981",          # green
    "LEARNING": "#f59e0b",        # amber
    "STEADY": "#10b981",          # green
    "FATIGUING": "#f59e0b",       # amber
    "REJECTED": "#ef4444",        # red
    "KILLED": "#ef4444",          # red
}


def lifecycle_badge_html(state: str) -> str:
    color = _LIFECYCLE_COLOR.get(state, "#6b7280")
    return (
        f'<span style="background:{color};color:#fff;padding:2px 8px;'
        f'border-radius:10px;font-size:11px;font-weight:600;">{state}</span>'
    )


def _last4(s: str | None) -> str:
    if not s:
        return "----"
    return s[-4:]


def _fmt_money_cents(cents: int | None) -> str:
    if cents is None:
        return "—"
    return f"${cents / 100:.2f}"


def _fmt_float(v: Any, digits: int = 2) -> str:
    if v is None:
        return "—"
    try:
        return f"{float(v):.{digits}f}"
    except (TypeError, ValueError):
        return "—"


def ad_card_html(row: dict[str, Any], insights: dict[str, Any] | None) -> str:
    ad_id_tail = _last4(row.get("id"))
    hook = row.get("hook_category") or "—"
    state = row.get("lifecycle_state") or "—"
    budget = _fmt_money_cents(row.get("daily_budget"))
    fp = row.get("fingerprint") or ""
    fp_short = (fp[:8] if fp else "—")
    ctr = _fmt_float(insights.get("ctr") if insights else None)
    roas = _fmt_float(insights.get("purchase_roas") if insights else None)
    badge = lifecycle_badge_html(state)
    return (
        f'<div style="border:1px solid #e5e7eb;border-radius:8px;padding:10px;'
        f'margin-bottom:8px;background:#fff;">'
        f'<div style="display:flex;justify-content:space-between;align-items:center;">'
        f'<strong style="font-family:monospace;">…{ad_id_tail}</strong> {badge}'
        f'</div>'
        f'<div style="margin-top:6px;font-size:13px;color:#374151;">'
        f'hook: <b>{hook}</b></div>'
        f'<div style="font-size:13px;color:#374151;">'
        f'CTR: <b>{ctr}</b> &nbsp; ROAS: <b>{roas}</b></div>'
        f'<div style="font-size:13px;color:#374151;">'
        f'budget/day: <b>{budget}</b></div>'
        f'<div style="font-size:11px;color:#9ca3af;font-family:monospace;">'
        f'fp: {fp_short}</div>'
        f'</div>'
    )


def tx_row_html(row: dict[str, Any]) -> str:
    amount = _fmt_money_cents(row.get("amount_usdc_cents"))
    sig = (row.get("tx_signature") or "")[:8]
    return (
        f'<div style="border-bottom:1px solid #f3f4f6;padding:4px 0;font-size:12px;">'
        f'<span style="font-family:monospace;color:#6b7280;">{row.get("created_at","")}</span> '
        f'<b>{row.get("kind","")}</b> {amount} '
        f'<span style="font-family:monospace;color:#9ca3af;">{sig}</span> '
        f'<span style="color:#6b7280;">{row.get("note") or ""}</span>'
        f'</div>'
    )


def decision_row_html(row: dict[str, Any]) -> str:
    target = _last4(row.get("target_id"))
    return (
        f'<div style="border-bottom:1px solid #f3f4f6;padding:4px 0;font-size:12px;">'
        f'<span style="font-family:monospace;color:#6b7280;">{row.get("sim_time","")}</span> '
        f'<b>{row.get("action","")}</b> '
        f'<span style="font-family:monospace;">…{target}</span> '
        f'<span style="color:#374151;">— {row.get("reasoning","")}</span>'
        f'</div>'
    )


def wallet_color(balance_cents: int) -> str:
    if balance_cents > 2500:
        return "#10b981"
    if balance_cents >= 1000:
        return "#f59e0b"
    return "#ef4444"


def render_ad_card(row: dict[str, Any], insights: dict[str, Any] | None) -> None:
    """Streamlit-side renderer. Pure HTML via markdown."""
    st.markdown(ad_card_html(row, insights), unsafe_allow_html=True)


def render_tx_row(row: dict[str, Any]) -> None:
    st.markdown(tx_row_html(row), unsafe_allow_html=True)


def render_decision_row(row: dict[str, Any]) -> None:
    st.markdown(decision_row_html(row), unsafe_allow_html=True)


def render_wallet_gauge(balance_cents: int, cap_cents: int = 5000) -> None:
    color = wallet_color(balance_cents)
    pct = max(0.0, min(1.0, balance_cents / cap_cents))
    bar_html = (
        f'<div style="background:#f3f4f6;border-radius:6px;height:18px;width:100%;">'
        f'<div style="background:{color};width:{pct*100:.1f}%;height:18px;'
        f'border-radius:6px;"></div></div>'
        f'<div style="font-size:13px;margin-top:4px;">'
        f'Wallet: <b>${balance_cents/100:.2f}</b> / ${cap_cents/100:.2f}</div>'
    )
    st.markdown(bar_html, unsafe_allow_html=True)
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/dashboard/test_components.py -v
```

Expected: PASS (6 tests).

- [ ] **Step 5: Commit**

```bash
git add dashboard/components.py tests/dashboard/test_components.py
git commit -m "feat(dashboard): ad_card, tx_row, decision_row, wallet gauge components"
```

---

## Task 3: Aliases `ad_card`, `tx_row`, `decision_row` for spec parity + Streamlit render test

**Files:**
- Modify: `dashboard/components.py` (add public function aliases)
- Test: `tests/dashboard/test_components.py` (extend)

- [ ] **Step 1: Write the failing test**

Append to `tests/dashboard/test_components.py`:

```python
from streamlit.testing.v1 import AppTest


def test_ad_card_renders_via_apptest(tmp_path) -> None:
    script = tmp_path / "page.py"
    script.write_text(
        "import streamlit as st\n"
        "from dashboard.components import ad_card\n"
        "ad_card({'id':'1202000000000a1','hook_category':'FOMO',"
        "'lifecycle_state':'STEADY','daily_budget':1500,'fingerprint':'fp_xyz'},"
        " {'ctr':1.23,'purchase_roas':2.5})\n"
    )
    at = AppTest.from_file(str(script))
    at.run(timeout=5)
    assert not at.exception
    blob = "\n".join(m.value for m in at.markdown)
    assert "00a1" in blob
    assert "FOMO" in blob
    assert "STEADY" in blob


def test_tx_row_and_decision_row_aliases_exist() -> None:
    from dashboard.components import ad_card, tx_row, decision_row
    assert callable(ad_card)
    assert callable(tx_row)
    assert callable(decision_row)
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/dashboard/test_components.py::test_tx_row_and_decision_row_aliases_exist -v
```

Expected: FAIL with `ImportError: cannot import name 'ad_card'`.

- [ ] **Step 3: Implement minimal code to pass**

Append to `dashboard/components.py`:

```python
# Public spec-named aliases (Bundle 8 contract: ad_card(row, latest_insights),
# tx_row(row), decision_row(row)).
ad_card = render_ad_card
tx_row = render_tx_row
decision_row = render_decision_row
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/dashboard/test_components.py -v
```

Expected: PASS (all tests including the two new ones).

- [ ] **Step 5: Commit**

```bash
git add dashboard/components.py tests/dashboard/test_components.py
git commit -m "feat(dashboard): expose ad_card/tx_row/decision_row aliases for spec parity"
```

---

## Task 4: Streamlit app layout with auto-refresh

**Files:**
- Create: `dashboard/app.py`
- Test: `tests/dashboard/test_app.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/dashboard/test_app.py
from __future__ import annotations

import os
import sqlite3
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest


@pytest.fixture
def populated_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    p = tmp_path / "dtu.sqlite"
    conn = sqlite3.connect(p)
    conn.executescript(
        """
        CREATE TABLE ads (
            id TEXT PRIMARY KEY, account_id TEXT, name TEXT, adset_id TEXT,
            creative_id TEXT, status TEXT, review_status TEXT, review_feedback TEXT,
            lifecycle_state TEXT, state_entered_at TEXT, fingerprint TEXT,
            created_at TEXT
        );
        CREATE TABLE adcreatives (
            id TEXT PRIMARY KEY, account_id TEXT, name TEXT,
            object_story_spec_json TEXT, image_url TEXT, body_text TEXT,
            hook_category TEXT, created_at TEXT
        );
        CREATE TABLE adsets (
            id TEXT PRIMARY KEY, account_id TEXT, campaign_id TEXT, name TEXT,
            daily_budget INTEGER, billing_event TEXT, optimization_goal TEXT,
            bid_strategy TEXT, targeting_json TEXT, status TEXT,
            start_time TEXT, created_at TEXT
        );
        CREATE TABLE insights_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT, ad_id TEXT, sim_day INTEGER,
            impressions INTEGER, clicks INTEGER, ctr REAL, cpm REAL,
            spend_cents INTEGER, conversions INTEGER, purchase_roas REAL,
            captured_at TEXT
        );
        CREATE TABLE account_balance (account_id TEXT PRIMARY KEY, balance_cents INTEGER);
        CREATE TABLE tx_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT,
            amount_usdc_cents INTEGER, tx_signature TEXT, note TEXT, created_at TEXT
        );
        CREATE TABLE decision_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT, sim_time TEXT, action TEXT,
            target_id TEXT, reasoning TEXT, created_at TEXT
        );
        CREATE TABLE sim_state (key TEXT PRIMARY KEY, value TEXT);
        INSERT INTO sim_state VALUES ('multiplier','4800');
        INSERT INTO adsets VALUES ('as1','act_X','c1','AS1',1500,'IMPRESSIONS','OFFSITE_CONVERSIONS','LOWEST_COST_WITHOUT_CAP','{}','ACTIVE','2026-05-15T10:00:00','2026-05-15T10:00:00');
        INSERT INTO adcreatives VALUES ('cr1','act_X','C1','{}','http://x','body','transformation','2026-05-15T10:00:00');
        INSERT INTO ads VALUES ('1202000000000a1','act_X','Ad1','as1','cr1','ACTIVE','APPROVED',NULL,'STEADY','2026-05-15T10:00:00','fp_abc12345','2026-05-15T10:00:00');
        INSERT INTO insights_snapshots(ad_id,sim_day,impressions,clicks,ctr,cpm,spend_cents,conversions,purchase_roas,captured_at)
            VALUES ('1202000000000a1',1,1000,20,2.0,8.4,1500,4,3.2,'2026-05-15T10:30:00');
        INSERT INTO account_balance VALUES ('act_X',3500);
        INSERT INTO tx_log(kind,amount_usdc_cents,tx_signature,note,created_at)
            VALUES ('topup',2500,'5j7sABCDEFGH','topup 25 USDC','2026-05-15T10:05:00');
        INSERT INTO decision_log(sim_time,action,target_id,reasoning,created_at)
            VALUES ('2026-05-15T11:00:00','kill_ad','1202000000000a1','CTR < 0.8%','2026-05-15T11:00:00');
        """
    )
    conn.commit()
    conn.close()
    monkeypatch.setenv("CREATIVE_ROULETTE_DB", str(p))
    monkeypatch.setenv("CREATIVE_ROULETTE_ACCOUNT_ID", "act_X")
    monkeypatch.setenv("CREATIVE_ROULETTE_DISABLE_AUTOREFRESH", "1")
    return p


def test_app_renders_without_exception(populated_db: Path) -> None:
    at = AppTest.from_file("dashboard/app.py")
    at.run(timeout=10)
    assert not at.exception
    blob = "\n".join(m.value for m in at.markdown)
    # ad card content
    assert "00a1" in blob
    assert "STEADY" in blob
    assert "transformation" in blob
    # wallet + tx + decision
    assert "$35.00" in blob or "35.00" in blob
    assert "topup" in blob
    assert "kill_ad" in blob


def test_app_handles_missing_db_gracefully(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CREATIVE_ROULETTE_DB", str(tmp_path / "does_not_exist.sqlite"))
    monkeypatch.setenv("CREATIVE_ROULETTE_DISABLE_AUTOREFRESH", "1")
    at = AppTest.from_file("dashboard/app.py")
    at.run(timeout=5)
    assert not at.exception
    blob = "\n".join(m.value for m in at.markdown)
    assert "waiting" in blob.lower() or "no database" in blob.lower()
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/dashboard/test_app.py -v
```

Expected: FAIL — `dashboard/app.py` does not yet read env or render layout.

- [ ] **Step 3: Implement minimal code to pass**

```python
# dashboard/app.py
from __future__ import annotations

import os
import sqlite3
from pathlib import Path

import streamlit as st

from dashboard.db import (
    open_ro,
    fetch_ads,
    fetch_latest_insights_map,
    fetch_balance_cents,
    fetch_tx_log,
    fetch_decision_log,
    fetch_sim_time,
)
from dashboard.components import (
    ad_card,
    tx_row,
    decision_row,
    render_wallet_gauge,
)

DB_PATH = os.environ.get("CREATIVE_ROULETTE_DB", "dtu/dtu.sqlite")
ACCOUNT_ID = os.environ.get("CREATIVE_ROULETTE_ACCOUNT_ID", "act_X")
WALLET_CAP_CENTS = int(os.environ.get("CREATIVE_ROULETTE_WALLET_CAP_CENTS", "5000"))
REFRESH_MS = int(os.environ.get("CREATIVE_ROULETTE_REFRESH_MS", "500"))
DISABLE_AUTOREFRESH = os.environ.get("CREATIVE_ROULETTE_DISABLE_AUTOREFRESH") == "1"

st.set_page_config(page_title="Creative Roulette", layout="wide")


def _autorefresh() -> None:
    if DISABLE_AUTOREFRESH:
        return
    try:
        from streamlit_autorefresh import st_autorefresh  # type: ignore

        st_autorefresh(interval=REFRESH_MS, key="cr_autorefresh")
    except ImportError:
        import time

        time.sleep(REFRESH_MS / 1000.0)
        st.rerun()


def main() -> None:
    st.title("Creative Roulette")

    if not Path(DB_PATH).exists():
        st.markdown("**Waiting for database…** No database at `" + DB_PATH + "` yet.")
        _autorefresh()
        return

    try:
        conn = open_ro(DB_PATH)
    except sqlite3.OperationalError as e:
        st.markdown(f"**Waiting for database…** ({e})")
        _autorefresh()
        return

    try:
        sim = fetch_sim_time(conn)
        ads = fetch_ads(conn, limit=10)
        insights_map = fetch_latest_insights_map(conn)
        balance = fetch_balance_cents(conn, ACCOUNT_ID)
        txs = fetch_tx_log(conn, limit=20)
        decisions = fetch_decision_log(conn, limit=10)
    finally:
        conn.close()

    top_l, top_r = st.columns([1, 2])
    with top_l:
        st.subheader("Sim clock")
        st.markdown(
            f"multiplier: **{sim.get('multiplier', '—')}**  \n"
            f"epoch_real: `{sim.get('epoch_real', '—')}`"
        )
    with top_r:
        st.subheader("Wallet")
        render_wallet_gauge(balance, cap_cents=WALLET_CAP_CENTS)

    st.divider()
    st.subheader("Ads")
    cols = st.columns(2)
    for i, row in enumerate(ads):
        with cols[i % 2]:
            ad_card(row, insights_map.get(row["id"]))

    st.divider()
    bot_l, bot_r = st.columns(2)
    with bot_l:
        st.subheader("TX feed")
        for r in txs:
            tx_row(r)
    with bot_r:
        st.subheader("Decision log")
        for r in decisions:
            decision_row(r)

    _autorefresh()


main()
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/dashboard/test_app.py -v
```

Expected: PASS (2 tests).

- [ ] **Step 5: Commit**

```bash
git add dashboard/app.py tests/dashboard/test_app.py
git commit -m "feat(dashboard): streamlit layout with 500ms auto-refresh"
```

---

## Task 5: Wire `streamlit-autorefresh` into requirements + smoke

**Files:**
- Modify: `requirements.txt` (add `streamlit-autorefresh`)
- Test: manual smoke (no new pytest)

- [ ] **Step 1: Write the failing test**

```bash
# Smoke: confirm the package is declared (regression guard).
grep -q "streamlit-autorefresh" requirements.txt && echo OK || (echo MISSING; exit 1)
```

Expected: FAIL with `MISSING`.

- [ ] **Step 2: Run test, verify it fails**

```bash
grep -q "streamlit-autorefresh" requirements.txt && echo OK || (echo MISSING; exit 1)
```

Expected: `MISSING`.

- [ ] **Step 3: Implement minimal code to pass**

Append a single line to `requirements.txt`:

```
streamlit-autorefresh>=1.0.1
```

- [ ] **Step 4: Run test, verify pass**

```bash
grep -q "streamlit-autorefresh" requirements.txt && echo OK || (echo MISSING; exit 1)
pip install streamlit-autorefresh
python -c "import streamlit_autorefresh; print('ok')"
```

Expected: `OK` then `ok`.

- [ ] **Step 5: Commit**

```bash
git add requirements.txt
git commit -m "feat(dashboard): pin streamlit-autorefresh dep"
```

---

## Task 6: End-to-end smoke against a live DTU SQLite

**Files:**
- Create: `scripts/smoke_dashboard.sh`

- [ ] **Step 1: Write the failing test**

```bash
test -x scripts/smoke_dashboard.sh && echo OK || (echo MISSING; exit 1)
```

Expected: FAIL with `MISSING`.

- [ ] **Step 2: Run test, verify it fails**

```bash
test -x scripts/smoke_dashboard.sh && echo OK || (echo MISSING; exit 1)
```

Expected: `MISSING`.

- [ ] **Step 3: Implement minimal code to pass**

```bash
# scripts/smoke_dashboard.sh
#!/usr/bin/env bash
set -euo pipefail

# Boots streamlit in headless mode against dtu/dtu.sqlite, hits :8501 once,
# kills the process. Requires DTU to have already created the SQLite file.

PORT="${DASHBOARD_PORT:-8501}"
DB="${CREATIVE_ROULETTE_DB:-dtu/dtu.sqlite}"

if [[ ! -f "$DB" ]]; then
  echo "smoke: no DB at $DB — start DTU first" >&2
  exit 1
fi

streamlit run dashboard/app.py \
  --server.port "$PORT" \
  --server.headless true \
  --browser.gatherUsageStats false \
  >/tmp/streamlit.log 2>&1 &
SPID=$!
trap "kill $SPID 2>/dev/null || true" EXIT

# Poll up to 10s for readiness.
for _ in $(seq 1 50); do
  if curl -fs "http://localhost:$PORT/" >/dev/null; then
    echo "dashboard OK"
    exit 0
  fi
  sleep 0.2
done

echo "dashboard FAILED to come up" >&2
tail -n 50 /tmp/streamlit.log >&2 || true
exit 1
```

Then:

```bash
chmod +x scripts/smoke_dashboard.sh
```

- [ ] **Step 4: Run test, verify pass**

```bash
test -x scripts/smoke_dashboard.sh && echo OK
# Full smoke (requires DTU running with seeded SQLite):
# bash scripts/smoke_dashboard.sh
```

Expected: `OK`.

- [ ] **Step 5: Commit**

```bash
git add scripts/smoke_dashboard.sh
git commit -m "feat(dashboard): headless smoke script for :8501"
```

---

## Task 7: Run the full bundle test suite

**Files:** none — verification only.

- [ ] **Step 1: Write the failing test**

```bash
pytest tests/dashboard -v --tb=short
```

Expected: all 12 tests PASS. If any fail, jump back to the owning task and fix.

- [ ] **Step 2: Run test, verify it fails**

If a regression appears, output points at the failing test by name.

- [ ] **Step 3: Implement minimal code to pass**

Fix referenced module(s). No new code expected if Tasks 1–6 ran clean.

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/dashboard -v
```

Expected: PASS (12 tests).

- [ ] **Step 5: Commit**

If fixes were needed:

```bash
git add -A
git commit -m "fix(dashboard): green full bundle test suite"
```

Otherwise skip the commit.

---

## Final acceptance

Copied verbatim from spec §5 Bundle 8:

1. `streamlit run dashboard/app.py` opens at :8501 with the layout populated.
2. While DTU runs and agent ships ads, cards animate state changes within 1s of DB write.
3. TX feed updates as `tx_log` rows append.
