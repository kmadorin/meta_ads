from __future__ import annotations

import json
from pathlib import Path

from shopify_dtu import db as db_module


def test_init_db_creates_tables():
    with db_module.db() as conn:
        names = {
            r["name"]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
    assert {"products", "orders", "attribution_clicks", "webhooks"} <= names


def test_load_seed_populates_products():
    db_module.load_seed()
    with db_module.db() as conn:
        rows = conn.execute("SELECT sku, price_usdc FROM products").fetchall()
    skus = {r["sku"] for r in rows}
    assert "linden-honey-500g" in skus
    demo = next(r for r in rows if r["sku"] == "linden-honey-500g")
    assert demo["price_usdc"] == 3.0
    assert len(skus) >= 4


def test_seed_file_is_valid_json():
    p = Path(db_module.__file__).parent / "seed" / "apitherapy.json"
    data = json.loads(p.read_text())
    assert isinstance(data, list)
    assert all("sku" in item for item in data)
