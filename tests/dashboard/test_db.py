from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from dashboard.db import (
    fetch_ads,
    fetch_balance_cents,
    fetch_decision_log,
    fetch_latest_insights_map,
    fetch_tx_log,
    open_ro,
)


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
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
    return path


def test_open_ro_is_read_only(db_path: Path) -> None:
    conn = open_ro(str(db_path))
    with pytest.raises(sqlite3.OperationalError):
        conn.execute(
            "INSERT INTO ads(id,account_id,name,adset_id,creative_id,status,review_status,lifecycle_state,state_entered_at,created_at) "
            "VALUES ('x','a','n','as1','cr1','PAUSED','PENDING_REVIEW','PENDING_REVIEW','t','t')"
        )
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
    insights_map = fetch_latest_insights_map(conn)
    assert insights_map["1202000000000a1"]["ctr"] == 2.0
    assert insights_map["1202000000000a1"]["purchase_roas"] == 3.2
    conn.close()


def test_fetch_balance_tx_decision(db_path: Path) -> None:
    conn = open_ro(str(db_path))
    assert fetch_balance_cents(conn, "act_X") == 4200
    tx_rows = fetch_tx_log(conn, limit=20)
    assert tx_rows[0]["kind"] == "topup"
    decision_rows = fetch_decision_log(conn, limit=10)
    assert decision_rows[0]["action"] == "kill_ad"
    conn.close()
