from __future__ import annotations

import json
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

DB_PATH = os.environ.get("SHOPIFY_DB_PATH", "shopify_dtu/shopify.sqlite")

SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    sku TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    variant TEXT NOT NULL,
    price_rsd REAL NOT NULL,
    price_usdc REAL NOT NULL,
    image_url TEXT NOT NULL,
    category TEXT NOT NULL,
    description TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY,
    sku TEXT NOT NULL,
    amount_usdc REAL NOT NULL,
    tx_sig TEXT,
    reference_pubkey TEXT,
    click_id TEXT,
    ad_id TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS attribution_clicks (
    click_id TEXT PRIMARY KEY,
    ad_id TEXT NOT NULL,
    sku TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS webhooks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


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


def init_db() -> None:
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    with db() as conn:
        conn.executescript(SCHEMA)


def load_seed() -> None:
    seed_path = Path(__file__).parent / "seed" / "apitherapy.json"
    products = json.loads(seed_path.read_text())
    with db() as conn:
        for p in products:
            conn.execute(
                "INSERT OR REPLACE INTO products"
                "(sku, title, variant, price_rsd, price_usdc, image_url, category, description)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    p["sku"], p["title"], p["variant"], float(p["price_rsd"]),
                    float(p["price_usdc"]), p["image_url"], p["category"], p["description"],
                ),
            )


def iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def order_id() -> str:
    # Random suffix guards against time_ns() collisions when the sim trickle and
    # a checkout (or two rapid checkouts) land in the same nanosecond bucket —
    # a duplicate PRIMARY KEY would otherwise raise IntegrityError on INSERT.
    return f"ord_{int(time.time_ns())}_{secrets.token_hex(3)}"
