#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TIGHT_JSON_TEMPLATE="${REPO_ROOT}/policies/spending-cap-tight.json.template"
TIGHT_PY_TEMPLATE="${REPO_ROOT}/policies/spending-cap-tight.py.template"
TIGHT_JSON_LIVE="${REPO_ROOT}/policies/spending-cap-tight.json"
TIGHT_PY_LIVE="${REPO_ROOT}/policies/spending-cap-tight.py"
ENV_FILE="${ENV_FILE:-${REPO_ROOT}/.env}"

require_file() {
  if [ ! -f "$1" ]; then
    echo "ERROR: missing required file: $1" >&2
    exit 1
  fi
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

render_policy_py() {
  python - "$TIGHT_PY_TEMPLATE" "$TIGHT_PY_LIVE" "$1" <<'PY'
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

render_policy_json() {
  python - "$TIGHT_JSON_TEMPLATE" "$TIGHT_JSON_LIVE" "$TIGHT_PY_LIVE" <<'PY'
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

require_file "$TIGHT_JSON_TEMPLATE"
require_file "$TIGHT_PY_TEMPLATE"

DTU_TREASURY="${DTU_TREASURY:-$(read_env DTU_TREASURY)}"
if [ -z "$DTU_TREASURY" ]; then
  echo "ERROR: DTU_TREASURY is required" >&2
  exit 1
fi

render_policy_py "$DTU_TREASURY"
render_policy_json

ows policy delete --id spending-cap --confirm || true
ows policy create --file "$TIGHT_JSON_LIVE"

echo "policy tightened: cap=1 USDC/hour"
