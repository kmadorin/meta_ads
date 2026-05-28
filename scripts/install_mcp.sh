#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FORK_DIR="${REPO_ROOT}/meta_ads_mcp_fork"
TARGET="${FORK_DIR}/meta_ads_mcp/core/api.py"
PATCH_FILE="${REPO_ROOT}/meta_ads_mcp.patch"
MARKER="# --- Creative Roulette DTU swap (Bundle 6) ---"
TOKEN_MARKER='access_token = os.environ.get("DTU_TOKEN", "dtu-dev")'
APP_SECRET_MARKER="if app_secret and not DTU_MODE:"
DECORATOR_MARKER="DTU_MODE: injected DTU_TOKEN into kwargs"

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

if grep -qF "${MARKER}" "${TARGET}" \
  && grep -qF "${TOKEN_MARKER}" "${TARGET}" \
  && grep -qF "${APP_SECRET_MARKER}" "${TARGET}" \
  && grep -qF "${DECORATOR_MARKER}" "${TARGET}"; then
  echo "[install_mcp] patch already applied (all DTU artifacts found), skipping"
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
if "# --- Creative Roulette DTU swap (Bundle 6) ---" not in src:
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
else:
    alt_guard = (
        "    # Validate access token before proceeding\n"
        "    if not access_token:\n"
        '        logger.error("API request attempted with blank access token")\n'
        "        return {\n"
        '            "error": {\n'
        '                "message": "Authentication Required",\n'
        '                "details": "A valid access token is required to access the Meta API",\n'
        '                "action_required": "Please authenticate first"\n'
        "            }\n"
        "        }\n"
    )
    alt_new_guard = (
        "    # Validate access token before proceeding\n"
        "    if not access_token:\n"
        "        if DTU_MODE:\n"
        '            access_token = os.environ.get("DTU_TOKEN", "dtu-dev")\n'
        "        else:\n"
        '            logger.error("API request attempted with blank access token")\n'
        "            return {\n"
        '                "error": {\n'
        '                    "message": "Authentication Required",\n'
        '                    "details": "A valid access token is required to access the Meta API",\n'
        '                    "action_required": "Please authenticate first"\n'
        "                }\n"
        "            }\n"
    )
    if alt_guard in src:
        src = src.replace(alt_guard, alt_new_guard)

if "    if app_secret and access_token:" in src:
    src = src.replace("    if app_secret and access_token:", "    if app_secret and not DTU_MODE:")
else:
    src = src.replace("    if app_secret:", "    if app_secret and not DTU_MODE:")

decorator_anchor = "            # Final validation - if we still don't have a valid token, return authentication required"
decorator_inject = (
    "            # DTU mode: inject configured token so agent doesn't need to pass it per-call\n"
    "            if ('access_token' not in kwargs or not kwargs['access_token']) and os.environ.get(\"META_TARGET\") == \"DTU\":\n"
    "                kwargs['access_token'] = os.environ.get(\"DTU_TOKEN\", \"dtu-dev\")\n"
    "                logger.debug(\"DTU_MODE: injected DTU_TOKEN into kwargs\")\n"
    "\n"
)
if "DTU_MODE: injected DTU_TOKEN into kwargs" not in src:
    assert decorator_anchor in src, "decorator anchor not found in fork api.py"
    src = src.replace(decorator_anchor, decorator_inject + decorator_anchor, 1)

assert 'access_token = os.environ.get("DTU_TOKEN", "dtu-dev")' in src
assert "if app_secret and not DTU_MODE:" in src
assert "DTU_MODE: injected DTU_TOKEN into kwargs" in src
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
