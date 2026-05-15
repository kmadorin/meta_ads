from __future__ import annotations

from typing import Any

import streamlit as st

_LIFECYCLE_COLORS: dict[str, str] = {
    "PENDING_REVIEW": "#6b7280",
    "ACTIVE": "#10b981",
    "LEARNING": "#f59e0b",
    "STEADY": "#10b981",
    "FATIGUING": "#f59e0b",
    "REJECTED": "#ef4444",
    "KILLED": "#ef4444",
}


def lifecycle_badge_html(state: str) -> str:
    color = _LIFECYCLE_COLORS.get(state, "#6b7280")
    return (
        f'<span style="background:{color};color:#ffffff;padding:2px 8px;'
        f'border-radius:999px;font-size:11px;font-weight:600;">{state}</span>'
    )


def _last4(value: str | None) -> str:
    if not value:
        return "----"
    return value[-4:]


def _money(cents: int | None) -> str:
    if cents is None:
        return "n/a"
    return f"${cents / 100:.2f}"


def _number(value: Any, digits: int = 2) -> str:
    if value is None:
        return "n/a"
    try:
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return "n/a"


def ad_card_html(row: dict[str, Any], insights: dict[str, Any] | None) -> str:
    hook_category = row.get("hook_category") or "n/a"
    lifecycle_state = row.get("lifecycle_state") or "n/a"
    fingerprint = row.get("fingerprint") or "n/a"
    fingerprint_short = fingerprint[:8] if fingerprint != "n/a" else fingerprint
    ctr = _number(insights.get("ctr") if insights else None)
    roas = _number(insights.get("purchase_roas") if insights else None)
    return (
        '<div style="border:1px solid #e5e7eb;border-radius:12px;padding:12px;'
        'background:#ffffff;margin-bottom:12px;">'
        f'<div style="display:flex;justify-content:space-between;gap:8px;align-items:center;">'
        f'<strong style="font-family:monospace;">...{_last4(row.get("id"))}</strong>'
        f"{lifecycle_badge_html(lifecycle_state)}"
        "</div>"
        f'<div style="margin-top:8px;font-size:13px;">hook: <b>{hook_category}</b></div>'
        f'<div style="font-size:13px;">CTR: <b>{ctr}</b> ROAS: <b>{roas}</b></div>'
        f'<div style="font-size:13px;">budget/day: <b>{_money(row.get("daily_budget"))}</b></div>'
        f'<div style="font-size:11px;color:#6b7280;font-family:monospace;">fp: {fingerprint_short}</div>'
        "</div>"
    )


def tx_row_html(row: dict[str, Any]) -> str:
    signature = (row.get("tx_signature") or "")[:8]
    return (
        '<div style="border-bottom:1px solid #f3f4f6;padding:6px 0;font-size:12px;">'
        f'<span style="font-family:monospace;color:#6b7280;">{row.get("created_at", "")}</span> '
        f'<b>{row.get("kind", "")}</b> {_money(row.get("amount_usdc_cents"))} '
        f'<span style="font-family:monospace;color:#9ca3af;">{signature}</span> '
        f'<span style="color:#6b7280;">{row.get("note") or ""}</span>'
        "</div>"
    )


def decision_row_html(row: dict[str, Any]) -> str:
    return (
        '<div style="border-bottom:1px solid #f3f4f6;padding:6px 0;font-size:12px;">'
        f'<span style="font-family:monospace;color:#6b7280;">{row.get("sim_time", "")}</span> '
        f'<b>{row.get("action", "")}</b> '
        f'<span style="font-family:monospace;">...{_last4(row.get("target_id"))}</span> '
        f'<span>{row.get("reasoning", "")}</span>'
        "</div>"
    )


def wallet_color(balance_cents: int) -> str:
    if balance_cents > 2500:
        return "#10b981"
    if balance_cents >= 1000:
        return "#f59e0b"
    return "#ef4444"


def render_ad_card(row: dict[str, Any], insights: dict[str, Any] | None) -> None:
    st.markdown(ad_card_html(row, insights), unsafe_allow_html=True)


def render_tx_row(row: dict[str, Any]) -> None:
    st.markdown(tx_row_html(row), unsafe_allow_html=True)


def render_decision_row(row: dict[str, Any]) -> None:
    st.markdown(decision_row_html(row), unsafe_allow_html=True)


def render_wallet_gauge(balance_cents: int, cap_cents: int = 5000) -> None:
    width_pct = max(0.0, min(100.0, balance_cents / cap_cents * 100 if cap_cents else 0.0))
    color = wallet_color(balance_cents)
    st.markdown(
        (
            '<div style="background:#f3f4f6;border-radius:999px;height:18px;width:100%;">'
            f'<div style="background:{color};width:{width_pct:.1f}%;height:18px;border-radius:999px;"></div>'
            "</div>"
            f'<div style="font-size:13px;margin-top:6px;">Wallet: <b>{_money(balance_cents)}</b> / {_money(cap_cents)}</div>'
        ),
        unsafe_allow_html=True,
    )


ad_card = render_ad_card
tx_row = render_tx_row
decision_row = render_decision_row
