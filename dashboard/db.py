from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
import time
from typing import Any

from dtu import db as dtu_db


def open_ro(path: str | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{path or dtu_db.DB_PATH}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _rows(cursor: sqlite3.Cursor) -> list[dict[str, Any]]:
    return [dict(row) for row in cursor.fetchall()]


def fetch_ads(conn: sqlite3.Connection, limit: int = 10) -> list[dict[str, Any]]:
    cursor = conn.execute(
        """
        SELECT
            ads.id,
            ads.account_id,
            ads.name,
            ads.adset_id,
            ads.creative_id,
            ads.status,
            ads.review_status,
            ads.review_feedback,
            ads.lifecycle_state,
            ads.state_entered_at,
            ads.fingerprint,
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
    return _rows(cursor)


def fetch_latest_insights_map(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    cursor = conn.execute(
        """
        SELECT
            snapshots.ad_id,
            snapshots.impressions,
            snapshots.clicks,
            snapshots.ctr,
            snapshots.cpm,
            snapshots.spend_cents,
            snapshots.conversions,
            snapshots.purchase_roas,
            snapshots.captured_at
        FROM insights_snapshots AS snapshots
        INNER JOIN (
            SELECT ad_id, MAX(id) AS max_id
            FROM insights_snapshots
            GROUP BY ad_id
        ) AS latest
            ON latest.ad_id = snapshots.ad_id
           AND latest.max_id = snapshots.id
        """
    )
    return {row["ad_id"]: dict(row) for row in cursor.fetchall()}


def fetch_balance_cents(conn: sqlite3.Connection, account_id: str) -> int:
    cursor = conn.execute(
        "SELECT balance_cents FROM account_balance WHERE account_id = ?",
        (account_id,),
    )
    row = cursor.fetchone()
    return int(row["balance_cents"]) if row is not None else 0


def fetch_tx_log(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    cursor = conn.execute(
        """
        SELECT id, kind, amount_usdc_cents, tx_signature, note, created_at
        FROM tx_log
        ORDER BY id DESC
        LIMIT ?
        """,
        (limit,),
    )
    return _rows(cursor)


def fetch_decision_log(conn: sqlite3.Connection, limit: int = 10) -> list[dict[str, Any]]:
    cursor = conn.execute(
        """
        SELECT id, sim_time, action, target_id, reasoning, created_at
        FROM decision_log
        ORDER BY id DESC
        LIMIT ?
        """,
        (limit,),
    )
    return _rows(cursor)


def fetch_sim_time(conn: sqlite3.Connection) -> dict[str, Any]:
    try:
        cursor = conn.execute("SELECT key, value FROM sim_state")
    except sqlite3.OperationalError:
        return {}
    return {row["key"]: row["value"] for row in cursor.fetchall()}


def compute_sim_clock(sim_state: dict[str, Any]) -> dict[str, Any]:
    try:
        epoch_real = float(sim_state.get("epoch_real", time.time()))
        multiplier = int(sim_state.get("multiplier", 4800))
        ticked_sim_days = int(sim_state.get("ticked_sim_days", 0))
    except (TypeError, ValueError):
        return {}
    elapsed_real = max(0.0, time.time() - epoch_real)
    sim_seconds = int(elapsed_real * multiplier) + (ticked_sim_days * 86400)
    sim_now = datetime.fromtimestamp(epoch_real + sim_seconds, tz=timezone.utc)
    return {
        "now": sim_now.isoformat(),
        "sim_day": sim_seconds // 86400,
        "multiplier": multiplier,
    }
