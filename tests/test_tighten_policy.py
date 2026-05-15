from __future__ import annotations

import ast
import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
TIGHT_PY_TEMPLATE = ROOT / "policies" / "spending-cap-tight.py.template"
TIGHT_JSON_TEMPLATE = ROOT / "policies" / "spending-cap-tight.json.template"
SCRIPT = ROOT / "scripts" / "tighten_policy.sh"


def test_tight_policy_python_template_uses_one_usdc_hourly_cap() -> None:
    module = ast.parse(TIGHT_PY_TEMPLATE.read_text(encoding="utf-8"))
    constants = {}
    for node in module.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            target = node.targets[0].id
            if target in {"CAP_PER_DAY", "CAP_PER_HOUR"}:
                constants[target] = ast.literal_eval(node.value)

    assert constants["CAP_PER_DAY"] == 50_000_000
    assert constants["CAP_PER_HOUR"] == 1_000_000
    assert "@@DTU_TREASURY@@" in TIGHT_PY_TEMPLATE.read_text(encoding="utf-8")


def test_tight_policy_json_template_matches_expected_contract() -> None:
    payload = json.loads(TIGHT_JSON_TEMPLATE.read_text(encoding="utf-8"))

    assert payload["id"] == "spending-cap-tight"
    assert payload["action"] == "deny"
    assert payload["executable"] == "@@POLICY_ABS_PATH@@"
    assert payload["rules"] == [
        {"type": "allowed_chains", "chain_ids": ["solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1"]},
        {"type": "expires_at", "timestamp": "2026-05-16T08:00:00Z"},
    ]


def test_tighten_policy_script_points_at_templates_and_ows_commands() -> None:
    subprocess.run(["bash", "-n", str(SCRIPT)], check=True)

    script = SCRIPT.read_text(encoding="utf-8")
    assert "spending-cap-tight.json.template" in script
    assert "spending-cap-tight.py.template" in script
    assert 'ows policy delete --id spending-cap --confirm || true' in script
    assert 'ows policy create --file "$TIGHT_JSON_LIVE"' in script
