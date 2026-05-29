from __future__ import annotations

import os

DTU_BASE_URL = os.environ.get("DTU_BASE_URL", "http://localhost:8000")
SHOPIFY_BASE_URL = os.environ.get("SHOPIFY_BASE_URL", "http://localhost:8002")
DASHBOARD_BASE_URL = os.environ.get("DASHBOARD_BASE_URL", "http://localhost:8501")
TIMELINE_URL = f"{DASHBOARD_BASE_URL}/api/timeline"
DECISION_URL = f"{DTU_BASE_URL}/decision"

PAY_ACCOUNT = os.environ.get("PAY_ACCOUNT", "shopify_owner")
OWNER_POCKET = os.environ.get("OWNER_POCKET_ACCOUNT", "owner-pocket")

AD_ACCOUNT_ID = os.environ.get("DTU_ACCOUNT_ID", "act_100000000000001")
N_VARIANTS = int(os.environ.get("AGENT_N_VARIANTS", "4"))
MAX_SIM_DAYS = int(os.environ.get("AGENT_MAX_SIM_DAYS", "5"))
MIN_WALLET_USDC = float(os.environ.get("AGENT_MIN_WALLET_USDC", "1.0"))
