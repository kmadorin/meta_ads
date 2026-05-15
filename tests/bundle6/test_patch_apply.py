from __future__ import annotations

from pathlib import Path

import pytest

from tests.bundle6.fixtures.api_before import SNIPPET


REPO_ROOT = Path(__file__).resolve().parents[2]
PATCH_FILE = REPO_ROOT / "meta_ads_mcp.patch"
FORK_API = REPO_ROOT / "meta_ads_mcp_fork" / "meta_ads_mcp" / "core" / "api.py"


def _apply_python_rewriter(src: str) -> str:
    out = src
    inject = (
        "import os\n\n"
        "# --- Creative Roulette DTU swap (Bundle 6) ---\n"
        'DTU_MODE = os.environ.get("META_TARGET") == "DTU"\n'
        'DTU_BASE_URL = os.environ.get("DTU_BASE_URL", "http://localhost:8000")\n'
        "# --- end DTU swap ---\n"
    )
    assert "import os\n" in out
    out = out.replace("import os\n", inject, 1)

    old_base = 'META_GRAPH_API_BASE = f"https://graph.facebook.com/{META_GRAPH_API_VERSION}"'
    new_base = (
        "META_GRAPH_API_BASE = (\n"
        "    DTU_BASE_URL if DTU_MODE\n"
        '    else f"https://graph.facebook.com/{META_GRAPH_API_VERSION}"\n'
        ")"
    )
    assert old_base in out
    out = out.replace(old_base, new_base)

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
    assert old_guard in out
    out = out.replace(old_guard, new_guard)

    assert "    if app_secret:" in out
    out = out.replace("    if app_secret:", "    if app_secret and not DTU_MODE:")
    return out


def test_patch_file_exists_and_is_non_empty():
    assert PATCH_FILE.read_text().strip()


def test_python_rewriter_produces_expected_dtu_artifacts():
    patched = _apply_python_rewriter(SNIPPET)

    assert 'DTU_MODE = os.environ.get("META_TARGET") == "DTU"' in patched
    assert 'DTU_BASE_URL = os.environ.get("DTU_BASE_URL", "http://localhost:8000")' in patched
    assert "DTU_BASE_URL if DTU_MODE" in patched
    assert 'access_token = os.environ.get("DTU_TOKEN", "dtu-dev")' in patched
    assert "if app_secret and not DTU_MODE:" in patched
    assert '"No access token provided"' in patched


def test_python_rewriter_is_idempotent():
    once = _apply_python_rewriter(SNIPPET)

    with pytest.raises(AssertionError):
        _apply_python_rewriter(once)


def test_patched_module_compiles():
    patched = _apply_python_rewriter(SNIPPET)
    compile(patched, "<patched_api.py>", "exec")


@pytest.mark.skipif(not FORK_API.exists(), reason="fork not installed; run scripts/install_mcp.sh")
def test_fork_api_py_has_dtu_artifacts():
    text = FORK_API.read_text()

    assert "# --- Creative Roulette DTU swap (Bundle 6) ---" in text
    assert 'DTU_MODE = os.environ.get("META_TARGET") == "DTU"' in text
    assert "DTU_BASE_URL if DTU_MODE" in text
    assert 'access_token = os.environ.get("DTU_TOKEN", "dtu-dev")' in text
    assert "if app_secret and not DTU_MODE:" in text
