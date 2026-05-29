from __future__ import annotations

from agent_sdk.deps import Deps


def test_deps_has_all_seams():
    required = {
        "list_products", "list_orders", "revenue_summary",
        "create_ad_full", "update_ad", "get_insights", "get_sim_time",
        "destiny_schedule", "generate_creative", "pay_curl", "pay_send",
        "wallet_balance",
    }
    assert required.issubset(set(Deps.__annotations__))
