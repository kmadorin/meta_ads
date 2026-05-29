# P0 Pre-flight Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Extend the Meta DTU so downstream phases read real, persisted, biasable insight numbers — emit `hook_rate`/`hold_rate`, persist every snapshot, add a nullable `ads.destiny` column + `POST /sim/destiny_schedule`, bias the sampler + force the REJECT path per destiny (guaranteeing one KILL/SCALE/ROTATE/REGEN per 5-sim-day run), and add `GET /top_ad`. Conform exactly to `2026-05-29-shared-contracts.md` §3.

**Architecture:** FastAPI app in `dtu/` (`dtu/main.py` wires routers + the `X402Middleware`). SQLite via `dtu/db.py` (`db()` context manager, `init_db()` runs `SCHEMA` then seeds `sim_state`). Insight numbers come from `dtu/insights_sampler.py:sample_insights()` (seeded beta/lognormal draws keyed off the nearest seed in `seed/seed_ads.json` and `lifecycle_state`). `dtu/routes/insights.py` caches a sample per `(ad_id, 60-sim-sec bucket)` and returns the Meta-shaped envelope. The lifecycle FSM (`dtu/lifecycle.py`) advances states on a background loop and calls `review_feedback.maybe_reject` on `PENDING_REVIEW → ACTIVE`. Tests use `tests/conftest.py`'s autouse `isolate_db` fixture (per-test tmp SQLite) and an async `client` fixture; `pytest.ini` sets `asyncio_mode = auto`.

**Tech Stack:** Python 3.13, FastAPI, SQLite (stdlib `sqlite3`), httpx `ASGITransport` for route tests, pytest + pytest-asyncio. Run pytest via `.venv/bin/python -m pytest`.

**Worktree:** feat/p0-preflight · **Parallel:** NO — run first, alone · **Depends on:** nothing · **Review gate:** superpowers:requesting-code-review before merge to main.

---

## Conventions for every task

- Working dir = repo root `/Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/meta_ads`.
- Run pytest with `.venv/bin/python -m pytest ... -p no:randomly -q` (the `-p no:randomly` keeps draws stable for assertion bands).
- The autouse `isolate_db` fixture in `tests/conftest.py` already points `dtu.db.DB_PATH` at a tmp SQLite and runs `init_db()` — non-async unit tests that import `dtu.db.db` get a fresh DB; async tests get the `client` fixture.
- Commit after each task with the real message shown; every commit message ends with the trailer line.

---

## Task 1 — `insights_snapshots` gains `hook_rate` + `hold_rate` columns (schema)

**Files**
- Modify: `dtu/db.py` — `SCHEMA` `insights_snapshots` CREATE (lines 65–77)
- Test: `tests/test_db.py` (append)

- [ ] **Write failing test.** Append to `tests/test_db.py`:

```python
def test_insights_snapshots_has_hook_and_hold_columns() -> None:
    from dtu.db import db

    with db() as conn:
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(insights_snapshots)").fetchall()}

    assert "hook_rate" in cols
    assert "hold_rate" in cols
```

- [ ] **Run (fail).** `.venv/bin/python -m pytest tests/test_db.py::test_insights_snapshots_has_hook_and_hold_columns -p no:randomly -q`
  Expected: `AssertionError: assert 'hook_rate' in {...}` → 1 failed.

- [ ] **Minimal impl.** In `dtu/db.py`, edit the `insights_snapshots` block so it reads:

```sql
CREATE TABLE IF NOT EXISTS insights_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ad_id TEXT NOT NULL,
    sim_day INTEGER NOT NULL,
    impressions INTEGER NOT NULL,
    clicks INTEGER NOT NULL,
    ctr REAL NOT NULL,
    cpm REAL NOT NULL,
    spend_cents INTEGER NOT NULL,
    conversions INTEGER NOT NULL,
    purchase_roas REAL NOT NULL,
    hook_rate REAL NOT NULL DEFAULT 0,
    hold_rate REAL NOT NULL DEFAULT 0,
    captured_at TEXT NOT NULL
);
```

- [ ] **Run (pass).** Same command → `1 passed`.

- [ ] **Commit.**
```
git add dtu/db.py tests/test_db.py
git commit -m "feat(dtu): add hook_rate/hold_rate columns to insights_snapshots

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 2 — `ads.destiny` column + idempotent migration in `init_db()`

**Files**
- Modify: `dtu/db.py` — `ads` CREATE (lines 50–63) and `init_db()` (lines 119–134)
- Test: `tests/test_db.py` (append)

- [ ] **Write failing test.** Append to `tests/test_db.py`:

```python
def test_ads_has_destiny_column_and_init_is_idempotent() -> None:
    from dtu.db import db, init_db

    with db() as conn:
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(ads)").fetchall()}
    assert "destiny" in cols

    # init_db must be safe to call again on a DB that already has the column.
    init_db()
    init_db()
    with db() as conn:
        cols2 = [row["name"] for row in conn.execute("PRAGMA table_info(ads)").fetchall()]
    assert cols2.count("destiny") == 1
```

- [ ] **Run (fail).** `.venv/bin/python -m pytest tests/test_db.py::test_ads_has_destiny_column_and_init_is_idempotent -p no:randomly -q`
  Expected: `AssertionError: assert 'destiny' in {...}` → 1 failed.

- [ ] **Minimal impl.** In `dtu/db.py`:
  1. Add `destiny TEXT,` to the `ads` CREATE, right after the `fingerprint TEXT,` line:
```sql
    fingerprint TEXT,
    destiny TEXT,
    created_at TEXT NOT NULL
```
  2. Add a migration helper and call it from `init_db()`. After the `conn.executescript(SCHEMA)` line and before the `INSERT OR IGNORE` sim_state seeds, insert:
```python
        _migrate(conn)
```
  Then add this module-level function (place it just above `init_db`):
```python
def _add_column_if_missing(conn, table: str, column: str, decl: str) -> None:
    existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")


def _migrate(conn) -> None:
    _add_column_if_missing(conn, "ads", "destiny", "TEXT")
    _add_column_if_missing(conn, "insights_snapshots", "hook_rate", "REAL NOT NULL DEFAULT 0")
    _add_column_if_missing(conn, "insights_snapshots", "hold_rate", "REAL NOT NULL DEFAULT 0")
```

- [ ] **Run (pass).** Same command → `1 passed`.

- [ ] **Commit.**
```
git add dtu/db.py tests/test_db.py
git commit -m "feat(dtu): add nullable ads.destiny column with idempotent migration

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 3 — `sample_insights` emits `hook_rate` + `hold_rate`

**Files**
- Modify: `dtu/insights_sampler.py` — `sample_insights` (lines 30–72)
- Test: `tests/test_insights_sampler.py` (append)

- [ ] **Write failing test.** Append to `tests/test_insights_sampler.py`:

```python
def test_sample_insights_emits_hook_and_hold_rate() -> None:
    seeds = [{"id": "s", "body_text": "candle warm cozy", "approx_ctr": 2.0, "approx_roas": 3.0}]
    ad_row = {
        "id": "120200000000010",
        "body_text": "candle warm cozy evening",
        "image_url": "img.jpg",
        "lifecycle_state": "STEADY",
    }

    sample = sample_insights(ad_row, sim_day=2, seeds=seeds)

    assert 0.0 <= sample["hook_rate"] <= 1.0
    assert 0.0 <= sample["hold_rate"] <= 1.0
```

- [ ] **Run (fail).** `.venv/bin/python -m pytest tests/test_insights_sampler.py::test_sample_insights_emits_hook_and_hold_rate -p no:randomly -q`
  Expected: `KeyError: 'hook_rate'` → 1 failed.

- [ ] **Minimal impl.** In `dtu/insights_sampler.py`, inside `sample_insights`, after the `roas = ...` line (line 53) and before `today = date.today().isoformat()`, add:
```python
    hook_rate = min(1.0, max(0.0, chooser.betavariate(2.0, 3.0)))
    hold_rate = min(1.0, max(0.0, chooser.betavariate(2.0, 4.0)))
```
  Then add the two keys to the returned dict (after the `"purchase_roas"` entry):
```python
        "hook_rate": round(hook_rate, 4),
        "hold_rate": round(hold_rate, 4),
```

- [ ] **Run (pass).** Same command → `1 passed`. Also run `.venv/bin/python -m pytest tests/test_insights_sampler.py -p no:randomly -q` → all pass (existing shape test untouched).

- [ ] **Commit.**
```
git add dtu/insights_sampler.py tests/test_insights_sampler.py
git commit -m "feat(dtu): emit hook_rate and hold_rate from insights sampler

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 4 — Destiny biases the hook/hold/ROAS draws

**Files**
- Modify: `dtu/insights_sampler.py` — `sample_insights` (read `ad_row["destiny"]`, apply bias)
- Test: `tests/test_insights_sampler.py` (append)

- [ ] **Write failing test.** Append to `tests/test_insights_sampler.py`:

```python
def test_destiny_biases_winner_above_loser() -> None:
    seeds = [{"id": "s", "body_text": "candle warm cozy", "approx_ctr": 2.0, "approx_roas": 3.0}]
    base = {"body_text": "candle warm cozy evening", "image_url": "img.jpg", "lifecycle_state": "STEADY"}

    winner = {**base, "id": "win", "destiny": "WINNER"}
    loser = {**base, "id": "lose", "destiny": "LOSER"}

    win_hook = [sample_insights(winner, sim_day=2, seeds=seeds)["hook_rate"] for _ in range(40)]
    lose_hook = [sample_insights(loser, sim_day=2, seeds=seeds)["hook_rate"] for _ in range(40)]
    win_roas = [float(sample_insights(winner, sim_day=2, seeds=seeds)["purchase_roas"][0]["value"]) for _ in range(40)]
    lose_roas = [float(sample_insights(loser, sim_day=2, seeds=seeds)["purchase_roas"][0]["value"]) for _ in range(40)]

    assert statistics.mean(win_hook) > statistics.mean(lose_hook) + 0.3
    assert statistics.mean(win_roas) > statistics.mean(lose_roas)
```

- [ ] **Run (fail).** `.venv/bin/python -m pytest tests/test_insights_sampler.py::test_destiny_biases_winner_above_loser -p no:randomly -q`
  Expected: `AssertionError` (means roughly equal; no destiny handling yet) → 1 failed.

- [ ] **Minimal impl.** In `dtu/insights_sampler.py`, add a module-level bias table just below `_TOKEN_RE` (line 9):
```python
# destiny -> (hook_center, hold_center, roas_multiplier). hook/hold centers are 0-1 means.
_DESTINY_BIAS: dict[str, tuple[float, float, float]] = {
    "WINNER": (0.85, 0.80, 2.2),
    "WINNER_2": (0.80, 0.75, 2.0),
    "LOSER": (0.10, 0.08, 0.3),
    "FATIGUE": (0.45, 0.20, 1.0),
    "DERIVATIVE": (0.60, 0.50, 1.3),
    "ORGANIC": (0.50, 0.50, 1.1),
    "REJECT": (0.50, 0.50, 1.0),
}


def _biased_rate(chooser: random.Random, center: float, concentration: float = 8.0) -> float:
    alpha = max(0.5, center * concentration)
    beta = max(0.5, (1.0 - center) * concentration)
    return min(1.0, max(0.0, chooser.betavariate(alpha, beta)))
```
  Then in `sample_insights`, read destiny near the top (after `chooser = rng or random.Random()`, line 36):
```python
    destiny = ad_row.get("destiny")
    bias = _DESTINY_BIAS.get(destiny or "")
```
  Replace the neutral `hook_rate`/`hold_rate` lines from Task 3 with:
```python
    if bias is not None:
        hook_rate = _biased_rate(chooser, bias[0])
        hold_rate = _biased_rate(chooser, bias[1])
    else:
        hook_rate = min(1.0, max(0.0, chooser.betavariate(2.0, 3.0)))
        hold_rate = min(1.0, max(0.0, chooser.betavariate(2.0, 4.0)))
```
  And multiply ROAS by the bias factor — change the `roas = ...` line (line 53) to:
```python
    roas = max(0.0, chooser.lognormvariate(0.0, 0.35)) * seed_roas / 2.71828
    if bias is not None:
        roas *= bias[2]
```

- [ ] **Run (pass).** Same command → `1 passed`. Then `.venv/bin/python -m pytest tests/test_insights_sampler.py -p no:randomly -q` → all pass.

- [ ] **Commit.**
```
git add dtu/insights_sampler.py tests/test_insights_sampler.py
git commit -m "feat(dtu): bias sampler hook/hold/roas draws by ad destiny

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 5 — Forced REJECT review path for `destiny == "REJECT"`

**Files**
- Modify: `dtu/review_feedback.py` — `maybe_reject` (lines 12–16)
- Modify: `dtu/lifecycle.py` — pass destiny into `maybe_reject` (line 69 area)
- Test: `tests/test_lifecycle.py` (append) — file already exercises the FSM

- [ ] **Write failing test.** First confirm the import name in `tests/test_lifecycle.py` (it imports from `dtu.lifecycle`). Append:

```python
def test_reject_destiny_forces_rejected_lifecycle() -> None:
    from datetime import datetime, timedelta, timezone

    from dtu.db import db
    from dtu.lifecycle import advance_lifecycle

    old = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    with db() as conn:
        conn.execute(
            "INSERT INTO ads(id, account_id, name, adset_id, creative_id, status, "
            "review_status, lifecycle_state, state_entered_at, fingerprint, destiny, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            ("ad_reject", "act_X", "a", "as1", "cr1", "PAUSED", "PENDING_REVIEW",
             "PENDING_REVIEW", old, "fp", "REJECT", old),
        )

    advance_lifecycle()

    with db() as conn:
        row = conn.execute(
            "SELECT lifecycle_state, review_status, review_feedback FROM ads WHERE id=?",
            ("ad_reject",),
        ).fetchone()

    assert row["lifecycle_state"] == "REJECTED"
    assert row["review_status"] == "REJECTED"
    assert row["review_feedback"]
```

- [ ] **Run (fail).** `.venv/bin/python -m pytest tests/test_lifecycle.py::test_reject_destiny_forces_rejected_lifecycle -p no:randomly -q`
  Expected: `AssertionError: assert 'ACTIVE' == 'REJECTED'` (random `maybe_reject` does not fire for this id) → 1 failed.

- [ ] **Minimal impl.**
  1. In `dtu/review_feedback.py`, change the signature and add the force branch:
```python
def maybe_reject(
    ad_id: str,
    rng: random.Random | None = None,
    destiny: str | None = None,
) -> str | None:
    if destiny == "REJECT":
        return "prohibited_claim"
    chooser = rng or random.Random(ad_id)
    if chooser.random() < 0.2:
        return chooser.choice(REASONS)
    return None
```
  2. In `dtu/lifecycle.py`, include `destiny` in the `PENDING_REVIEW` query and pass it. Change the `SELECT` in `advance_lifecycle` (line 61) to also select `destiny`:
```python
        rows = conn.execute(
            "SELECT id, lifecycle_state, state_entered_at, destiny FROM ads "
            "WHERE lifecycle_state IN ('PENDING_REVIEW', 'ACTIVE', 'LEARNING', 'STEADY')"
        ).fetchall()
```
  And change the `maybe_reject` call (line 69):
```python
                feedback = review_feedback.maybe_reject(row["id"], destiny=row["destiny"])
```

- [ ] **Run (pass).** Same command → `1 passed`. Then `.venv/bin/python -m pytest tests/test_lifecycle.py -p no:randomly -q` → all pass (NULL-destiny ads keep random behavior).

- [ ] **Commit.**
```
git add dtu/review_feedback.py dtu/lifecycle.py tests/test_lifecycle.py
git commit -m "feat(dtu): force REJECT review path for ads with REJECT destiny

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 6 — `POST /sim/destiny_schedule` sets destiny per ad

**Files**
- Modify: `dtu/routes/sim.py` — append route + a validation set
- Test: `tests/dtu/test_destiny_schedule.py` (create)

- [ ] **Write failing test.** Create `tests/dtu/test_destiny_schedule.py`:

```python
from __future__ import annotations

from dtu.db import db


async def _insert_ad(ad_id: str) -> None:
    with db() as conn:
        conn.execute(
            "INSERT INTO ads(id, account_id, name, adset_id, creative_id, status, "
            "review_status, lifecycle_state, state_entered_at, fingerprint, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (ad_id, "act_X", "a", "as1", "cr1", "PAUSED", "PENDING_REVIEW",
             "PENDING_REVIEW", "2026-05-15T00:00:00+00:00", "fp", "2026-05-15T00:00:00+00:00"),
        )


async def test_destiny_schedule_sets_column(client) -> None:
    await _insert_ad("ad_win")
    await _insert_ad("ad_lose")

    resp = await client.post(
        "/sim/destiny_schedule",
        json=[{"ad_id": "ad_win", "destiny": "WINNER"}, {"ad_id": "ad_lose", "destiny": "LOSER"}],
    )

    assert resp.status_code == 200
    assert resp.json()["updated"] == 2
    with db() as conn:
        rows = {r["id"]: r["destiny"] for r in conn.execute("SELECT id, destiny FROM ads").fetchall()}
    assert rows["ad_win"] == "WINNER"
    assert rows["ad_lose"] == "LOSER"


async def test_destiny_schedule_rejects_unknown_destiny(client) -> None:
    await _insert_ad("ad_x")
    resp = await client.post("/sim/destiny_schedule", json=[{"ad_id": "ad_x", "destiny": "NOPE"}])
    assert resp.status_code == 400


async def test_destiny_schedule_skips_unknown_ad(client) -> None:
    resp = await client.post("/sim/destiny_schedule", json=[{"ad_id": "ghost", "destiny": "WINNER"}])
    assert resp.status_code == 200
    assert resp.json()["updated"] == 0
```

- [ ] **Run (fail).** `.venv/bin/python -m pytest tests/dtu/test_destiny_schedule.py -p no:randomly -q`
  Expected: `assert 404 == 200` (route does not exist) → failures.

- [ ] **Minimal impl.** In `dtu/routes/sim.py`, add a constant near the top (after `router = APIRouter()`):
```python
VALID_DESTINIES = {
    "WINNER", "WINNER_2", "LOSER", "FATIGUE", "REJECT", "DERIVATIVE", "ORGANIC",
}
```
  And append the route:
```python
@router.post("/sim/destiny_schedule")
async def set_destiny_schedule(
    payload: list[dict[str, Any]], conn=Depends(get_conn)
) -> dict[str, int]:
    from fastapi import HTTPException

    updated = 0
    for entry in payload:
        destiny = str(entry.get("destiny", ""))
        ad_id = str(entry.get("ad_id", ""))
        if destiny not in VALID_DESTINIES:
            raise HTTPException(status_code=400, detail=f"invalid destiny: {destiny}")
        cursor = conn.execute("UPDATE ads SET destiny=? WHERE id=?", (destiny, ad_id))
        updated += cursor.rowcount if cursor.rowcount > 0 else 0
    return {"updated": updated}
```

- [ ] **Run (pass).** Same command → `3 passed`.

- [ ] **Commit.**
```
git add dtu/routes/sim.py tests/dtu/test_destiny_schedule.py
git commit -m "feat(dtu): add POST /sim/destiny_schedule to set per-ad destiny

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 7 — `GET /{ad_id}/insights` persists each snapshot (incl. hook/hold + destiny)

**Files**
- Modify: `dtu/routes/insights.py` — select `destiny`, pass into sampler, INSERT snapshot
- Test: `tests/test_insights_persistence.py` (create)

- [ ] **Write failing test.** Create `tests/test_insights_persistence.py`:

```python
from __future__ import annotations

from dtu.db import db


async def _insert_ad(ad_id: str, destiny: str | None = None) -> None:
    with db() as conn:
        conn.execute(
            "INSERT INTO adcreatives(id, account_id, name, object_story_spec_json, "
            "body_text, image_url, created_at) VALUES (?,?,?,?,?,?,?)",
            ("cr1", "act_X", "c", "{}", "candle cozy", "img.jpg", "2026-05-15T00:00:00+00:00"),
        )
        conn.execute(
            "INSERT INTO ads(id, account_id, name, adset_id, creative_id, status, "
            "review_status, lifecycle_state, state_entered_at, fingerprint, destiny, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (ad_id, "act_X", "a", "as1", "cr1", "ACTIVE", "APPROVED", "STEADY",
             "2026-05-15T00:00:00+00:00", "fp", destiny, "2026-05-15T00:00:00+00:00"),
        )


async def test_insights_poll_persists_snapshot(client) -> None:
    await _insert_ad("120200000000040")

    resp = await client.get("/120200000000040/insights")
    assert resp.status_code == 200
    row = resp.json()["data"][0]
    assert 0.0 <= row["hook_rate"] <= 1.0
    assert 0.0 <= row["hold_rate"] <= 1.0

    with db() as conn:
        snaps = conn.execute(
            "SELECT ad_id, hook_rate, hold_rate, purchase_roas FROM insights_snapshots WHERE ad_id=?",
            ("120200000000040",),
        ).fetchall()

    assert len(snaps) == 1
    assert snaps[0]["hook_rate"] is not None
    assert snaps[0]["hold_rate"] is not None
```

- [ ] **Run (fail).** `.venv/bin/python -m pytest tests/test_insights_persistence.py -p no:randomly -q`
  Expected: `KeyError: 'hook_rate'` on `row["hook_rate"]` (response lacks fields; nothing persisted) → 1 failed.

- [ ] **Minimal impl.** In `dtu/routes/insights.py`:
  1. Add `import` for the lifecycle clock day already present; add a persistence helper after `_cached_sample` (line 39):
```python
def _persist(conn, ad_id: str, sample: dict[str, object]) -> None:
    conn.execute(
        "INSERT INTO insights_snapshots(ad_id, sim_day, impressions, clicks, ctr, cpm, "
        "spend_cents, conversions, purchase_roas, hook_rate, hold_rate, captured_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            ad_id,
            _sim_day(),
            int(sample["impressions"]),
            int(sample["clicks"]),
            float(sample["ctr"]),
            float(sample["cpm"]),
            int(round(float(sample["spend"]) * 100)),
            int(sample["conversions"][0]["value"]),
            float(sample["purchase_roas"][0]["value"]),
            float(sample["hook_rate"]),
            float(sample["hold_rate"]),
            sim_now().isoformat(),
        ),
    )
```
  Add `from dtu.lifecycle import sim_now` to the existing import (it already imports `sim_now`).
  2. In both queries (`get_account_insights` line 48 and `get_ad_insights` line 73), add `ads.destiny` to the SELECT and to the dict built for the sampler, e.g. `"destiny": row["destiny"],`.
  3. In `get_ad_insights`, after `data = _cached_sample(ad, _load_seeds())` (line 89), persist:
```python
    _persist(conn, ad_id, data)
```
  4. In `get_account_insights`, persist each row inside the comprehension's loop — replace the list comprehension with an explicit loop:
```python
    data = []
    for row in rows:
        sample = _cached_sample(
            {
                "id": row["id"],
                "lifecycle_state": row["lifecycle_state"],
                "body_text": row["body_text"],
                "image_url": row["image_url"],
                "destiny": row["destiny"],
            },
            seeds=seeds,
        )
        _persist(conn, row["id"], sample)
        data.append(sample)
```

- [ ] **Run (pass).** Same command → `1 passed`. Then `.venv/bin/python -m pytest tests/test_insights_routes.py -p no:randomly -q` → all pass (envelope unchanged, new keys are additive).

- [ ] **Commit.**
```
git add dtu/routes/insights.py tests/test_insights_persistence.py
git commit -m "feat(dtu): persist insights snapshot (hook/hold/destiny) on every poll

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 8 — `get_top_performing_ad_id()` + `GET /top_ad`

**Files**
- Modify: `dtu/routes/insights.py` — add helper + route
- Test: `tests/dtu/test_top_ad.py` (create)

- [ ] **Write failing test.** Create `tests/dtu/test_top_ad.py`:

```python
from __future__ import annotations

from dtu.db import db


def _snap(ad_id: str, roas: float) -> None:
    with db() as conn:
        conn.execute(
            "INSERT INTO insights_snapshots(ad_id, sim_day, impressions, clicks, ctr, cpm, "
            "spend_cents, conversions, purchase_roas, hook_rate, hold_rate, captured_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (ad_id, 1, 100, 5, 5.0, 8.0, 50, 1, roas, 0.5, 0.5, "2026-05-15T00:00:00+00:00"),
        )


async def test_top_ad_returns_highest_roas(client) -> None:
    _snap("ad_low", 1.2)
    _snap("ad_high", 4.5)
    _snap("ad_mid", 2.0)

    resp = await client.get("/top_ad")
    assert resp.status_code == 200
    assert resp.json() == {"ad_id": "ad_high"}


async def test_top_ad_null_when_empty(client) -> None:
    resp = await client.get("/top_ad")
    assert resp.status_code == 200
    assert resp.json() == {"ad_id": None}
```

- [ ] **Run (fail).** `.venv/bin/python -m pytest tests/dtu/test_top_ad.py -p no:randomly -q`
  Expected: `assert 404 == 200` (route missing) → failures.

- [ ] **Minimal impl.** In `dtu/routes/insights.py`, add the helper and route at the end of the file:
```python
def get_top_performing_ad_id() -> str | None:
    from dtu.db import db

    with db() as conn:
        row = conn.execute(
            "SELECT ad_id FROM insights_snapshots "
            "GROUP BY ad_id ORDER BY AVG(purchase_roas) DESC LIMIT 1"
        ).fetchone()
    return row["ad_id"] if row else None


@router.get("/top_ad")
async def top_ad() -> dict[str, str | None]:
    return {"ad_id": get_top_performing_ad_id()}
```

- [ ] **Run (pass).** Same command → `2 passed`.

- [ ] **Commit.**
```
git add dtu/routes/insights.py tests/dtu/test_top_ad.py
git commit -m "feat(dtu): add GET /top_ad and get_top_performing_ad_id() ranked by ROAS

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 9 — Integration: one of each decision fires per run + full DTU suite green

**Files**
- Test: `tests/dtu/test_destiny_schedule.py` (append integration assertion)

- [ ] **Write failing test.** Append to `tests/dtu/test_destiny_schedule.py`:

```python
import statistics


async def test_destinies_yield_distinct_decision_signals(client) -> None:
    # WINNER -> SCALE signal (high ROAS), LOSER -> KILL signal (low hook/hold).
    await _insert_ad("ad_winner")
    await _insert_ad("ad_loser")
    await client.post(
        "/sim/destiny_schedule",
        json=[{"ad_id": "ad_winner", "destiny": "WINNER"},
              {"ad_id": "ad_loser", "destiny": "LOSER"}],
    )

    from dtu.insights_sampler import sample_insights

    seeds = [{"id": "s", "body_text": "candle cozy", "approx_ctr": 2.0, "approx_roas": 3.0}]
    with db() as conn:
        rows = {
            r["id"]: dict(r)
            for r in conn.execute(
                "SELECT id, lifecycle_state, destiny FROM ads WHERE id IN ('ad_winner','ad_loser')"
            ).fetchall()
        }
        for r in rows.values():
            r["body_text"] = "candle cozy"
            r["image_url"] = "img.jpg"

    win_roas = statistics.mean(
        float(sample_insights(rows["ad_winner"], sim_day=2, seeds=seeds)["purchase_roas"][0]["value"])
        for _ in range(40)
    )
    lose_hook = statistics.mean(
        sample_insights(rows["ad_loser"], sim_day=2, seeds=seeds)["hook_rate"] for _ in range(40)
    )
    win_hook = statistics.mean(
        sample_insights(rows["ad_winner"], sim_day=2, seeds=seeds)["hook_rate"] for _ in range(40)
    )

    assert win_roas > 1.5            # SCALE-worthy
    assert lose_hook < 0.3           # KILL-worthy
    assert win_hook > lose_hook
```

- [ ] **Run (fail first if implemented out of order; here it validates Tasks 4+6).** `.venv/bin/python -m pytest tests/dtu/test_destiny_schedule.py::test_destinies_yield_distinct_decision_signals -p no:randomly -q`
  Expected with all prior tasks done: `1 passed`. If a band assertion trips, the bias centers in `_DESTINY_BIAS` (Task 4) are the single tuning point — adjust `WINNER`/`LOSER` centers, do not change the test bands.

- [ ] **Run full DTU suite (pass).**
```
.venv/bin/python -m pytest tests/dtu/ tests/test_insights_sampler.py tests/test_insights_routes.py tests/test_sim.py tests/test_lifecycle.py tests/test_db.py tests/test_insights_persistence.py -p no:randomly -q
```
  Expected: all pass. (Note per spec §7: the two `tests/image_proxy/test_image_cache.py` failures pre-date P0 and are out of scope.)

- [ ] **Commit.**
```
git add tests/dtu/test_destiny_schedule.py
git commit -m "test(dtu): assert destinies produce distinct KILL/SCALE decision signals

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Self-Review — shared-contracts §3 coverage map

| shared-contracts §3 item | Covered by |
|---|---|
| `insights` response + `insights_snapshots` row gain `hook_rate`, `hold_rate` (float 0–1) | Task 1 (schema), Task 3 (sampler emit), Task 7 (response + persisted row) |
| `GET /{ad_id}/insights` MUST INSERT the computed snapshot every poll | Task 7 (`_persist` on `/{ad_id}/insights` and `/act_{account_id}/insights`) |
| `ads` table gains nullable `destiny TEXT`; enum WINNER/WINNER_2/LOSER/FATIGUE/REJECT/DERIVATIVE/ORGANIC | Task 2 (column + idempotent migration), Task 6 (`VALID_DESTINIES` enum validation) |
| `POST /sim/destiny_schedule` body `[{ad_id, destiny}]` sets destiny per ad | Task 6 |
| `insights_sampler` reads `destiny` to bias beta-CTR / hold-rate / ROAS draws | Task 4 (`_DESTINY_BIAS`, `_biased_rate`, ROAS multiplier) |
| `insights_sampler` forces the `REJECT` review path | Task 5 (`maybe_reject(..., destiny)` + lifecycle call-site) |
| guarantee one of each agent decision (KILL/SCALE/ROTATE/REGEN) fires per run | Task 4 (WINNER→SCALE, LOSER→KILL, FATIGUE→ROTATE), Task 5 (REJECT→REGEN), Task 9 (asserts distinct KILL/SCALE signals) |
| `GET /top_ad` → `{ad_id}` via `get_top_performing_ad_id()` ranked by ROAS | Task 8 |
| Existing routes, lifecycle FSM, `review_feedback`, decision_log unchanged | Tasks 3/4/5/7 are additive; FSM transitions untouched; NULL-destiny `maybe_reject` keeps random behavior (verified by existing `tests/test_lifecycle.py` staying green in Task 5 + Task 9) |
