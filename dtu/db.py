from __future__ import annotations

import os
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterator

DB_PATH = os.environ.get("DTU_DB_PATH", "dtu/dtu.sqlite")

SCHEMA = """
CREATE TABLE IF NOT EXISTS campaigns (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    name TEXT NOT NULL,
    objective TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'PAUSED',
    buying_type TEXT NOT NULL DEFAULT 'AUCTION',
    special_ad_categories_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS adsets (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    campaign_id TEXT NOT NULL,
    name TEXT NOT NULL,
    daily_budget INTEGER NOT NULL,
    billing_event TEXT NOT NULL,
    optimization_goal TEXT NOT NULL,
    bid_strategy TEXT NOT NULL DEFAULT 'LOWEST_COST_WITHOUT_CAP',
    targeting_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'PAUSED',
    start_time TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS adcreatives (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    name TEXT NOT NULL,
    object_story_spec_json TEXT NOT NULL,
    image_url TEXT,
    body_text TEXT,
    hook_category TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ads (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    name TEXT NOT NULL,
    adset_id TEXT NOT NULL,
    creative_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'PAUSED',
    review_status TEXT NOT NULL DEFAULT 'PENDING_REVIEW',
    review_feedback TEXT,
    lifecycle_state TEXT NOT NULL DEFAULT 'PENDING_REVIEW',
    state_entered_at TEXT NOT NULL,
    fingerprint TEXT,
    destiny TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS insights_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ad_id TEXT NOT NULL,
    sim_day INTEGER NOT NULL,
    impressions INTEGER NOT NULL,
    clicks INTEGER NOT NULL,
    ctr REAL NOT NULL,
    cpm REAL NOT NULL,
    spend_cents INTEGER NOT NULL,
    conversions INTEGER NOT NULL,
    purchase_roas REAL NOT NULL,
    hook_rate REAL NOT NULL DEFAULT 0,
    hold_rate REAL NOT NULL DEFAULT 0,
    captured_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS account_balance (
    account_id TEXT PRIMARY KEY,
    balance_cents INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS tx_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    amount_usdc_cents INTEGER,
    tx_signature TEXT,
    note TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS decision_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sim_time TEXT NOT NULL,
    action TEXT NOT NULL,
    target_id TEXT,
    reasoning TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sim_state (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

_LAST_SNOWFLAKE = 0


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def _add_column_if_missing(conn, table: str, column: str, decl: str) -> None:
    existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")


def _migrate(conn) -> None:
    _add_column_if_missing(conn, "ads", "destiny", "TEXT")
    _add_column_if_missing(conn, "insights_snapshots", "hook_rate", "REAL NOT NULL DEFAULT 0")
    _add_column_if_missing(conn, "insights_snapshots", "hold_rate", "REAL NOT NULL DEFAULT 0")


def init_db() -> None:
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    with db() as conn:
        conn.executescript(SCHEMA)
        _migrate(conn)
        conn.execute(
            "INSERT OR IGNORE INTO sim_state(key, value) VALUES (?, ?)",
            ("epoch_real", str(time.time())),
        )
        conn.execute(
            "INSERT OR IGNORE INTO sim_state(key, value) VALUES (?, ?)",
            ("multiplier", "4800"),
        )
        conn.execute(
            "INSERT OR IGNORE INTO sim_state(key, value) VALUES (?, ?)",
            ("ticked_sim_days", "0"),
        )


@contextmanager
def db() -> Iterator[sqlite3.Connection]:
    conn = _connect()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def get_conn() -> Iterator[sqlite3.Connection]:
    with db() as conn:
        yield conn


def snowflake() -> str:
    global _LAST_SNOWFLAKE
    candidate = int(f"1202{str(time.time_ns())[-11:].rjust(11, '0')}")
    if candidate <= _LAST_SNOWFLAKE:
        candidate = _LAST_SNOWFLAKE + 1
    _LAST_SNOWFLAKE = candidate
    return str(candidate)


def iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()
