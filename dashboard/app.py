from __future__ import annotations

import os
import sqlite3
import time
from pathlib import Path

import streamlit as st

from dtu import db as dtu_db

from dashboard.components import ad_card, decision_row, render_wallet_gauge, tx_row
from dashboard.db import (
    compute_sim_clock,
    fetch_ads,
    fetch_balance_cents,
    fetch_decision_log,
    fetch_latest_insights_map,
    fetch_sim_time,
    fetch_tx_log,
    open_ro,
)

ACCOUNT_ID = os.environ.get("CREATIVE_ROULETTE_ACCOUNT_ID", "act_X")
WALLET_CAP_CENTS = int(os.environ.get("CREATIVE_ROULETTE_WALLET_CAP_CENTS", "5000"))
REFRESH_MS = int(os.environ.get("CREATIVE_ROULETTE_REFRESH_MS", "500"))
DISABLE_AUTOREFRESH = os.environ.get("CREATIVE_ROULETTE_DISABLE_AUTOREFRESH") == "1"

st.set_page_config(page_title="Creative Roulette", layout="wide")


def _autorefresh() -> None:
    if DISABLE_AUTOREFRESH:
        return
    try:
        from streamlit_autorefresh import st_autorefresh
    except ImportError:
        time.sleep(REFRESH_MS / 1000)
        st.rerun()
        return
    st_autorefresh(interval=REFRESH_MS, key="dashboard_autorefresh")


def _waiting(message: str) -> None:
    st.title("Creative Roulette")
    st.markdown(f"**Waiting for database...** {message}")
    _autorefresh()


def main() -> None:
    st.title("Creative Roulette")
    db_path = Path(dtu_db.DB_PATH)
    if not db_path.exists():
        _waiting(f"No database at `{db_path}` yet.")
        return

    try:
        conn = open_ro()
    except sqlite3.OperationalError as exc:
        _waiting(str(exc))
        return

    try:
        ads = fetch_ads(conn, limit=10)
        insights_map = fetch_latest_insights_map(conn)
        balance_cents = fetch_balance_cents(conn, ACCOUNT_ID)
        tx_rows = fetch_tx_log(conn, limit=20)
        decision_rows = fetch_decision_log(conn, limit=10)
        sim_clock = compute_sim_clock(fetch_sim_time(conn))
    finally:
        conn.close()

    top_left, top_right = st.columns([1, 2])
    with top_left:
        st.markdown("### Sim clock")
        st.markdown(f"now: `{sim_clock.get('now', 'n/a')}`")
        st.markdown(f"sim day: **{sim_clock.get('sim_day', 'n/a')}**")
        st.markdown(f"multiplier: **{sim_clock.get('multiplier', 'n/a')}x**")
    with top_right:
        st.markdown("### Wallet")
        render_wallet_gauge(balance_cents, cap_cents=WALLET_CAP_CENTS)

    st.markdown("### Ads")
    ad_columns = st.columns(2)
    for index, row in enumerate(ads):
        with ad_columns[index % 2]:
            ad_card(row, insights_map.get(row["id"]))

    bottom_left, bottom_right = st.columns(2)
    with bottom_left:
        st.markdown("### TX feed")
        if tx_rows:
            for row in tx_rows:
                tx_row(row)
        else:
            st.markdown("No transactions yet.")
    with bottom_right:
        st.markdown("### Decision log")
        if decision_rows:
            for row in decision_rows:
                decision_row(row)
        else:
            st.markdown("No decisions yet.")

    _autorefresh()


main()
