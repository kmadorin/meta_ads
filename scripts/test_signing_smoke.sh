#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ENV_FILE="${ENV_FILE:-$ROOT/.env}"
POLICY_PY="${POLICY_PY:-$ROOT/policies/spending-cap.py}"
LEDGER="${HOME}/.ows/ledgers/creative-roulette.jsonl"
RANDOM_ADDR="7YWHX9Vq8z9r4VJfP2yLq4L4QhU95QmNdrD8WqQGm8r1"

require_command() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "ERROR: missing required command: $1" >&2
    exit 1
  fi
}

require_file() {
  if [ ! -f "$1" ]; then
    echo "ERROR: missing required file: $1" >&2
    exit 1
  fi
}

require_command ows
require_command python
require_file "$ENV_FILE"
require_file "$POLICY_PY"

set -a
. "$ENV_FILE"
set +a

: "${DTU_TREASURY:?DTU_TREASURY must be set in $ENV_FILE}"

ALLOW_RESPONSE="$(
  ows pay request "http://localhost:8000/act_smoke/topup" \
    --method POST \
    --body '{"amount_usdc":"1"}' \
    --wallet creative-roulette \
    --json
)"
printf '%s' "$ALLOW_RESPONSE" | grep -q '"new_balance_cents"'

before_count=0
if [ -f "$LEDGER" ]; then
  before_count="$(wc -l <"$LEDGER")"
fi

DENY_RESPONSE="$(
  python - "$POLICY_PY" "$RANDOM_ADDR" <<'PY'
import json
import subprocess
import sys

policy = sys.argv[1]
recipient = sys.argv[2]
ctx = {
    "chain_id": "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1",
    "wallet_id": "wallet-uuid",
    "api_key_id": "key-uuid",
    "transaction": {"to": recipient, "value": "1000000", "raw_hex": "deadbeef"},
    "timestamp": "2026-05-15T12:00:00Z",
}
proc = subprocess.run(
    [sys.executable, policy],
    input=json.dumps(ctx),
    text=True,
    capture_output=True,
    check=True,
)
print(proc.stdout.strip())
PY
)"
printf '%s' "$DENY_RESPONSE" | grep -q '"recipient not allowlisted"'

after_count=0
if [ -f "$LEDGER" ]; then
  after_count="$(wc -l <"$LEDGER")"
fi
[ "$before_count" = "$after_count" ]

echo "signing smoke OK"
