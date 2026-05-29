from __future__ import annotations

import re
import sqlite3

import pytest

from dtu import db as db_module


@pytest.fixture
def tmp_db(tmp_path, monkeypatch):
    path = tmp_path / "dtu.sqlite"
    monkeypatch.setattr(db_module, "DB_PATH", str(path))
    db_module.init_db()
    yield str(path)


def test_init_db_creates_all_tables(tmp_db):
    conn = sqlite3.connect(tmp_db)
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    ).fetchall()
    names = {row[0] for row in rows}
    expected = {
        "campaigns",
        "adsets",
        "adcreatives",
        "ads",
        "insights_snapshots",
        "account_balance",
        "tx_log",
        "decision_log",
        "sim_state",
    }
    assert expected.issubset(names)


def test_init_db_enables_wal(tmp_db):
    conn = sqlite3.connect(tmp_db)
    mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
    assert mode.lower() == "wal"


def test_snowflake_is_15_digit_string():
    snowflake_id = db_module.snowflake()
    assert isinstance(snowflake_id, str)
    assert re.fullmatch(r"\d{15}", snowflake_id), snowflake_id


def test_snowflake_monotonic_unique():
    values = [db_module.snowflake() for _ in range(50)]
    assert len(set(values)) == 50
    assert values == sorted(values)


def test_db_context_manager_yields_connection(tmp_db):
    with db_module.db() as conn:
        assert conn.execute("SELECT 1").fetchone()[0] == 1


def test_get_conn_yields_connection(tmp_db):
    gen = db_module.get_conn()
    conn = next(gen)
    try:
        assert conn.execute("SELECT 1").fetchone()[0] == 1
    finally:
        with pytest.raises(StopIteration):
            next(gen)


def test_iso_now_uses_python_isoformat():
    value = db_module.iso_now()
    assert value.endswith("+00:00")
    assert "T" in value


def test_insights_snapshots_has_hook_and_hold_columns() -> None:
    from dtu.db import db

    with db() as conn:
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(insights_snapshots)").fetchall()}

    assert "hook_rate" in cols
    assert "hold_rate" in cols


def test_ads_has_destiny_column_and_init_is_idempotent() -> None:
    from dtu.db import db, init_db

    with db() as conn:
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(ads)").fetchall()}
    assert "destiny" in cols

    # init_db must be safe to call again on a DB that already has the column.
    init_db()
    init_db()
    with db() as conn:
        cols2 = [row["name"] for row in conn.execute("PRAGMA table_info(ads)").fetchall()]
    assert cols2.count("destiny") == 1
