from __future__ import annotations

from pathlib import Path

import pytest

SKILLS = Path("creative_crew/skills")

REQUIRED = {
    "ads-strategist.md": ["# Skill: Ads Strategist", "curiosity gap", "Persona × value-driver", "AB the opener", "first 3–5 seconds"],
    "ads-creator.md": ["# Skill: Ads Creator", "natural lighting", "UGC", "first 2 seconds", "Composition", "inference_proxy"],
    "ads-editor.md": ["# Skill: Ads Editor", "12-point checklist", "hook-rate", "hold-rate", "ROAS", "FTC disclaimer", "Pride gut-check"],
}


@pytest.mark.parametrize("name,fragments", REQUIRED.items())
def test_skill_file_exists_with_sections(name, fragments):
    path = SKILLS / name
    assert path.exists(), f"missing skill file: {path}"
    text = path.read_text(encoding="utf-8")
    for frag in fragments:
        assert frag in text, f"{name} missing fragment: {frag!r}"
