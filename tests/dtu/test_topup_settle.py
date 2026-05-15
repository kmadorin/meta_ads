from __future__ import annotations

from dtu.db import db, init_db
from dtu.routes.topup import settle_topup


def test_settle_topup_increments_balance_and_logs(tmp_path, monkeypatch):
    monkeypatch.setenv("DTU_DB_PATH", str(tmp_path / "dtu.sqlite"))
    monkeypatch.setattr("dtu.db.DB_PATH", str(tmp_path / "dtu.sqlite"))

    init_db()

    new_balance, log_id = settle_topup(account_id="X", amount_cents=2500, tx_signature="5j7sFakeSig")
    assert new_balance == 2500
    assert isinstance(log_id, int)

    new_balance, _ = settle_topup(account_id="X", amount_cents=1000, tx_signature="6k8tFakeSig")
    assert new_balance == 3500

    with db() as conn:
        balance = conn.execute(
            "SELECT balance_cents FROM account_balance WHERE account_id = ?",
            ("act_X",),
        ).fetchone()
        rows = conn.execute(
            "SELECT kind, amount_usdc_cents, tx_signature, note FROM tx_log ORDER BY id"
        ).fetchall()

    assert balance is not None
    assert balance["balance_cents"] == 3500
    assert len(rows) == 2
    assert rows[0]["kind"] == "topup"
    assert rows[0]["amount_usdc_cents"] == 2500
    assert rows[0]["tx_signature"] == "5j7sFakeSig"
