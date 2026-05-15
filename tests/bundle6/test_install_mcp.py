from __future__ import annotations

from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INSTALL_SCRIPT = REPO_ROOT / "scripts" / "install_mcp.sh"
GITIGNORE = REPO_ROOT / ".gitignore"


def test_install_script_exists_and_references_patch_flow():
    text = INSTALL_SCRIPT.read_text()

    assert "meta_ads_mcp.patch" in text
    assert "patch -p1 --forward --fuzz=3" in text
    assert "Creative Roulette DTU swap (Bundle 6)" in text
    assert 'pip install -e "${FORK_DIR}"' in text


def test_gitignore_ignores_fork_dir():
    assert "meta_ads_mcp_fork/" in GITIGNORE.read_text().splitlines()
