#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FORK_DIR="${REPO_ROOT}/meta_ads_mcp_fork"
TARGET="${FORK_DIR}/meta_ads_mcp/core/api.py"
PATCH_FILE="${REPO_ROOT}/meta_ads_mcp.patch"
MARKER="# --- Creative Roulette DTU swap (Bundle 6) ---"

if [ -d "${REPO_ROOT}/.venv/bin" ]; then
  PATH="${REPO_ROOT}/.venv/bin:${PATH}"
fi

if [ ! -d "${FORK_DIR}" ]; then
  echo "[install_mcp] cloning pipeboard-co/meta-ads-mcp into ${FORK_DIR}"
  git clone --depth 1 https://github.com/pipeboard-co/meta-ads-mcp.git "${FORK_DIR}"
else
  echo "[install_mcp] fork already present, skipping clone"
fi

if [ ! -f "${TARGET}" ]; then
  echo "[install_mcp] ERROR: ${TARGET} missing after clone" >&2
  exit 1
fi

if grep -qF "${MARKER}" "${TARGET}"; then
  echo "[install_mcp] patch already applied (marker found), skipping"
else
  echo "[install_mcp] applying patch"
  if ! (cd "${FORK_DIR}" && patch -p1 --forward --fuzz=3 < "${PATCH_FILE}"); then
    echo "[install_mcp] unified-diff patch failed, falling back to anchored Python rewriter"
    python3 - "${TARGET}" <<'PY'
import pathlib
import sys

p = pathlib.Path(sys.argv[1])
src = p.read_text()
inject = (
    "import os\n\n"
    "# --- Creative Roulette DTU swap (Bundle 6) ---\n"
    'DTU_MODE = os.environ.get("META_TARGET") == "DTU"\n'
    'DTU_BASE_URL = os.environ.get("DTU_BASE_URL", "http://localhost:8000")\n'
    "# --- end DTU swap ---\n"
)
assert "import os\n" in src
src = src.replace("import os\n", inject, 1)

old_base = 'META_GRAPH_API_BASE = f"https://graph.facebook.com/{META_GRAPH_API_VERSION}"'
new_base = (
    "META_GRAPH_API_BASE = (\n"
    "    DTU_BASE_URL if DTU_MODE\n"
    '    else f"https://graph.facebook.com/{META_GRAPH_API_VERSION}"\n'
    ")"
)
if old_base in src:
    src = src.replace(old_base, new_base)

old_guard = (
    "    if not access_token:\n"
    '        return {"error": {"message": "No access token provided", "code": 190}}'
)
new_guard = (
    "    if not access_token:\n"
    "        if DTU_MODE:\n"
    '            access_token = os.environ.get("DTU_TOKEN", "dtu-dev")\n'
    "        else:\n"
    '            return {"error": {"message": "No access token provided", "code": 190}}'
)
if old_guard in src:
    src = src.replace(old_guard, new_guard)

src = src.replace("    if app_secret:", "    if app_secret and not DTU_MODE:")
p.write_text(src)
print("[install_mcp] anchored rewrite complete")
PY
  fi
fi

echo "[install_mcp] pip install -e ${FORK_DIR}"
pip install -e "${FORK_DIR}"

echo "[install_mcp] verifying import"
python3 -c "import meta_ads_mcp; print('meta_ads_mcp', getattr(meta_ads_mcp, '__version__', 'unknown'))"

echo "[install_mcp] DONE"
