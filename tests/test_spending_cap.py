from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
POLICY_TEMPLATE = ROOT / "policies" / "spending-cap.py.template"
POLICY_LIVE = ROOT / "policies" / "spending-cap.py"
ALLOWED_RECIPIENT = "9xQeWvG816bUx9EPfEZSh8P4iC5Q6jK7tN6tA9H7xR2k"
RANDOM_RECIPIENT = "7YWHX9Vq8z9r4VJfP2yLq4L4QhU95QmNdrD8WqQGm8r1"


def _ctx(
    recipient: str,
    value: str = "1000000",
    ts: str = "2026-05-15T12:00:00Z",
) -> dict:
    return {
        "chain_id": "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1",
        "wallet_id": "wallet-uuid",
        "api_key_id": "key-uuid",
        "transaction": {"to": recipient, "value": value, "raw_hex": "deadbeef"},
        "timestamp": ts,
    }


def _materialize_policy() -> Path:
    template = POLICY_TEMPLATE.read_text()
    rendered = (
        template.replace("@@DTU_TREASURY@@", ALLOWED_RECIPIENT)
        .replace("@@POLICY_ABS_PATH@@", str(POLICY_LIVE.resolve()))
    )
    POLICY_LIVE.write_text(rendered)
    return POLICY_LIVE


def _run(ctx: dict, home: Path) -> dict:
    policy = _materialize_policy()
    proc = subprocess.run(
        [sys.executable, str(policy)],
        input=json.dumps(ctx),
        text=True,
        capture_output=True,
        env={**os.environ, "HOME": str(home)},
        timeout=5,
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def test_allowlist_allow(tmp_path) -> None:
    out = _run(_ctx(ALLOWED_RECIPIENT), tmp_path)
    assert out == {"allow": True}

    ledger = tmp_path / ".ows" / "ledgers" / "creative-roulette.jsonl"
    assert ledger.exists()
    entry = json.loads(ledger.read_text().strip())
    assert entry["to"] == ALLOWED_RECIPIENT
    assert entry["value"] == "1000000"


def test_allowlist_deny(tmp_path) -> None:
    out = _run(_ctx(RANDOM_RECIPIENT), tmp_path)
    assert out["allow"] is False
    assert out["reason"] == "recipient not allowlisted"

    ledger = tmp_path / ".ows" / "ledgers" / "creative-roulette.jsonl"
    assert not ledger.exists()


def test_missing_recipient(tmp_path) -> None:
    ctx = _ctx(ALLOWED_RECIPIENT)
    ctx["transaction"].pop("to")

    out = _run(ctx, tmp_path)
    assert out["allow"] is False
    assert out["reason"] == "missing recipient"

    ledger = tmp_path / ".ows" / "ledgers" / "creative-roulette.jsonl"
    assert not ledger.exists()
