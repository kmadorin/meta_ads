from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

from dashboard.components import (
    ad_card_html,
    decision_row_html,
    lifecycle_badge_html,
    tx_row_html,
    wallet_color,
)


def test_lifecycle_badge_colors() -> None:
    assert "#10b981" in lifecycle_badge_html("STEADY")
    assert "#f59e0b" in lifecycle_badge_html("LEARNING")
    assert "#ef4444" in lifecycle_badge_html("REJECTED")
    assert "#6b7280" in lifecycle_badge_html("PENDING_REVIEW")
    assert "#ef4444" in lifecycle_badge_html("KILLED")
    assert "#f59e0b" in lifecycle_badge_html("FATIGUING")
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
    assert "00a1" in html
    assert "transformation" in html
    assert "STEADY" in html
    assert "2.34" in html
    assert "3.21" in html
    assert "$15.00" in html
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
    assert "n/a" in html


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
    assert "5j7sABCD" in html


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
    assert wallet_color(3000) == "#10b981"
    assert wallet_color(2500) == "#f59e0b"
    assert wallet_color(1500) == "#f59e0b"
    assert wallet_color(900) == "#ef4444"
    assert wallet_color(0) == "#ef4444"


def test_ad_card_renders_via_apptest(tmp_path: Path) -> None:
    script = tmp_path / "page.py"
    script.write_text(
        "from dashboard.components import ad_card\n"
        "ad_card(\n"
        "    {'id': '1202000000000a1', 'hook_category': 'FOMO', 'lifecycle_state': 'STEADY', 'daily_budget': 1500, 'fingerprint': 'fp_xyz'},\n"
        "    {'ctr': 1.23, 'purchase_roas': 2.5},\n"
        ")\n"
    )
    app = AppTest.from_file(str(script))
    app.run(timeout=5)
    assert not app.exception
    blob = "\n".join(markdown.value for markdown in app.markdown)
    assert "00a1" in blob
    assert "FOMO" in blob
    assert "STEADY" in blob


def test_tx_row_and_decision_row_aliases_exist() -> None:
    from dashboard.components import ad_card, decision_row, tx_row

    assert callable(ad_card)
    assert callable(tx_row)
    assert callable(decision_row)
