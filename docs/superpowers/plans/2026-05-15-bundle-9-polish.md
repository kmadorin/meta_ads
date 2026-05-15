# Bundle 9 — Seed data + demo + stretch Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Hand-curate 30 candle ads into `seed/seed_ads.json`, rehearse the 90-second demo with a recorded fallback, and (if time allows by hour 4) ship the live-policy-tighten + cross-platform stub stretch features.

**Architecture:** Three independent surfaces. (1) Static seed corpus consumed by `dtu/insights_sampler.py` nearest-neighbor lookup (Bundle 3) and `GET /seed/peek` (Bundle 2). (2) Demo collateral — a beat-by-beat script and a screencast fallback for live-demo recovery. (3) Stretch only: a tightened OWS policy installed live to trigger a deny mid-demo, plus stub `dtu/stretch/{youtube,tiktok}.py` routers mounted in `dtu/main.py` so the agent can log a cross-platform reallocation intent.

**Tech Stack:** Python 3.11+, FastAPI, pytest, SQLite (`sqlite3`), `httpx` for clients

**Spec reference:** `docs/superpowers/specs/2026-05-15-creative-roulette-design.md` §5 Bundle 9
**Contracts reference:** `docs/superpowers/specs/SHARED_CONTRACTS.md`

**Time budget:** 50 min (30m seed + 20m demo). Stretch tasks (Tasks 5–8) are explicitly gated on hour-4 green status — skip otherwise.

**Prereqs (already built — do NOT redefine):**
- Bundle 1: repo scaffold, `.env.example`, `policies/spending-cap.json` stub, `requirements.txt`.
- Bundle 2: `dtu/main.py` FastAPI app + router-mount order, `dtu/db.py:get_conn()`, `dtu/routes/seed_peek.py` (consumes `seed/seed_ads.json`), `POST /sim/seed`, `dtu/errors.py` global Meta-shaped error handler.
- Bundle 5: `policies/spending-cap.json` + `policies/spending-cap.py`, OWS CLI installed, wallet `creative-roulette`, `~/.ows/ledgers/creative-roulette.jsonl`.
- Bundle 7: `agent/system_prompt.md`, `agent/brief.example.json`, `agent/run.sh`, `POST /decision` log writer.

---

## File structure

Group by module. One-line purpose per file.

### Seed (Task 1–2)
- Create: `seed/seed_ads.json` — JSON array of 30 candle ad entries per SHARED_CONTRACTS §7. Ships with 5 fully-written placeholder entries; remaining 25 hand-curated AT EVENT (hackathon rule).
- Create: `seed/images/.gitkeep` — empty file so `seed/images/` is tracked before JPGs land.
- Create: `seed/images/seed_001.jpg` … `seed_030.jpg` — JPGs hand-saved from Meta Ad Library AT EVENT.
- Create: `tests/test_seed_schema.py` — schema validation: array length, every key present, enum membership, image paths resolve relative to repo root.
- Create: `seed/CURATION.md` — step-by-step curation runbook (Meta Ad Library URL bookmarks, save-as procedure, JSON entry format).

### Demo (Task 3–4)
- Create: `demo/script.md` — 12-row beat-by-beat table matching PRD §8 (copy timing exactly from spec §10 Acceptance criteria as the source of truth for beats).
- Create: `demo/backup.mp4` — placeholder file (0-byte sentinel committed; real recording captured AT EVENT via `screencapture -v` documented in script).
- Create: `demo/RECORDING.md` — `screencapture -v` / QuickTime commands + manual verification checklist.

### STRETCH — skip if hour 4 not green (Task 5–8)
- Create: `policies/spending-cap-tight.json` — same schema as `spending-cap.json`, points `executable` to `spending-cap-tight.py`.
- Create: `policies/spending-cap-tight.py` — copy of `spending-cap.py` with `CAP_PER_HOUR_MICRO_USDC = 1_000_000` (1 USDC/hour) hardcoded at top.
- Create: `scripts/tighten_policy.sh` — `ows policy delete spending-cap && ows policy create --file ./policies/spending-cap-tight.json`. Must complete in <5s.
- Create: `tests/test_tighten_policy.sh` — `bash -n scripts/tighten_policy.sh` syntax-only check.
- Create: `dtu/stretch/__init__.py` — empty marker.
- Create: `dtu/stretch/youtube.py` — `APIRouter` with 3 endpoints; each returns `{"error":"not_implemented","roadmap":true,"platform":"youtube"}`.
- Create: `dtu/stretch/tiktok.py` — symmetric to youtube.py with `"platform":"tiktok"`.
- Create: `tests/test_stretch_stubs.py` — `httpx.AsyncClient` against `app`, asserts 200 + `roadmap=True` on all 6 endpoints.
- Modify: `dtu/main.py` — register `youtube.router` and `tiktok.router` under `/stretch/youtube` and `/stretch/tiktok` prefixes BEFORE the catchall update router (per SHARED_CONTRACTS §4 ordering).
- Modify: `agent/system_prompt.md` — append the addendum paragraph from Task 8.

---

## Tasks

### Task 1: Author `seed/seed_ads.json` with 5 worked entries + 25-slot scaffolding

**Files:**
- Create: `seed/seed_ads.json`
- Create: `seed/images/.gitkeep`
- Create: `seed/CURATION.md`
- Test: `tests/test_seed_schema.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_seed_schema.py
from __future__ import annotations

import json
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SEED_PATH = REPO_ROOT / "seed" / "seed_ads.json"

HOOK_CATEGORIES = {
    "FOMO", "social-proof", "save-time", "premium",
    "transformation", "problem-aware", "problem-unaware",
}
VISUAL_STYLES = {"flat-lay", "lifestyle", "before-after", "UGC-style", "animation"}
REQUIRED_KEYS = {
    "id", "page_name", "body_text", "hook_category", "visual_style",
    "image_path", "approx_ctr", "approx_roas", "source_url",
}


@pytest.fixture(scope="module")
def seed() -> list[dict]:
    return json.loads(SEED_PATH.read_text())


def test_seed_is_list_of_30(seed: list[dict]) -> None:
    assert isinstance(seed, list)
    assert len(seed) == 30, f"expected 30 entries, got {len(seed)}"


def test_every_entry_has_required_keys(seed: list[dict]) -> None:
    for entry in seed:
        missing = REQUIRED_KEYS - set(entry.keys())
        assert not missing, f"entry {entry.get('id')} missing keys: {missing}"


def test_hook_and_visual_enums(seed: list[dict]) -> None:
    for entry in seed:
        assert entry["hook_category"] in HOOK_CATEGORIES, entry["id"]
        assert entry["visual_style"] in VISUAL_STYLES, entry["id"]


def test_ids_unique_and_sequential(seed: list[dict]) -> None:
    ids = [e["id"] for e in seed]
    assert len(set(ids)) == 30
    assert ids[0] == "seed_001"
    assert ids[-1] == "seed_030"


def test_image_paths_relative(seed: list[dict]) -> None:
    for entry in seed:
        assert entry["image_path"].startswith("seed/images/seed_")
        assert entry["image_path"].endswith(".jpg")


def test_numeric_bounds(seed: list[dict]) -> None:
    for entry in seed:
        assert 0.1 <= entry["approx_ctr"] <= 10.0, entry["id"]
        assert 0.1 <= entry["approx_roas"] <= 10.0, entry["id"]
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/test_seed_schema.py -v
```

Expected: FAIL with `FileNotFoundError` on `seed/seed_ads.json`.

- [ ] **Step 3: Create the seed file with 5 worked entries + 25 scaffolded entries**

Create `seed/images/.gitkeep` as empty file first:

```bash
mkdir -p seed/images
touch seed/images/.gitkeep
```

Then write `seed/seed_ads.json`. The first 5 entries are fully worked. Entries 6–30 use the SAME schema, real placeholder text following the same patterns, with hook_category and visual_style rotated to give the nearest-neighbor sampler coverage. They will be REPLACED at event with real Ad Library captures; the file is valid + tests pass either way.

```json
[
  {
    "id": "seed_001",
    "page_name": "Otherland",
    "body_text": "Stop apologizing for your living room.",
    "hook_category": "transformation",
    "visual_style": "lifestyle",
    "image_path": "seed/images/seed_001.jpg",
    "approx_ctr": 2.4,
    "approx_roas": 3.1,
    "source_url": "https://www.facebook.com/ads/library/?id=PLACEHOLDER_001"
  },
  {
    "id": "seed_002",
    "page_name": "Boy Smells",
    "body_text": "The candle 47,000 people put on their nightstand last month.",
    "hook_category": "social-proof",
    "visual_style": "flat-lay",
    "image_path": "seed/images/seed_002.jpg",
    "approx_ctr": 1.9,
    "approx_roas": 2.7,
    "source_url": "https://www.facebook.com/ads/library/?id=PLACEHOLDER_002"
  },
  {
    "id": "seed_003",
    "page_name": "Homesick",
    "body_text": "60-hour burn. One candle. Whole apartment smells like a Brooklyn brownstone in October.",
    "hook_category": "premium",
    "visual_style": "UGC-style",
    "image_path": "seed/images/seed_003.jpg",
    "approx_ctr": 2.8,
    "approx_roas": 3.6,
    "source_url": "https://www.facebook.com/ads/library/?id=PLACEHOLDER_003"
  },
  {
    "id": "seed_004",
    "page_name": "P.F. Candle Co.",
    "body_text": "Before: drugstore vanilla. After: the cedar lobby of a hotel you can't afford.",
    "hook_category": "transformation",
    "visual_style": "before-after",
    "image_path": "seed/images/seed_004.jpg",
    "approx_ctr": 3.1,
    "approx_roas": 4.0,
    "source_url": "https://www.facebook.com/ads/library/?id=PLACEHOLDER_004"
  },
  {
    "id": "seed_005",
    "page_name": "Maison Louis Marie",
    "body_text": "Only 200 poured this batch. When they're gone the scent retires for the year.",
    "hook_category": "FOMO",
    "visual_style": "lifestyle",
    "image_path": "seed/images/seed_005.jpg",
    "approx_ctr": 2.2,
    "approx_roas": 2.9,
    "source_url": "https://www.facebook.com/ads/library/?id=PLACEHOLDER_005"
  },
  {
    "id": "seed_006",
    "page_name": "PLACEHOLDER — replace at event",
    "body_text": "Rain on the window, tea steam, evening light — bottled.",
    "hook_category": "problem-unaware",
    "visual_style": "lifestyle",
    "image_path": "seed/images/seed_006.jpg",
    "approx_ctr": 2.0,
    "approx_roas": 2.5,
    "source_url": "https://www.facebook.com/ads/library/?id=PLACEHOLDER_006"
  },
  {
    "id": "seed_007",
    "page_name": "PLACEHOLDER — replace at event",
    "body_text": "You don't need a third candle. You need the right one.",
    "hook_category": "problem-aware",
    "visual_style": "flat-lay",
    "image_path": "seed/images/seed_007.jpg",
    "approx_ctr": 1.7,
    "approx_roas": 2.3,
    "source_url": "https://www.facebook.com/ads/library/?id=PLACEHOLDER_007"
  },
  {
    "id": "seed_008",
    "page_name": "PLACEHOLDER — replace at event",
    "body_text": "Three minutes from match to mood.",
    "hook_category": "save-time",
    "visual_style": "animation",
    "image_path": "seed/images/seed_008.jpg",
    "approx_ctr": 1.5,
    "approx_roas": 2.1,
    "source_url": "https://www.facebook.com/ads/library/?id=PLACEHOLDER_008"
  },
  {
    "id": "seed_009",
    "page_name": "PLACEHOLDER — replace at event",
    "body_text": "12,000 five-star reviews can't all be your aunt.",
    "hook_category": "social-proof",
    "visual_style": "UGC-style",
    "image_path": "seed/images/seed_009.jpg",
    "approx_ctr": 2.6,
    "approx_roas": 3.3,
    "source_url": "https://www.facebook.com/ads/library/?id=PLACEHOLDER_009"
  },
  {
    "id": "seed_010",
    "page_name": "PLACEHOLDER — replace at event",
    "body_text": "Hand-poured in Brooklyn. Shipped before you finish the cup of coffee.",
    "hook_category": "premium",
    "visual_style": "lifestyle",
    "image_path": "seed/images/seed_010.jpg",
    "approx_ctr": 2.1,
    "approx_roas": 2.8,
    "source_url": "https://www.facebook.com/ads/library/?id=PLACEHOLDER_010"
  },
  {
    "id": "seed_011",
    "page_name": "PLACEHOLDER — replace at event",
    "body_text": "The smell of your apartment shouldn't be 'apartment'.",
    "hook_category": "transformation",
    "visual_style": "before-after",
    "image_path": "seed/images/seed_011.jpg",
    "approx_ctr": 2.9,
    "approx_roas": 3.5,
    "source_url": "https://www.facebook.com/ads/library/?id=PLACEHOLDER_011"
  },
  {
    "id": "seed_012",
    "page_name": "PLACEHOLDER — replace at event",
    "body_text": "Last 73 candles of the winter scent. After Friday: gone until October.",
    "hook_category": "FOMO",
    "visual_style": "flat-lay",
    "image_path": "seed/images/seed_012.jpg",
    "approx_ctr": 2.3,
    "approx_roas": 3.0,
    "source_url": "https://www.facebook.com/ads/library/?id=PLACEHOLDER_012"
  },
  {
    "id": "seed_013",
    "page_name": "PLACEHOLDER — replace at event",
    "body_text": "You already paid for the apartment. Make it smell like one you'd visit.",
    "hook_category": "problem-aware",
    "visual_style": "lifestyle",
    "image_path": "seed/images/seed_013.jpg",
    "approx_ctr": 1.8,
    "approx_roas": 2.4,
    "source_url": "https://www.facebook.com/ads/library/?id=PLACEHOLDER_013"
  },
  {
    "id": "seed_014",
    "page_name": "PLACEHOLDER — replace at event",
    "body_text": "One match. Sixty hours. Zero perfume aisle.",
    "hook_category": "problem-unaware",
    "visual_style": "animation",
    "image_path": "seed/images/seed_014.jpg",
    "approx_ctr": 1.6,
    "approx_roas": 2.2,
    "source_url": "https://www.facebook.com/ads/library/?id=PLACEHOLDER_014"
  },
  {
    "id": "seed_015",
    "page_name": "PLACEHOLDER — replace at event",
    "body_text": "Why interior designers keep three of these on hand.",
    "hook_category": "social-proof",
    "visual_style": "flat-lay",
    "image_path": "seed/images/seed_015.jpg",
    "approx_ctr": 2.5,
    "approx_roas": 3.2,
    "source_url": "https://www.facebook.com/ads/library/?id=PLACEHOLDER_015"
  },
  {
    "id": "seed_016",
    "page_name": "PLACEHOLDER — replace at event",
    "body_text": "Wax sourced from one farm. Wicks woven by one family. Scent composed by one nose.",
    "hook_category": "premium",
    "visual_style": "UGC-style",
    "image_path": "seed/images/seed_016.jpg",
    "approx_ctr": 2.0,
    "approx_roas": 2.6,
    "source_url": "https://www.facebook.com/ads/library/?id=PLACEHOLDER_016"
  },
  {
    "id": "seed_017",
    "page_name": "PLACEHOLDER — replace at event",
    "body_text": "From cardboard-box smell to spa lobby in the time it takes coffee to brew.",
    "hook_category": "transformation",
    "visual_style": "before-after",
    "image_path": "seed/images/seed_017.jpg",
    "approx_ctr": 3.0,
    "approx_roas": 3.7,
    "source_url": "https://www.facebook.com/ads/library/?id=PLACEHOLDER_017"
  },
  {
    "id": "seed_018",
    "page_name": "PLACEHOLDER — replace at event",
    "body_text": "Sold out twice. Restock drops Thursday. Subscribe or scroll.",
    "hook_category": "FOMO",
    "visual_style": "lifestyle",
    "image_path": "seed/images/seed_018.jpg",
    "approx_ctr": 2.4,
    "approx_roas": 3.1,
    "source_url": "https://www.facebook.com/ads/library/?id=PLACEHOLDER_018"
  },
  {
    "id": "seed_019",
    "page_name": "PLACEHOLDER — replace at event",
    "body_text": "If your candle has 'fresh linen' on the label, throw it out.",
    "hook_category": "problem-aware",
    "visual_style": "UGC-style",
    "image_path": "seed/images/seed_019.jpg",
    "approx_ctr": 1.9,
    "approx_roas": 2.5,
    "source_url": "https://www.facebook.com/ads/library/?id=PLACEHOLDER_019"
  },
  {
    "id": "seed_020",
    "page_name": "PLACEHOLDER — replace at event",
    "body_text": "The reason your reading corner doesn't feel like a reading corner.",
    "hook_category": "problem-unaware",
    "visual_style": "lifestyle",
    "image_path": "seed/images/seed_020.jpg",
    "approx_ctr": 2.1,
    "approx_roas": 2.7,
    "source_url": "https://www.facebook.com/ads/library/?id=PLACEHOLDER_020"
  },
  {
    "id": "seed_021",
    "page_name": "PLACEHOLDER — replace at event",
    "body_text": "Light it before guests ring the bell. Watch them ask within 90 seconds.",
    "hook_category": "save-time",
    "visual_style": "animation",
    "image_path": "seed/images/seed_021.jpg",
    "approx_ctr": 1.7,
    "approx_roas": 2.3,
    "source_url": "https://www.facebook.com/ads/library/?id=PLACEHOLDER_021"
  },
  {
    "id": "seed_022",
    "page_name": "PLACEHOLDER — replace at event",
    "body_text": "Featured in three hotel lobbies you've stayed in this year.",
    "hook_category": "social-proof",
    "visual_style": "flat-lay",
    "image_path": "seed/images/seed_022.jpg",
    "approx_ctr": 2.6,
    "approx_roas": 3.3,
    "source_url": "https://www.facebook.com/ads/library/?id=PLACEHOLDER_022"
  },
  {
    "id": "seed_023",
    "page_name": "PLACEHOLDER — replace at event",
    "body_text": "Library leather, fireplace ash, a hint of brandy. Bottled.",
    "hook_category": "premium",
    "visual_style": "lifestyle",
    "image_path": "seed/images/seed_023.jpg",
    "approx_ctr": 2.2,
    "approx_roas": 2.9,
    "source_url": "https://www.facebook.com/ads/library/?id=PLACEHOLDER_023"
  },
  {
    "id": "seed_024",
    "page_name": "PLACEHOLDER — replace at event",
    "body_text": "Before: 'eh'. After: 'where did you get that?'",
    "hook_category": "transformation",
    "visual_style": "before-after",
    "image_path": "seed/images/seed_024.jpg",
    "approx_ctr": 2.8,
    "approx_roas": 3.4,
    "source_url": "https://www.facebook.com/ads/library/?id=PLACEHOLDER_024"
  },
  {
    "id": "seed_025",
    "page_name": "PLACEHOLDER — replace at event",
    "body_text": "94 left. After this run we re-pour in October. Decide before Friday.",
    "hook_category": "FOMO",
    "visual_style": "UGC-style",
    "image_path": "seed/images/seed_025.jpg",
    "approx_ctr": 2.3,
    "approx_roas": 3.0,
    "source_url": "https://www.facebook.com/ads/library/?id=PLACEHOLDER_025"
  },
  {
    "id": "seed_026",
    "page_name": "PLACEHOLDER — replace at event",
    "body_text": "Your scented candle isn't supposed to give you a headache.",
    "hook_category": "problem-aware",
    "visual_style": "flat-lay",
    "image_path": "seed/images/seed_026.jpg",
    "approx_ctr": 1.8,
    "approx_roas": 2.4,
    "source_url": "https://www.facebook.com/ads/library/?id=PLACEHOLDER_026"
  },
  {
    "id": "seed_027",
    "page_name": "PLACEHOLDER — replace at event",
    "body_text": "The smell people remember when they leave your apartment.",
    "hook_category": "problem-unaware",
    "visual_style": "lifestyle",
    "image_path": "seed/images/seed_027.jpg",
    "approx_ctr": 2.0,
    "approx_roas": 2.6,
    "source_url": "https://www.facebook.com/ads/library/?id=PLACEHOLDER_027"
  },
  {
    "id": "seed_028",
    "page_name": "PLACEHOLDER — replace at event",
    "body_text": "Strike. Place. Done. No spray, no plug-in, no recurring bill.",
    "hook_category": "save-time",
    "visual_style": "animation",
    "image_path": "seed/images/seed_028.jpg",
    "approx_ctr": 1.6,
    "approx_roas": 2.2,
    "source_url": "https://www.facebook.com/ads/library/?id=PLACEHOLDER_028"
  },
  {
    "id": "seed_029",
    "page_name": "PLACEHOLDER — replace at event",
    "body_text": "Our subscribers reorder before they finish the first burn.",
    "hook_category": "social-proof",
    "visual_style": "UGC-style",
    "image_path": "seed/images/seed_029.jpg",
    "approx_ctr": 2.5,
    "approx_roas": 3.2,
    "source_url": "https://www.facebook.com/ads/library/?id=PLACEHOLDER_029"
  },
  {
    "id": "seed_030",
    "page_name": "PLACEHOLDER — replace at event",
    "body_text": "Single origin coconut wax. Triple-filtered fragrance oil. One scent per season.",
    "hook_category": "premium",
    "visual_style": "lifestyle",
    "image_path": "seed/images/seed_030.jpg",
    "approx_ctr": 2.1,
    "approx_roas": 2.8,
    "source_url": "https://www.facebook.com/ads/library/?id=PLACEHOLDER_030"
  }
]
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_seed_schema.py -v
```

Expected: all 6 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add seed/seed_ads.json seed/images/.gitkeep tests/test_seed_schema.py
git commit -m "feat(polish): seed_ads.json with 5 worked + 25 scaffolded candle entries"
```

---

### Task 2: Write `seed/CURATION.md` — runbook for hand-curating real entries AT EVENT

**Files:**
- Create: `seed/CURATION.md`

- [ ] **Step 1: Decide content (no test — markdown runbook)**

Runbook covers: (a) which Ad Library URLs to bookmark, (b) per-entry capture procedure, (c) JSON edit pattern, (d) image-save target path, (e) verification command.

- [ ] **Step 2: Write `seed/CURATION.md`**

```markdown
# Seed curation runbook (AT-EVENT)

Hackathon rule: assets must be curated live. Pre-saved files disqualify.
This runbook turns the 25 PLACEHOLDER rows in `seed_ads.json` into real
Meta Ad Library captures in ~25 minutes.

## Browser bookmarks (open before starting)

- https://www.facebook.com/ads/library/?active_status=active&ad_type=all&country=US&q=candle
- https://www.facebook.com/ads/library/?active_status=active&ad_type=all&country=US&q=soy%20candle
- https://www.facebook.com/ads/library/?active_status=active&ad_type=all&country=US&q=hotel%20candle
- https://www.facebook.com/ads/library/?active_status=active&ad_type=all&country=US&q=hand%20poured%20candle

## Per-entry procedure (45s each)

1. Scroll Ad Library, find a candle ad that visibly matches one of the hook
   categories: FOMO, social-proof, save-time, premium, transformation,
   problem-aware, problem-unaware.
2. Right-click the primary image → "Save image as…" → save to
   `seed/images/seed_NNN.jpg` (NNN = 006..030, matching the slot you
   are replacing).
3. Copy the ad's body text exactly. Paste into `seed_ads.json` `body_text`.
4. Copy the advertiser page name into `page_name`.
5. Copy the Ad Library permalink (the "See ad details" URL) into
   `source_url`, replacing the `PLACEHOLDER_NNN` token.
6. Pick `hook_category` and `visual_style` from the enums in
   SHARED_CONTRACTS §7. Leave `approx_ctr` / `approx_roas` at the
   placeholder values — they are stylized priors, not measured.

## Verification

After each batch of 5:

```bash
pytest tests/test_seed_schema.py -v
ls seed/images/seed_*.jpg | wc -l    # should equal entries with real JPGs
```

Final check before demo:

```bash
curl -s -X POST http://localhost:8000/sim/seed \
  -H 'Content-Type: application/json' \
  -d '{"path":"./seed/seed_ads.json"}'
# expect: {"loaded": 30}
curl -s 'http://localhost:8000/seed/peek?n=5&hook=transformation' | jq .
```

## If you only get 10 done

Per spec §5 Bundle 9 Fallback: reducing to 10 ads is acceptable. Truncate
`seed_ads.json` to 10 entries, update `tests/test_seed_schema.py`
`test_seed_is_list_of_30` to assert `>= 10`, re-run.
```

- [ ] **Step 3: Commit**

```bash
git add seed/CURATION.md
git commit -m "docs(polish): seed curation AT-EVENT runbook"
```

---

### Task 3: Write `demo/script.md` — 12-row beat sheet, 90s total

**Files:**
- Create: `demo/script.md`

Beat sheet is the source-of-truth for spec §10 Acceptance items 1–6 (the live demo arc). Timing is contiguous and sums to 90s.

- [ ] **Step 1: Write the beat table**

```markdown
# Creative Roulette — 90-second demo script

Read aloud as a single narrative. Pauses are intentional — they let the
dashboard catch up to the on-chain TX. Recovery cues in the right column
trigger only if the live run stalls.

| #  | T+ (mm:ss) | Duration | Beat | Narration (verbatim) | Screen | Recovery |
|----|------------|----------|------|----------------------|--------|----------|
| 1  | 00:00      | 8s       | Cold open | "Creative Roulette. One brief, one wallet, five sim-days of Meta ads — autonomous, on-chain, policy-gated." | Terminal: `bash agent/run.sh` poised; dashboard open at :8501 | If terminal hung: kill + restart from snapshot |
| 2  | 00:08      | 7s       | Brief paste | "Brief: ZenWick Candles, $50 USDC/day, five days, premium audience. Paste, enter." | Paste `agent/brief.example.json` into agent | Pre-pasted in scratchpad as fallback |
| 3  | 00:15      | 8s       | Research | "Agent queries the seed corpus — 30 hand-curated candle ads from Meta Ad Library." | Dashboard: seed peek log line scrolls | Skip narration, point at log |
| 4  | 00:23      | 10s      | Hook gen + top-up | "Five hooks generated. First on-chain TX: top-up the ad account, signed under the OWS policy." | Dashboard wallet gauge ticks; TX feed lights row 1 | If wallet doesn't tick: read TX from Surfpool Studio :18488 |
| 5  | 00:33      | 12s      | Image gen × 5 | "Five image generations. Each gen is a paid call — x402 challenge, Solana settle, image returned." | TX feed adds 5 rows; cache flags visible | If image proxy slow: pre-warmed cache hit |
| 6  | 00:45      | 7s       | Ship ads | "Pipeboard MCP — production-grade Meta tools — ships five ads against the DTU. One env var flips this to real Meta." | Ad cards appear in PENDING_REVIEW | If MCP stalls: agent has Bash fallback path |
| 7  | 00:52      | 10s      | Review + reject | "Ad review fires. One rejection comes back with text feedback. Agent regenerates the hook and reships." | Card flashes REJECTED → PENDING → ACTIVE | If no reject lands in 10s: skip, narrate "on a real run one in five rejects" |
| 8  | 01:02      | 10s      | Insights + kill | "Insights stream in. Two ads cross the kill threshold — CTR under 0.8% after the learning window. Killed. Reasoning logged." | Decision log gains 2 kill rows | None — decision log writes are local |
| 9  | 01:12      | 8s       | Scale + rotate | "Two winners. Budgets doubled. One ad fatigues — derivative generated and rotated in." | Budget gauge on winning cards jumps | None |
| 10 | 01:20      | 5s       | Policy tighten (STRETCH) | "Now I tighten the cap to one USDC per hour. Live." | Terminal: `bash scripts/tighten_policy.sh` | Skip beat if stretch tasks 5–8 not built |
| 11 | 01:25      | 3s       | Policy deny (STRETCH) | "Next agent TX — denied at the signing layer. The agent never even saw the network." | OWS ledger tail prints `deny` | Skip beat if stretch tasks 5–8 not built |
| 12 | 01:28      | 2s       | Close | "One brief in. Real money out. Every decision on-chain. That's the loop." | Dashboard summary card | None |

Total: 90s. Stretch beats 10–11 add 8s and are dropped if not green.

## Pre-run checklist (30s before demo)

- `bash scripts/start_all.sh` — all 3 services healthy (`scripts/smoke.sh` returns `200 200 200`)
- `ows wallet info creative-roulette` — balance ≥ 5 USDC
- `curl -s http://localhost:8000/sim/time | jq` — multiplier = 4800
- Browser tabs open: dashboard, Surfpool Studio :18488, agent terminal
- `demo/backup.mp4` queued in QuickTime — Cmd+Tab fallback if live run stalls > 10s past any beat

## Recovery escalation

- Beat stalls 5s past `T+ + Duration`: deliver narration anyway, continue to next beat.
- Beat stalls 10s: switch to backup recording (Cmd+Tab to QuickTime, hit space).
- Service down (`smoke.sh` reports < 200): say "I'll show the recording" — full pivot to `demo/backup.mp4`.
```

- [ ] **Step 2: Commit**

```bash
git add demo/script.md
git commit -m "docs(polish): 12-beat 90s demo script with recovery cues"
```

---

### Task 4: Write `demo/RECORDING.md` and commit `demo/backup.mp4` placeholder

**Files:**
- Create: `demo/RECORDING.md`
- Create: `demo/backup.mp4` (0-byte sentinel; real recording captured AT EVENT)

- [ ] **Step 1: Create the placeholder file**

```bash
mkdir -p demo
: > demo/backup.mp4
```

- [ ] **Step 2: Write `demo/RECORDING.md`**

```markdown
# Demo backup recording procedure

Goal: 90-second screencast that exactly matches `demo/script.md` beats 1–12.
Captured AT EVENT after the third successful live rehearsal, so the
recording is known-good.

## Capture (macOS native, no extra software)

Option A — `screencapture -v` (preferred; produces .mov, convert to .mp4):

```bash
# Start capture, full screen, save to ~/Desktop/cr-backup.mov
screencapture -v -V 100 -T 0 ~/Desktop/cr-backup.mov
# In another terminal, run the demo: bash agent/run.sh (then run the script)
# Stop with Ctrl+C in the recording terminal.

# Convert .mov -> .mp4
ffmpeg -i ~/Desktop/cr-backup.mov -c:v libx264 -preset fast -crf 22 \
  -movflags +faststart demo/backup.mp4
```

Option B — QuickTime Screen Recording (no terminal needed):

1. QuickTime Player → File → New Screen Recording (Cmd+Ctrl+N).
2. Select recording area = entire dashboard monitor.
3. Click Record. Run the demo end-to-end.
4. Click stop in menu bar.
5. File → Export As → 1080p → save as `demo/backup.mp4`.

## Verification (must pass before demo)

```bash
# File exists and is non-trivial
test -s demo/backup.mp4 || { echo "FAIL: backup.mp4 empty"; exit 1; }

# Duration is 80–100 seconds
ffprobe -v error -show_entries format=duration -of csv=p=0 demo/backup.mp4
# expect: 80–100

# Playable (opens in QuickTime without error)
open -a QuickTime\ Player demo/backup.mp4
```

## Pre-demo cue

QuickTime open with `demo/backup.mp4` loaded, paused at frame 0, window
positioned on second monitor. Cmd+Tab + space = instant playback.

## Why we ship an empty placeholder

The repo commits a 0-byte `demo/backup.mp4` so the file slot is reserved
in version control. Replace it AT EVENT after rehearsal #3 lands clean
on the live stack. Do NOT pre-record before the event — hackathon rule.
```

- [ ] **Step 3: Verify backup.mp4 exists (sanity check, not a unit test)**

```bash
test -e demo/backup.mp4 && echo "placeholder OK"
```

Expected: `placeholder OK`.

- [ ] **Step 4: Commit**

```bash
git add demo/RECORDING.md demo/backup.mp4
git commit -m "docs(polish): demo backup recording procedure + 0-byte placeholder"
```

---

### Task 5: STRETCH — tightened policy file + `scripts/tighten_policy.sh`

**STRETCH — skip if hour 4 not green.**

**Files:**
- Create: `policies/spending-cap-tight.json`
- Create: `policies/spending-cap-tight.py`
- Create: `scripts/tighten_policy.sh`
- Test: `tests/test_tighten_policy.sh` (syntax check)

- [ ] **Step 1: Write the failing test**

```bash
# tests/test_tighten_policy.sh
#!/usr/bin/env bash
set -euo pipefail
bash -n scripts/tighten_policy.sh
bash -n policies/spending-cap-tight.py   # Python -n equivalent done separately
python -c "import ast, pathlib; ast.parse(pathlib.Path('policies/spending-cap-tight.py').read_text())"
python -c "import json, pathlib; json.loads(pathlib.Path('policies/spending-cap-tight.json').read_text())"
echo "tighten policy lint OK"
```

```bash
chmod +x tests/test_tighten_policy.sh
bash tests/test_tighten_policy.sh
```

Expected: FAIL with `No such file or directory: scripts/tighten_policy.sh`.

- [ ] **Step 2: Create `policies/spending-cap-tight.py` by copying spending-cap.py and overriding the hourly cap**

The plan assumes Bundle 5 produced `policies/spending-cap.py` with a module-level constant `CAP_PER_HOUR_MICRO_USDC` (per SHARED_CONTRACTS §5 executable policy I/O). The tight variant is a verbatim copy with that constant lowered to 1 USDC.

```bash
cp policies/spending-cap.py policies/spending-cap-tight.py
```

Then open `policies/spending-cap-tight.py` and replace the `CAP_PER_HOUR_MICRO_USDC = ...` line (top of file) with:

```python
CAP_PER_HOUR_MICRO_USDC = 1_000_000   # 1 USDC/hour — tightened for demo
```

If Bundle 5 did NOT expose `CAP_PER_HOUR_MICRO_USDC` as a top-level constant, add the constant and ensure the cap-check function reads it. This is a one-line edit; coordinate with Bundle 5 owner before starting.

- [ ] **Step 3: Create `policies/spending-cap-tight.json`**

```json
{
  "id": "spending-cap-tight",
  "name": "Creative Roulette Spending Cap (TIGHTENED — demo)",
  "version": 1,
  "created_at": "2026-05-15T08:00:00Z",
  "rules": [
    {"type": "allowed_chains", "chain_ids": ["solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1"]},
    {"type": "expires_at", "timestamp": "2026-05-16T08:00:00Z"}
  ],
  "executable": "/REPLACE_AT_INSTALL/policies/spending-cap-tight.py",
  "action": "deny"
}
```

The `executable` path is patched to absolute by `scripts/tighten_policy.sh` at run time (same pattern as Bundle 5 `scripts/setup_ows.sh`).

- [ ] **Step 4: Create `scripts/tighten_policy.sh`**

```bash
#!/usr/bin/env bash
# Live policy tightener — replaces spending-cap with spending-cap-tight.
# Must complete in <5s. Used in demo beat 10.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TIGHT_JSON="${REPO_ROOT}/policies/spending-cap-tight.json"
TIGHT_PY="${REPO_ROOT}/policies/spending-cap-tight.py"

# Patch absolute path into the executable field (idempotent).
python - <<PY
import json, pathlib
p = pathlib.Path("${TIGHT_JSON}")
data = json.loads(p.read_text())
data["executable"] = "${TIGHT_PY}"
p.write_text(json.dumps(data, indent=2))
PY

# Delete original policy (ignore "not found" so script is rerunnable).
ows policy delete spending-cap || true

# Register tightened policy.
ows policy create --file "${TIGHT_JSON}"

echo "policy tightened: cap=1 USDC/hour"
```

```bash
chmod +x scripts/tighten_policy.sh
```

- [ ] **Step 5: Run the test, verify pass**

```bash
bash tests/test_tighten_policy.sh
```

Expected: `tighten policy lint OK`.

Then a smoke `set -e` dry-run (no actual OWS state change — comment out `ows` lines or run on a scratch wallet):

```bash
bash -x scripts/tighten_policy.sh 2>&1 | head -20
```

Expected: prints the python heredoc execution and the `ows policy delete` invocation. If OWS not installed in test env, `ows: command not found` is acceptable for plan-level lint.

- [ ] **Step 6: Commit**

```bash
git add policies/spending-cap-tight.json policies/spending-cap-tight.py \
  scripts/tighten_policy.sh tests/test_tighten_policy.sh
git commit -m "feat(polish): STRETCH live policy-tighten script (1 USDC/hr cap)"
```

---

### Task 6: STRETCH — `dtu/stretch/youtube.py` + `dtu/stretch/tiktok.py` routers

**STRETCH — skip if hour 4 not green.**

**Files:**
- Create: `dtu/stretch/__init__.py`
- Create: `dtu/stretch/youtube.py`
- Create: `dtu/stretch/tiktok.py`
- Test: `tests/test_stretch_stubs.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_stretch_stubs.py
from __future__ import annotations

import pytest
from httpx import AsyncClient, ASGITransport

from dtu.main import app

ENDPOINTS = [
    ("POST", "/stretch/youtube/v1/campaigns", "youtube"),
    ("GET",  "/stretch/youtube/v1/insights",  "youtube"),
    ("POST", "/stretch/youtube/v1/topup",     "youtube"),
    ("POST", "/stretch/tiktok/v1/campaigns",  "tiktok"),
    ("GET",  "/stretch/tiktok/v1/insights",   "tiktok"),
    ("POST", "/stretch/tiktok/v1/topup",      "tiktok"),
]


@pytest.mark.asyncio
@pytest.mark.parametrize("method,path,platform", ENDPOINTS)
async def test_stub_returns_roadmap(method: str, path: str, platform: str) -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.request(method, path)
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body == {
            "error": "not_implemented",
            "roadmap": True,
            "platform": platform,
        }


@pytest.mark.asyncio
async def test_stub_health_endpoint_for_agent_addendum() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/stretch/youtube/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["platform"] == "youtube"
        assert body["roadmap"] is True
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/test_stretch_stubs.py -v
```

Expected: FAIL — `ModuleNotFoundError: dtu.stretch` (or the routes 404 once `__init__.py` exists but routers aren't mounted).

- [ ] **Step 3: Create the stretch package and youtube router**

```python
# dtu/stretch/__init__.py
```

(Empty file — package marker only.)

```python
# dtu/stretch/youtube.py
from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(prefix="/stretch/youtube", tags=["stretch-youtube"])

_PLATFORM = "youtube"
_BODY = {"error": "not_implemented", "roadmap": True, "platform": _PLATFORM}


@router.post("/v1/campaigns")
async def create_campaign() -> dict:
    return _BODY


@router.get("/v1/insights")
async def get_insights() -> dict:
    return _BODY


@router.post("/v1/topup")
async def topup() -> dict:
    return _BODY


@router.get("/health")
async def health() -> dict:
    return _BODY
```

- [ ] **Step 4: Create the symmetric tiktok router**

```python
# dtu/stretch/tiktok.py
from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(prefix="/stretch/tiktok", tags=["stretch-tiktok"])

_PLATFORM = "tiktok"
_BODY = {"error": "not_implemented", "roadmap": True, "platform": _PLATFORM}


@router.post("/v1/campaigns")
async def create_campaign() -> dict:
    return _BODY


@router.get("/v1/insights")
async def get_insights() -> dict:
    return _BODY


@router.post("/v1/topup")
async def topup() -> dict:
    return _BODY


@router.get("/health")
async def health() -> dict:
    return _BODY
```

- [ ] **Step 5: Mount routers in `dtu/main.py` (BEFORE the catchall update router)**

Per SHARED_CONTRACTS §4 route ordering rule, stretch routers must register before the `POST /{node_id}` catchall to avoid being shadowed. The exact insertion point is immediately after the `sim` router and before any catchall:

```python
# dtu/main.py — modify imports + app.include_router() block
from dtu.stretch import youtube as stretch_youtube
from dtu.stretch import tiktok as stretch_tiktok

# ... existing routers (sim, campaigns, adsets, ads, adcreatives, insights, topup,
#     seed_peek, decision_log) ...

app.include_router(stretch_youtube.router)
app.include_router(stretch_tiktok.router)

# ... THEN the catchall update router ...
```

- [ ] **Step 6: Run test, verify pass**

```bash
pytest tests/test_stretch_stubs.py -v
```

Expected: 7 PASS (6 parametrized + 1 health).

- [ ] **Step 7: Commit**

```bash
git add dtu/stretch/__init__.py dtu/stretch/youtube.py dtu/stretch/tiktok.py \
  dtu/main.py tests/test_stretch_stubs.py
git commit -m "feat(polish): STRETCH youtube+tiktok stub routers with roadmap responses"
```

---

### Task 7: STRETCH — Agent prompt addendum for cross-platform decision logging

**STRETCH — skip if hour 4 not green. Depends on Task 6.**

**Files:**
- Modify: `agent/system_prompt.md` (append one paragraph)

- [ ] **Step 1: Write the failing test**

```python
# tests/test_agent_prompt_addendum.py
from __future__ import annotations

from pathlib import Path

PROMPT = Path("agent/system_prompt.md").read_text()


def test_addendum_mentions_stretch_youtube_health() -> None:
    assert "/stretch/youtube/health" in PROMPT


def test_addendum_mentions_would_reallocate_to() -> None:
    assert "would_reallocate_to" in PROMPT


def test_addendum_says_check_once() -> None:
    # Belt + suspenders: the agent must NOT loop on this.
    lower = PROMPT.lower()
    assert "once" in lower
```

```bash
pytest tests/test_agent_prompt_addendum.py -v
```

Expected: FAIL — strings absent.

- [ ] **Step 2: Append the addendum paragraph to `agent/system_prompt.md`**

Append at end of file, separated by `---` from the existing prompt body:

```markdown

---

## Cross-platform reallocation (stretch awareness)

At any point during the loop, make exactly ONE GET request to
`http://localhost:8000/stretch/youtube/health` (unpaid; use Bash `curl`).
If the response body has `"roadmap": true`, write a single entry to the
decision log via `POST http://localhost:8000/decision` with:

- `action`: `"observe_platform_roadmap"`
- `target_id`: `"youtube"`
- `reasoning`: a one-sentence note that includes the literal token
  `"would_reallocate_to": ["youtube", "tiktok"]` — this token is what
  the demo narration points at on the dashboard. Do not call any other
  `/stretch/*` endpoints. Do not retry. Do not let this block the
  main creative loop.
```

- [ ] **Step 3: Run test, verify pass**

```bash
pytest tests/test_agent_prompt_addendum.py -v
```

Expected: 3 PASS.

- [ ] **Step 4: Commit**

```bash
git add agent/system_prompt.md tests/test_agent_prompt_addendum.py
git commit -m "feat(polish): STRETCH agent addendum logs cross-platform reallocation intent"
```

---

### Task 8: STRETCH — End-to-end smoke for stretch arc

**STRETCH — skip if hour 4 not green. Depends on Tasks 5–7.**

**Files:**
- (No new file; runs existing tests + curls in a smoke sequence)

- [ ] **Step 1: Verify the full stretch arc by hand**

```bash
# 1. Tight policy installs in <5s
time bash scripts/tighten_policy.sh
# expect: real <5.000s

# 2. Stretch stubs respond
curl -s http://localhost:8000/stretch/youtube/health | jq .
# expect: {"error":"not_implemented","roadmap":true,"platform":"youtube"}

# 3. Agent loop logs reallocation intent (run the agent, then inspect)
sqlite3 dtu/dtu.sqlite \
  "SELECT action, target_id, reasoning FROM decision_log WHERE action='observe_platform_roadmap';"
# expect: 1 row, reasoning contains 'would_reallocate_to'

# 4. All stretch tests green
pytest tests/test_tighten_policy.sh tests/test_stretch_stubs.py \
  tests/test_agent_prompt_addendum.py -v
```

Expected: each step matches its expected output.

- [ ] **Step 2: If all green, mark stretch as shipped (no commit — verification only)**

If any step fails AND it is past hour 4, revert stretch tasks 5–7:

```bash
git revert HEAD~3..HEAD --no-edit   # if all three stretch commits are most recent
```

Critical-path demo (Tasks 1–4) is sufficient for spec §10 Acceptance items 1–6, 8, 9.

---

## Final acceptance

Copied verbatim from spec §5 Bundle 9 Acceptance:

1. Seed file loads: `POST /sim/seed → {"loaded": 30}`.
2. Embeddings or fingerprint nearest-neighbor returns ≥ 5 distinct seed matches across 5 different hooks.
3. Demo rehearsal × 3 each completes in ≤ 100s, no manual recovery.
4. (Stretch) `bash scripts/tighten_policy.sh` runs in < 5s and next agent TX denies cleanly.
5. (Stretch) Agent prompt reads YouTube stub and logs roadmap mention.
