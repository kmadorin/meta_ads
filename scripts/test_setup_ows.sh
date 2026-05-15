#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP_DIR="$(mktemp -d)"
BIN_DIR="$TMP_DIR/bin"
STATE_DIR="$TMP_DIR/state"
ENV_FILE="$TMP_DIR/.env"
mkdir -p "$BIN_DIR" "$STATE_DIR"

cat >"$BIN_DIR/ows" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail

STATE_DIR="${OWS_STATE_DIR:?}"
mkdir -p "$STATE_DIR/wallets" "$STATE_DIR/policies" "$STATE_DIR/keys"

case "${1:-}" in
  wallet)
    shift
    case "${1:-}" in
      create)
        shift
        if [ "${1:-}" != "--name" ]; then
          exit 2
        fi
        name="$2"
        file="$STATE_DIR/wallets/$name"
        if [ ! -f "$file" ]; then
          if [ "$name" = "dtu-treasury" ]; then
            addr="9xQeWvG816bUx9EPfEZSh8P4iC5Q6jK7tN6tA9H7xR2k"
          else
            addr="7YWHX9Vq8z9r4VJfP2yLq4L4QhU95QmNdrD8WqQGm8r1"
          fi
          printf '%s\n' "$addr" >"$file"
        fi
        ;;
      list)
        find "$STATE_DIR/wallets" -mindepth 1 -maxdepth 1 -type f -exec basename {} \; | sort
        ;;
      info)
        shift
        json=0
        if [ "${1:-}" = "--json" ]; then
          json=1
          shift
        fi
        name="${1:-}"
        addr="$(cat "$STATE_DIR/wallets/$name")"
        if [ "$json" -eq 1 ]; then
          printf '{"wallet":{"name":"%s","solana_address":"%s"}}\n' "$name" "$addr"
        else
          printf 'Wallet: %s\nSolana address: %s\n' "$name" "$addr"
        fi
        ;;
      *)
        exit 2
        ;;
    esac
    ;;
  policy)
    shift
    case "${1:-}" in
      create|update)
        shift
        if [ "${1:-}" != "--file" ]; then
          exit 2
        fi
        file="$2"
        python - "$STATE_DIR/policies" "$file" <<'PY'
import json
import shutil
import sys
from pathlib import Path

policy_dir = Path(sys.argv[1])
src = Path(sys.argv[2])
policy_id = json.loads(src.read_text())["id"]
shutil.copyfile(src, policy_dir / policy_id)
PY
        ;;
      list)
        find "$STATE_DIR/policies" -mindepth 1 -maxdepth 1 -type f -exec basename {} \; | sort
        ;;
      *)
        exit 2
        ;;
    esac
    ;;
  key)
    shift
    case "${1:-}" in
      create)
        shift
        name=""
        while [ "$#" -gt 0 ]; do
          case "$1" in
            --name)
              name="$2"
              shift 2
              ;;
            --wallet|--policy|--expires-at)
              shift 2
              ;;
            *)
              exit 2
              ;;
          esac
        done
        [ -n "$name" ] || exit 2
        key="ows_key_${name}_stub"
        printf '%s\n' "$key" >"$STATE_DIR/keys/$name"
        printf 'created %s\n' "$key"
        ;;
      list)
        find "$STATE_DIR/keys" -mindepth 1 -maxdepth 1 -type f -exec basename {} \; | sort
        ;;
      *)
        exit 2
        ;;
    esac
    ;;
  *)
    exit 2
    ;;
esac
EOF

chmod +x "$BIN_DIR/ows"

PATH="$BIN_DIR:$PATH" \
OWS_STATE_DIR="$STATE_DIR" \
ENV_FILE="$ENV_FILE" \
bash "$ROOT/scripts/setup_ows.sh"

PATH="$BIN_DIR:$PATH" \
OWS_STATE_DIR="$STATE_DIR" \
ENV_FILE="$ENV_FILE" \
bash "$ROOT/scripts/setup_ows.sh"

PATH="$BIN_DIR:$PATH" OWS_STATE_DIR="$STATE_DIR" ows wallet list | grep -q '^creative-roulette$'
PATH="$BIN_DIR:$PATH" OWS_STATE_DIR="$STATE_DIR" ows wallet list | grep -q '^dtu-treasury$'
PATH="$BIN_DIR:$PATH" OWS_STATE_DIR="$STATE_DIR" ows policy list | grep -q '^spending-cap$'
PATH="$BIN_DIR:$PATH" OWS_STATE_DIR="$STATE_DIR" ows key list | grep -q '^claude-agent$'
grep -q '^DTU_TREASURY=9xQeWvG816bUx9EPfEZSh8P4iC5Q6jK7tN6tA9H7xR2k$' "$ENV_FILE"
grep -q '^OWS_KEY=ows_key_claude-agent_stub$' "$ENV_FILE"

python - "$ROOT" <<'PY'
import json
import sys
from pathlib import Path

root = Path(sys.argv[1])
policy_json = root / "policies" / "spending-cap.json"
policy_py = root / "policies" / "spending-cap.py"

assert policy_json.is_file()
assert policy_py.is_file()
data = json.loads(policy_json.read_text())
assert data["executable"] == str(policy_py.resolve())
script = policy_py.read_text()
assert "@@DTU_TREASURY@@" not in script
assert "9xQeWvG816bUx9EPfEZSh8P4iC5Q6jK7tN6tA9H7xR2k" in script
PY

echo "setup_ows smoke OK"
