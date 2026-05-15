from __future__ import annotations

import json
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SEED_PATH = REPO_ROOT / "seed" / "seed_ads.json"
IMAGES_DIR = REPO_ROOT / "seed" / "images"

HOOK_CATEGORIES = {
    "FOMO",
    "social-proof",
    "save-time",
    "premium",
    "transformation",
    "problem-aware",
    "problem-unaware",
}
VISUAL_STYLES = {
    "flat-lay",
    "lifestyle",
    "before-after",
    "UGC-style",
    "animation",
}
REQUIRED_KEYS = {
    "id",
    "page_name",
    "body_text",
    "hook_category",
    "visual_style",
    "image_path",
    "approx_ctr",
    "approx_roas",
    "source_url",
}
PLACEHOLDER_PAGE_NAME = "PLACEHOLDER - replace at event"


@pytest.fixture(scope="module")
def seed() -> list[dict[str, object]]:
    return json.loads(SEED_PATH.read_text())


def test_seed_is_list_of_30(seed: list[dict[str, object]]) -> None:
    assert isinstance(seed, list)
    assert len(seed) == 30, f"expected 30 entries, got {len(seed)}"


def test_every_entry_has_required_keys(seed: list[dict[str, object]]) -> None:
    for entry in seed:
        missing = REQUIRED_KEYS - set(entry.keys())
        assert not missing, f"entry {entry.get('id')} missing keys: {missing}"


def test_hook_and_visual_enums(seed: list[dict[str, object]]) -> None:
    for entry in seed:
        assert entry["hook_category"] in HOOK_CATEGORIES, entry["id"]
        assert entry["visual_style"] in VISUAL_STYLES, entry["id"]


def test_ids_unique_and_sequential(seed: list[dict[str, object]]) -> None:
    ids = [entry["id"] for entry in seed]
    expected_ids = [f"seed_{index:03d}" for index in range(1, 31)]
    assert ids == expected_ids
    assert len(set(ids)) == 30


def test_image_paths_are_seed_slots(seed: list[dict[str, object]]) -> None:
    for index, entry in enumerate(seed, start=1):
        assert entry["image_path"] == f"seed/images/seed_{index:03d}.jpg"


def test_numeric_bounds(seed: list[dict[str, object]]) -> None:
    for entry in seed:
        assert 0.1 <= entry["approx_ctr"] <= 10.0, entry["id"]
        assert 0.1 <= entry["approx_roas"] <= 10.0, entry["id"]


def test_worked_entries_and_placeholders_partition(seed: list[dict[str, object]]) -> None:
    worked_entries = seed[:5]
    placeholder_entries = seed[5:]

    assert len(worked_entries) == 5
    assert len(placeholder_entries) == 25

    for entry in worked_entries:
        assert entry["page_name"] != PLACEHOLDER_PAGE_NAME, entry["id"]
        assert entry["body_text"] != "", entry["id"]

    for entry in placeholder_entries:
        assert entry["page_name"] == PLACEHOLDER_PAGE_NAME, entry["id"]
        assert "PLACEHOLDER_" in str(entry["source_url"]), entry["id"]


def test_seed_images_directory_is_tracked() -> None:
    assert IMAGES_DIR.is_dir()
    assert (IMAGES_DIR / ".gitkeep").is_file()
