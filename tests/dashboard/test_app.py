from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from dtu import db as dtu_db


@pytest.fixture
def populated_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "dashboard.sqlite"
    conn = sqlite3.connect(path)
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
        INSERT INTO sim_state VALUES ('epoch_real', '1747303200.0');
        INSERT INTO sim_state VALUES ('multiplier', '4800');
        INSERT INTO sim_state VALUES ('ticked_sim_days', '0');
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
    monkeypatch.setattr(dtu_db, "DB_PATH", str(path))
    monkeypatch.setenv("CREATIVE_ROULETTE_ACCOUNT_ID", "act_X")
    monkeypatch.setenv("CREATIVE_ROULETTE_DISABLE_AUTOREFRESH", "1")
    return path


def test_app_renders_without_exception(populated_db: Path) -> None:
    app = AppTest.from_file("dashboard/app.py")
    app.run(timeout=10)
    assert not app.exception
    blob = "\n".join(markdown.value for markdown in app.markdown)
    assert "00a1" in blob
    assert "STEADY" in blob
    assert "transformation" in blob
    assert "$35.00" in blob or "35.00" in blob
    assert "topup" in blob
    assert "kill_ad" in blob


def test_app_handles_missing_db_gracefully(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dtu_db, "DB_PATH", str(tmp_path / "missing.sqlite"))
    monkeypatch.setenv("CREATIVE_ROULETTE_DISABLE_AUTOREFRESH", "1")
    app = AppTest.from_file("dashboard/app.py")
    app.run(timeout=5)
    assert not app.exception
    blob = "\n".join(markdown.value for markdown in app.markdown)
    assert "waiting" in blob.lower() or "no database" in blob.lower()
