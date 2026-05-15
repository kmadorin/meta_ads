#!/usr/bin/env bash
set -euo pipefail

python - <<'PY'
import json
from pathlib import Path

template = Path("policies/spending-cap.json.template")
assert template.is_file(), "missing policies/spending-cap.json.template"

data = json.loads(template.read_text())
assert data["id"] == "spending-cap"
assert data["action"] == "deny"
assert data["executable"] == "@@POLICY_ABS_PATH@@"
assert any(rule["type"] == "allowed_chains" for rule in data["rules"])
assert any(rule["type"] == "expires_at" for rule in data["rules"])
print("policy json template OK")
PY
