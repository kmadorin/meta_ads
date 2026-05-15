#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
POLICY_JSON_TEMPLATE="$ROOT/policies/spending-cap.json.template"
POLICY_PY_TEMPLATE="$ROOT/policies/spending-cap.py.template"
POLICY_JSON_LIVE="$ROOT/policies/spending-cap.json"
POLICY_PY_LIVE="$ROOT/policies/spending-cap.py"
ENV_FILE="${ENV_FILE:-$ROOT/.env}"
ENV_EXAMPLE="$ROOT/.env.example"

require_file() {
  if [ ! -f "$1" ]; then
    echo "ERROR: missing required file: $1" >&2
    exit 1
  fi
}

ensure_env_file() {
  if [ -f "$ENV_FILE" ]; then
    return
  fi
  if [ -f "$ENV_EXAMPLE" ]; then
    cp "$ENV_EXAMPLE" "$ENV_FILE"
  else
    : >"$ENV_FILE"
  fi
}

upsert_env() {
  python - "$ENV_FILE" "$1" "$2" <<'PY'
import re
import sys
from pathlib import Path

path = Path(sys.argv[1])
key = sys.argv[2]
value = sys.argv[3]
text = path.read_text() if path.exists() else ""
pattern = re.compile(rf"^{re.escape(key)}=.*$", re.M)
line = f"{key}={value}"
if pattern.search(text):
    text = pattern.sub(line, text)
else:
    if text and not text.endswith("\n"):
        text += "\n"
    text += line + "\n"
path.write_text(text)
PY
}

read_env() {
  python - "$ENV_FILE" "$1" <<'PY'
import sys
from pathlib import Path

path = Path(sys.argv[1])
key = sys.argv[2]
if not path.exists():
    raise SystemExit(1)
for line in path.read_text().splitlines():
    if line.startswith(f"{key}="):
        print(line.split("=", 1)[1])
        raise SystemExit(0)
raise SystemExit(1)
PY
}

extract_base58_from_json() {
  python - "$1" <<'PY'
import json
import re
import sys

pattern = re.compile(r"[1-9A-HJ-NP-Za-km-z]{32,44}")
payload = json.loads(sys.argv[1])

def walk(value):
    if isinstance(value, dict):
        for nested in value.values():
            found = walk(nested)
            if found:
                return found
    elif isinstance(value, list):
        for nested in value:
            found = walk(nested)
            if found:
                return found
    elif isinstance(value, str) and pattern.fullmatch(value):
        return value
    return None

address = walk(payload)
if not address:
    raise SystemExit(1)
print(address)
PY
}

extract_base58_from_text() {
  python - "$1" <<'PY'
import re
import sys

pattern = re.compile(r"[1-9A-HJ-NP-Za-km-z]{32,44}")
match = pattern.search(sys.argv[1])
if not match:
    raise SystemExit(1)
print(match.group(0))
PY
}

extract_wallet_address_from_list() {
  python - "$1" "$2" <<'PY'
import re
import sys

text = sys.argv[1]
wallet_name = sys.argv[2]
pattern = re.compile(
    rf"Name:\s+{re.escape(wallet_name)}.*?solana:[^\n]*→\s+([1-9A-HJ-NP-Za-km-z]{{32,44}})",
    re.S,
)
match = pattern.search(text)
if not match:
    raise SystemExit(1)
print(match.group(1))
PY
}

extract_ows_key() {
  python - "$1" <<'PY'
import re
import sys

match = re.search(r"ows_key_[A-Za-z0-9_-]+", sys.argv[1])
if not match:
    raise SystemExit(1)
print(match.group(0))
PY
}

render_policy_json() {
  python - "$POLICY_JSON_TEMPLATE" "$POLICY_JSON_LIVE" "$POLICY_PY_LIVE" <<'PY'
import json
import sys
from pathlib import Path

template = Path(sys.argv[1])
target = Path(sys.argv[2])
policy_path = Path(sys.argv[3]).resolve()
data = json.loads(template.read_text())
data["executable"] = str(policy_path)
target.write_text(json.dumps(data, indent=2) + "\n")
PY
}

render_policy_py() {
  python - "$POLICY_PY_TEMPLATE" "$POLICY_PY_LIVE" "$1" <<'PY'
import sys
from pathlib import Path

template = Path(sys.argv[1])
target = Path(sys.argv[2])
treasury = sys.argv[3]
text = template.read_text()
text = text.replace("@@DTU_TREASURY@@", treasury)
text = text.replace("@@POLICY_ABS_PATH@@", str(target.resolve()))
target.write_text(text)
PY
}

lookup_treasury_address() {
  local wallet_info
  local wallet_list
  wallet_info="$(ows wallet info --json dtu-treasury 2>/dev/null || true)"
  if [ -n "$wallet_info" ]; then
    if extract_base58_from_json "$wallet_info"; then
      return 0
    fi
  fi

  wallet_list="$(ows wallet list 2>/dev/null || true)"
  if [ -n "$wallet_list" ]; then
    if extract_wallet_address_from_list "$wallet_list" "dtu-treasury"; then
      return 0
    fi
  fi

  wallet_info="$(ows wallet info dtu-treasury)"
  echo "WARN: falling back to text parsing for 'ows wallet info'; output format may be fragile" >&2
  extract_base58_from_text "$wallet_info"
}

require_file "$POLICY_JSON_TEMPLATE"
require_file "$POLICY_PY_TEMPLATE"

if ! command -v ows >/dev/null 2>&1; then
  echo "ERROR: ows CLI not found on PATH" >&2
  exit 1
fi

ensure_env_file

ows wallet create --name creative-roulette >/dev/null 2>&1 || true
ows wallet create --name dtu-treasury >/dev/null 2>&1 || true

DTU_TREASURY="$(lookup_treasury_address)"
if [ -z "$DTU_TREASURY" ]; then
  echo "ERROR: could not determine DTU treasury address" >&2
  exit 1
fi

render_policy_py "$DTU_TREASURY"
render_policy_json

upsert_env "DTU_TREASURY" "$DTU_TREASURY"

ows policy create --file "$POLICY_JSON_LIVE" >/dev/null 2>&1 || \
  ows policy update --file "$POLICY_JSON_LIVE" >/dev/null

if ows key list 2>/dev/null | grep -q '^claude-agent$'; then
  if OWS_KEY="$(read_env OWS_KEY 2>/dev/null)"; then
    :
  else
    echo "ERROR: claude-agent key already exists but OWS_KEY is missing from $ENV_FILE" >&2
    exit 1
  fi
else
  KEY_OUTPUT="$(
    ows key create \
      --name claude-agent \
      --wallet creative-roulette \
      --policy spending-cap \
      --expires-at 2026-05-16T08:00:00Z
  )"
  OWS_KEY="$(extract_ows_key "$KEY_OUTPUT")"
fi

upsert_env "OWS_KEY" "$OWS_KEY"

echo "setup_ows: DTU_TREASURY=$DTU_TREASURY OWS_KEY=$OWS_KEY"
