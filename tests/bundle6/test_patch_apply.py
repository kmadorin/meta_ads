from __future__ import annotations

from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
PATCH_FILE = REPO_ROOT / "meta_ads_mcp.patch"


def test_patch_file_exists_and_is_non_empty():
    assert PATCH_FILE.read_text().strip()
