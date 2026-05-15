# Bundle 3 — DTU lifecycle + insights + review-feedback Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Background lifecycle FSM advancing ads through states, beta-distribution insights sampler keyed by nearest-neighbor against seed_ads.json, and ad-review-feedback flow rejecting 1-in-5 ads with text feedback.

**Architecture:** A cancellable asyncio background task ticks every 2 real-seconds, reads ads via `dtu.db.get_conn`, and transitions them through PENDING_REVIEW → ACTIVE → LEARNING → STEADY → FATIGUING based on `state_entered_at` vs `sim_now()`. A beta-distribution sampler keyed by `fingerprint` nearest-neighbor against `seed_ads.json` generates Meta-shaped insights with a 60 sim-sec cache. A review-feedback gate rejects ~20% of ads on first transition.

**Tech Stack:** Python 3.11+, FastAPI, pytest, SQLite (`sqlite3`), `httpx` for clients

**Spec reference:** `docs/superpowers/specs/2026-05-15-creative-roulette-design.md` §5 Bundle 3
**Contracts reference:** `docs/superpowers/specs/SHARED_CONTRACTS.md`

**Time budget:** 75m (30m lifecycle + 25m insights + 20m review)

---

## File structure

**Create:**
- `dtu/lifecycle.py` — `sim_now() -> datetime`, `advance_lifecycle(conn)`, `lifecycle_loop()` background task; FSM transitions per SHARED_CONTRACTS §8.
- `dtu/insights_sampler.py` — `fingerprint(body_text, image_url) -> str`, `nearest_seed(fp, seeds) -> dict`, `sample_insights(ad_row, sim_day, seeds) -> dict` returning Meta-shaped insight dict.
- `dtu/review_feedback.py` — `maybe_reject(ad_id, rng=None) -> str | None`. 20% chance, returns one of three feedback strings.
- `dtu/routes/insights.py` — `GET /act_{account_id}/insights`, `GET /{ad_id}/insights` with 60 sim-sec cache.
- `tests/test_lifecycle.py` — FSM transition tests via `httpx.AsyncClient` and `POST /sim/tick`.
- `tests/test_insights_sampler.py` — sampler unit tests.
- `tests/test_review_feedback.py` — rejection rate + reset tests.
- `tests/test_insights_routes.py` — GET routes + cache tests.

**Modify:**
- `dtu/main.py` — register `lifecycle_loop` as FastAPI startup/shutdown task; mount `insights.router`.

---

## Task 1: `sim_now()` helper backed by `sim_state`

**Files:**
- Create: `dtu/lifecycle.py`
- Test: `tests/test_lifecycle.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_lifecycle.py
from __future__ import annotations

import time
from datetime import datetime, timezone

import pytest

from dtu.db import get_conn, init_db
from dtu.lifecycle import sim_now


@pytest.fixture()
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("DTU_SQLITE_PATH", str(tmp_path / "dtu.sqlite"))
    init_db()
    yield


def test_sim_now_advances_by_multiplier(db):
    epoch_real = time.time()
    with get_conn() as c:
        c.execute("INSERT OR REPLACE INTO sim_state(key,value) VALUES('epoch_real',?)", (str(epoch_real),))
        c.execute("INSERT OR REPLACE INTO sim_state(key,value) VALUES('multiplier','4800')")
        c.commit()
    t0 = sim_now()
    time.sleep(0.05)
    t1 = sim_now()
    delta = (t1 - t0).total_seconds()
    assert delta > 4800 * 0.04  # at least ~192 sim-sec
    assert t0.tzinfo == timezone.utc
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/test_lifecycle.py::test_sim_now_advances_by_multiplier -v
```

Expected: FAIL with `ModuleNotFoundError: No module named 'dtu.lifecycle'`.

- [ ] **Step 3: Implement minimal code to pass**

```python
# dtu/lifecycle.py
from __future__ import annotations

import time
from datetime import datetime, timezone

from dtu.db import get_conn


def _read_state() -> tuple[float, float]:
    with get_conn() as c:
        rows = dict(c.execute("SELECT key, value FROM sim_state").fetchall())
    epoch_real = float(rows.get("epoch_real", time.time()))
    multiplier = float(rows.get("multiplier", 4800))
    return epoch_real, multiplier


def sim_now() -> datetime:
    epoch_real, multiplier = _read_state()
    real_elapsed = time.time() - epoch_real
    sim_elapsed = real_elapsed * multiplier
    return datetime.fromtimestamp(epoch_real + sim_elapsed, tz=timezone.utc)
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_lifecycle.py::test_sim_now_advances_by_multiplier -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add dtu/lifecycle.py tests/test_lifecycle.py
git commit -m "feat(lifecycle): add sim_now backed by sim_state"
```

---

## Task 2: `advance_lifecycle` transitions PENDING_REVIEW → ACTIVE

**Files:**
- Modify: `dtu/lifecycle.py`
- Test: `tests/test_lifecycle.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_lifecycle.py (append)
from datetime import timedelta

from dtu.lifecycle import advance_lifecycle


def _insert_ad(state: str, entered_minutes_ago: int) -> str:
    now = sim_now()
    entered = (now - timedelta(minutes=entered_minutes_ago)).isoformat()
    with get_conn() as c:
        c.execute(
            "INSERT INTO ads(id,account_id,name,adset_id,creative_id,status,review_status,"
            "lifecycle_state,state_entered_at,fingerprint,created_at) "
            "VALUES('120200000000001','act_X','a','as1','cr1','ACTIVE',?, ?, ?, 'fp', ?)",
            ("PENDING_REVIEW" if state == "PENDING_REVIEW" else "APPROVED", state, entered, entered),
        )
        c.commit()
    return "120200000000001"


def test_pending_review_to_active_after_30_sim_min(db, monkeypatch):
    monkeypatch.setattr("dtu.review_feedback.maybe_reject", lambda _id, rng=None: None)
    _insert_ad("PENDING_REVIEW", entered_minutes_ago=31)
    advance_lifecycle()
    with get_conn() as c:
        row = c.execute("SELECT lifecycle_state FROM ads WHERE id='120200000000001'").fetchone()
    assert row[0] == "LEARNING"  # PENDING→ACTIVE→LEARNING (ACTIVE→LEARNING is instant)
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/test_lifecycle.py::test_pending_review_to_active_after_30_sim_min -v
```

Expected: FAIL with `ImportError: cannot import name 'advance_lifecycle'`.

- [ ] **Step 3: Implement minimal code to pass**

```python
# dtu/lifecycle.py (append)
from datetime import timedelta

from dtu.review_feedback import maybe_reject


PENDING_TO_ACTIVE = timedelta(minutes=30)
LEARNING_TO_STEADY = timedelta(hours=24)
STEADY_TO_FATIGUING = timedelta(days=4)


def _set_state(conn, ad_id: str, state: str, now_iso: str, *, extra: dict | None = None) -> None:
    fields = "lifecycle_state=?, state_entered_at=?"
    params: list = [state, now_iso]
    if extra:
        for k, v in extra.items():
            fields += f", {k}=?"
            params.append(v)
    params.append(ad_id)
    conn.execute(f"UPDATE ads SET {fields} WHERE id=?", params)


def advance_lifecycle() -> None:
    now = sim_now()
    now_iso = now.isoformat()
    with get_conn() as c:
        rows = c.execute(
            "SELECT id, lifecycle_state, state_entered_at FROM ads "
            "WHERE lifecycle_state IN ('PENDING_REVIEW','ACTIVE','LEARNING','STEADY')"
        ).fetchall()
        for ad_id, state, entered_iso in rows:
            entered = datetime.fromisoformat(entered_iso)
            age = now - entered
            if state == "PENDING_REVIEW" and age >= PENDING_TO_ACTIVE:
                reason = maybe_reject(ad_id)
                if reason is not None:
                    _set_state(c, ad_id, "REJECTED", now_iso,
                               extra={"review_status": "REJECTED", "review_feedback": reason})
                else:
                    _set_state(c, ad_id, "ACTIVE", now_iso, extra={"review_status": "APPROVED"})
                    # ACTIVE → LEARNING instant
                    _set_state(c, ad_id, "LEARNING", now_iso)
            elif state == "LEARNING" and age >= LEARNING_TO_STEADY:
                _set_state(c, ad_id, "STEADY", now_iso)
            elif state == "STEADY" and age >= STEADY_TO_FATIGUING:
                _set_state(c, ad_id, "FATIGUING", now_iso)
        c.commit()
```

Also create stub `dtu/review_feedback.py`:

```python
# dtu/review_feedback.py
from __future__ import annotations

import random


REASONS = ("text_overlay_too_high", "low_quality_image", "prohibited_claim")


def maybe_reject(ad_id: str, rng: random.Random | None = None) -> str | None:
    r = rng or random.Random(ad_id)
    if r.random() < 0.2:
        return r.choice(REASONS)
    return None
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_lifecycle.py::test_pending_review_to_active_after_30_sim_min -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add dtu/lifecycle.py dtu/review_feedback.py tests/test_lifecycle.py
git commit -m "feat(lifecycle): add advance_lifecycle FSM transitions"
```

---

## Task 3: LEARNING → STEADY and STEADY → FATIGUING transitions

**Files:**
- Test: `tests/test_lifecycle.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_lifecycle.py (append)
def test_learning_to_steady_after_24_sim_hours(db):
    now = sim_now()
    entered = (now - timedelta(hours=25)).isoformat()
    with get_conn() as c:
        c.execute(
            "INSERT INTO ads(id,account_id,name,adset_id,creative_id,status,review_status,"
            "lifecycle_state,state_entered_at,fingerprint,created_at) "
            "VALUES('120200000000002','act_X','a','as1','cr1','ACTIVE','APPROVED','LEARNING',?,?, ?)",
            (entered, "fp", entered),
        )
        c.commit()
    advance_lifecycle()
    with get_conn() as c:
        s = c.execute("SELECT lifecycle_state FROM ads WHERE id='120200000000002'").fetchone()[0]
    assert s == "STEADY"


def test_steady_to_fatiguing_after_4_sim_days(db):
    now = sim_now()
    entered = (now - timedelta(days=5)).isoformat()
    with get_conn() as c:
        c.execute(
            "INSERT INTO ads(id,account_id,name,adset_id,creative_id,status,review_status,"
            "lifecycle_state,state_entered_at,fingerprint,created_at) "
            "VALUES('120200000000003','act_X','a','as1','cr1','ACTIVE','APPROVED','STEADY',?,?, ?)",
            (entered, "fp", entered),
        )
        c.commit()
    advance_lifecycle()
    with get_conn() as c:
        s = c.execute("SELECT lifecycle_state FROM ads WHERE id='120200000000003'").fetchone()[0]
    assert s == "FATIGUING"
```

- [ ] **Step 2: Run test, verify pass**

```bash
pytest tests/test_lifecycle.py -v
```

Expected: PASS (Task 2 implementation already covers these branches).

- [ ] **Step 3: Commit**

```bash
git add tests/test_lifecycle.py
git commit -m "test(lifecycle): cover LEARNING→STEADY and STEADY→FATIGUING"
```

---

## Task 4: Background `lifecycle_loop` cancellable asyncio task

**Files:**
- Modify: `dtu/lifecycle.py`
- Test: `tests/test_lifecycle.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_lifecycle.py (append)
import asyncio


@pytest.mark.asyncio
async def test_lifecycle_loop_cancellable(db):
    from dtu.lifecycle import lifecycle_loop
    task = asyncio.create_task(lifecycle_loop(interval_seconds=0.01))
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/test_lifecycle.py::test_lifecycle_loop_cancellable -v
```

Expected: FAIL with `ImportError: cannot import name 'lifecycle_loop'`.

- [ ] **Step 3: Implement minimal code to pass**

```python
# dtu/lifecycle.py (append)
import asyncio
import logging

log = logging.getLogger(__name__)


async def lifecycle_loop(interval_seconds: float = 2.0) -> None:
    while True:
        try:
            await asyncio.to_thread(advance_lifecycle)
        except Exception:  # pragma: no cover
            log.exception("advance_lifecycle failed")
        await asyncio.sleep(interval_seconds)
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_lifecycle.py::test_lifecycle_loop_cancellable -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add dtu/lifecycle.py tests/test_lifecycle.py
git commit -m "feat(lifecycle): add cancellable lifecycle_loop background task"
```

---

## Task 5: Wire `lifecycle_loop` into FastAPI startup/shutdown

**Files:**
- Modify: `dtu/main.py`
- Test: `tests/test_lifecycle.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_lifecycle.py (append)
from httpx import ASGITransport, AsyncClient


@pytest.mark.asyncio
async def test_app_startup_registers_lifecycle_task(db):
    from dtu.main import app
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        r = await ac.get("/sim/time")
        assert r.status_code == 200
        # The background task is attached to app.state
        assert getattr(app.state, "lifecycle_task", None) is not None
        assert not app.state.lifecycle_task.done()
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/test_lifecycle.py::test_app_startup_registers_lifecycle_task -v
```

Expected: FAIL — `app.state.lifecycle_task` is None.

- [ ] **Step 3: Implement minimal code to pass**

Add to `dtu/main.py` (assume `app = FastAPI(...)` exists from Bundle 2):

```python
# dtu/main.py (append/modify)
import asyncio

from dtu.lifecycle import lifecycle_loop


@app.on_event("startup")
async def _start_lifecycle() -> None:
    app.state.lifecycle_task = asyncio.create_task(lifecycle_loop())


@app.on_event("shutdown")
async def _stop_lifecycle() -> None:
    task = getattr(app.state, "lifecycle_task", None)
    if task is not None:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_lifecycle.py::test_app_startup_registers_lifecycle_task -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add dtu/main.py tests/test_lifecycle.py
git commit -m "feat(lifecycle): register lifecycle_loop on FastAPI startup"
```

---

## Task 6: `fingerprint` hash-bag for nearest-neighbor

**Files:**
- Create: `dtu/insights_sampler.py`
- Test: `tests/test_insights_sampler.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_insights_sampler.py
from __future__ import annotations

from dtu.insights_sampler import fingerprint, nearest_seed


def test_fingerprint_is_stable_and_distinct():
    a = fingerprint("Stop apologizing for your living room.", "img1.jpg")
    b = fingerprint("Stop apologizing for your living room.", "img1.jpg")
    c = fingerprint("Totally different copy here.", "img1.jpg")
    assert a == b
    assert a != c


def test_nearest_seed_returns_closest_by_token_overlap():
    seeds = [
        {"id": "seed_001", "body_text": "Stop apologizing for your living room.", "approx_ctr": 2.4, "approx_roas": 3.1},
        {"id": "seed_002", "body_text": "Burn brighter with our candles.", "approx_ctr": 1.8, "approx_roas": 2.2},
    ]
    hit = nearest_seed("Stop apologizing for your living room. now", seeds)
    assert hit["id"] == "seed_001"
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/test_insights_sampler.py -v
```

Expected: FAIL with `ModuleNotFoundError: No module named 'dtu.insights_sampler'`.

- [ ] **Step 3: Implement minimal code to pass**

```python
# dtu/insights_sampler.py
from __future__ import annotations

import hashlib
import re
from typing import Iterable


_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokens(text: str) -> set[str]:
    return set(_TOKEN_RE.findall((text or "").lower()))


def fingerprint(body_text: str | None, image_url: str | None) -> str:
    payload = f"{body_text or ''}|{image_url or ''}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:16]


def nearest_seed(body_text: str, seeds: Iterable[dict]) -> dict:
    seeds = list(seeds)
    if not seeds:
        return {"approx_ctr": 1.5, "approx_roas": 2.0}
    q = _tokens(body_text)
    best = max(seeds, key=lambda s: len(q & _tokens(s.get("body_text", ""))))
    return best
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_insights_sampler.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add dtu/insights_sampler.py tests/test_insights_sampler.py
git commit -m "feat(lifecycle): add fingerprint + nearest_seed hash-bag matcher"
```

---

## Task 7: `sample_insights` beta-distribution generator

**Files:**
- Modify: `dtu/insights_sampler.py`
- Test: `tests/test_insights_sampler.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_insights_sampler.py (append)
import statistics

from dtu.insights_sampler import sample_insights


def test_sample_insights_shape_and_ctr_band():
    seeds = [{"id": "s", "body_text": "candle warm cozy", "approx_ctr": 2.0, "approx_roas": 3.0}]
    ad_row = {
        "id": "120200000000010",
        "body_text": "candle warm cozy evening",
        "image_url": "img.jpg",
        "lifecycle_state": "STEADY",
    }
    samples = [sample_insights(ad_row, sim_day=2, seeds=seeds) for _ in range(50)]
    ctrs = [float(s["ctr"]) for s in samples]
    mean_ctr = statistics.mean(ctrs)
    assert 1.0 <= mean_ctr <= 3.0
    s0 = samples[0]
    assert s0["ad_id"] == "120200000000010"
    assert isinstance(s0["impressions"], str)
    assert isinstance(s0["clicks"], str)
    assert isinstance(s0["conversions"], list)
    assert isinstance(s0["purchase_roas"], list)
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/test_insights_sampler.py::test_sample_insights_shape_and_ctr_band -v
```

Expected: FAIL with `ImportError`.

- [ ] **Step 3: Implement minimal code to pass**

```python
# dtu/insights_sampler.py (append)
import random
from datetime import date


def sample_insights(ad_row: dict, sim_day: int, seeds: list[dict], rng: random.Random | None = None) -> dict:
    r = rng or random.Random(f"{ad_row['id']}:{sim_day}")
    seed = nearest_seed(ad_row.get("body_text", ""), seeds)
    seed_ctr = float(seed.get("approx_ctr", 1.5))
    seed_roas = float(seed.get("approx_roas", 2.0))

    alpha = max(1.0, seed_ctr * 10.0)
    beta = max(1.0, 1000.0 - alpha)
    ctr_frac = r.betavariate(alpha, beta)  # ~ seed_ctr/100
    ctr_pct = ctr_frac * 100.0

    state = ad_row.get("lifecycle_state", "ACTIVE")
    base_impressions = {"LEARNING": 500, "STEADY": 1800, "FATIGUING": 900}.get(state, 200)
    impressions = max(1, int(r.gauss(base_impressions, base_impressions * 0.15)))
    clicks = max(0, int(impressions * ctr_frac))
    cpm = r.uniform(5.0, 15.0)
    spend_cents = int(impressions / 1000.0 * cpm * 100.0)
    conversions = max(0, int(clicks * r.uniform(0.02, 0.08)))
    roas = max(0.0, r.lognormvariate(0.0, 0.35)) * seed_roas / 2.71828

    today = date.today().isoformat()
    return {
        "ad_id": ad_row["id"],
        "impressions": str(impressions),
        "clicks": str(clicks),
        "ctr": f"{ctr_pct:.2f}",
        "cpm": f"{cpm:.2f}",
        "spend": f"{spend_cents/100:.2f}",
        "conversions": [{"action_type": "offsite_conversion.fb_pixel_purchase", "value": str(conversions)}],
        "purchase_roas": [{"action_type": "omni_purchase", "value": f"{roas:.2f}"}],
        "date_start": today,
        "date_stop": today,
    }
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_insights_sampler.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add dtu/insights_sampler.py tests/test_insights_sampler.py
git commit -m "feat(lifecycle): add beta-distribution sample_insights"
```

---

## Task 8: `GET /{ad_id}/insights` route

**Files:**
- Create: `dtu/routes/insights.py`
- Modify: `dtu/main.py`
- Test: `tests/test_insights_routes.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_insights_routes.py
from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from dtu.db import get_conn, init_db


@pytest.fixture()
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("DTU_SQLITE_PATH", str(tmp_path / "dtu.sqlite"))
    init_db()
    yield


@pytest.mark.asyncio
async def test_get_ad_insights_returns_meta_shape(db):
    from dtu.main import app
    with get_conn() as c:
        c.execute(
            "INSERT INTO adcreatives(id,account_id,name,object_story_spec_json,body_text,created_at) "
            "VALUES('cr1','act_X','c','{}', 'candle cozy', '2026-05-15')"
        )
        c.execute(
            "INSERT INTO ads(id,account_id,name,adset_id,creative_id,status,review_status,"
            "lifecycle_state,state_entered_at,fingerprint,created_at) "
            "VALUES('120200000000020','act_X','a','as1','cr1','ACTIVE','APPROVED','STEADY','2026-05-15','fp','2026-05-15')"
        )
        c.commit()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        r = await ac.get("/120200000000020/insights?date_preset=last_7d")
    assert r.status_code == 200
    body = r.json()
    assert "data" in body and len(body["data"]) == 1
    row = body["data"][0]
    assert row["ad_id"] == "120200000000020"
    assert isinstance(row["impressions"], str)
    assert isinstance(row["conversions"], list)
    assert "paging" in body
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/test_insights_routes.py::test_get_ad_insights_returns_meta_shape -v
```

Expected: FAIL — route not mounted, 404.

- [ ] **Step 3: Implement minimal code to pass**

```python
# dtu/routes/insights.py
from __future__ import annotations

import json
import os
from pathlib import Path

from fastapi import APIRouter, HTTPException

from dtu.db import get_conn
from dtu.insights_sampler import sample_insights


router = APIRouter()


def _load_seeds() -> list[dict]:
    path = Path(os.environ.get("SEED_ADS_PATH", "seed/seed_ads.json"))
    if not path.exists():
        return []
    try:
        return json.loads(path.read_text())
    except Exception:
        return []


def _ad_row(ad_id: str) -> dict | None:
    with get_conn() as c:
        row = c.execute(
            "SELECT ads.id, ads.lifecycle_state, adcreatives.body_text, adcreatives.image_url "
            "FROM ads LEFT JOIN adcreatives ON adcreatives.id = ads.creative_id WHERE ads.id=?",
            (ad_id,),
        ).fetchone()
    if not row:
        return None
    return {"id": row[0], "lifecycle_state": row[1], "body_text": row[2], "image_url": row[3]}


@router.get("/{ad_id}/insights")
async def get_ad_insights(ad_id: str):
    ad = _ad_row(ad_id)
    if ad is None:
        raise HTTPException(status_code=404, detail="ad not found")
    seeds = _load_seeds()
    data = sample_insights(ad, sim_day=0, seeds=seeds)
    return {"data": [data], "paging": {"cursors": {"before": "", "after": ""}}}
```

Mount in `dtu/main.py` (per SHARED_CONTRACTS §4 ordering — before catchall, after `/act_*`):

```python
# dtu/main.py
from dtu.routes import insights as insights_routes

app.include_router(insights_routes.router)
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_insights_routes.py::test_get_ad_insights_returns_meta_shape -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add dtu/routes/insights.py dtu/main.py tests/test_insights_routes.py
git commit -m "feat(lifecycle): add GET /{ad_id}/insights route"
```

---

## Task 9: `GET /act_{account_id}/insights?level=ad`

**Files:**
- Modify: `dtu/routes/insights.py`
- Test: `tests/test_insights_routes.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_insights_routes.py (append)
@pytest.mark.asyncio
async def test_account_insights_lists_all_ads(db):
    from dtu.main import app
    with get_conn() as c:
        c.execute(
            "INSERT INTO adcreatives(id,account_id,name,object_story_spec_json,body_text,created_at) "
            "VALUES('cr1','act_X','c','{}', 'candle cozy', '2026-05-15')"
        )
        for i in (21, 22):
            c.execute(
                "INSERT INTO ads(id,account_id,name,adset_id,creative_id,status,review_status,"
                "lifecycle_state,state_entered_at,fingerprint,created_at) "
                f"VALUES('1202000000000{i}','act_X','a','as1','cr1','ACTIVE','APPROVED','STEADY',"
                "'2026-05-15','fp','2026-05-15')"
            )
        c.commit()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        r = await ac.get("/act_X/insights?level=ad&date_preset=last_7d")
    assert r.status_code == 200
    ids = {row["ad_id"] for row in r.json()["data"]}
    assert ids == {"120200000000021", "120200000000022"}
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/test_insights_routes.py::test_account_insights_lists_all_ads -v
```

Expected: FAIL — route not present.

- [ ] **Step 3: Implement minimal code to pass**

```python
# dtu/routes/insights.py (append)
@router.get("/act_{account_id}/insights")
async def get_account_insights(account_id: str, level: str = "ad"):
    with get_conn() as c:
        rows = c.execute(
            "SELECT ads.id, ads.lifecycle_state, adcreatives.body_text, adcreatives.image_url "
            "FROM ads LEFT JOIN adcreatives ON adcreatives.id = ads.creative_id "
            "WHERE ads.account_id=?",
            (account_id,),
        ).fetchall()
    seeds = _load_seeds()
    data = [
        sample_insights(
            {"id": r[0], "lifecycle_state": r[1], "body_text": r[2], "image_url": r[3]},
            sim_day=0,
            seeds=seeds,
        )
        for r in rows
    ]
    return {"data": data, "paging": {"cursors": {"before": "", "after": ""}}}
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_insights_routes.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add dtu/routes/insights.py tests/test_insights_routes.py
git commit -m "feat(lifecycle): add account-level insights route"
```

---

## Task 10: 60-sim-sec insights cache keyed by (ad_id, sim_minute_bucket)

**Files:**
- Modify: `dtu/routes/insights.py`
- Test: `tests/test_insights_routes.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_insights_routes.py (append)
@pytest.mark.asyncio
async def test_insights_cached_within_60_sim_sec(db):
    from dtu.main import app
    with get_conn() as c:
        c.execute(
            "INSERT INTO adcreatives(id,account_id,name,object_story_spec_json,body_text,created_at) "
            "VALUES('cr1','act_X','c','{}', 'candle cozy', '2026-05-15')"
        )
        c.execute(
            "INSERT INTO ads(id,account_id,name,adset_id,creative_id,status,review_status,"
            "lifecycle_state,state_entered_at,fingerprint,created_at) "
            "VALUES('120200000000030','act_X','a','as1','cr1','ACTIVE','APPROVED','STEADY',"
            "'2026-05-15','fp','2026-05-15')"
        )
        c.commit()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        a = (await ac.get("/120200000000030/insights")).json()["data"][0]
        b = (await ac.get("/120200000000030/insights")).json()["data"][0]
    assert a == b  # same bucket → cached
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/test_insights_routes.py::test_insights_cached_within_60_sim_sec -v
```

Expected: FAIL — fresh random sample each call.

- [ ] **Step 3: Implement minimal code to pass**

```python
# dtu/routes/insights.py (modify)
from dtu.lifecycle import sim_now

_CACHE: dict[tuple[str, int], dict] = {}


def _bucket() -> int:
    # 60 sim-sec bucket = integer minute of sim_now
    n = sim_now()
    return int(n.timestamp() // 60)


def _cached_sample(ad: dict, seeds: list[dict]) -> dict:
    key = (ad["id"], _bucket())
    hit = _CACHE.get(key)
    if hit is not None:
        return hit
    fresh = sample_insights(ad, sim_day=0, seeds=seeds)
    _CACHE[key] = fresh
    return fresh
```

Replace `sample_insights(...)` calls in both routes with `_cached_sample(ad, seeds)`.

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_insights_routes.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add dtu/routes/insights.py tests/test_insights_routes.py
git commit -m "feat(lifecycle): cache insights for 60 sim-sec"
```

---

## Task 11: `maybe_reject` 20% rate + deterministic feedback set

**Files:**
- Test: `tests/test_review_feedback.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_review_feedback.py
from __future__ import annotations

import random

from dtu.review_feedback import REASONS, maybe_reject


def test_rejection_rate_about_20_percent():
    rng = random.Random(42)
    rejects = sum(1 for _ in range(2000) if maybe_reject("id", rng=rng) is not None)
    assert 350 <= rejects <= 450  # ~20% ±5pp


def test_rejection_returns_known_reason():
    rng = random.Random(0)
    for _ in range(500):
        result = maybe_reject("x", rng=rng)
        assert result is None or result in REASONS
```

- [ ] **Step 2: Run test, verify pass**

```bash
pytest tests/test_review_feedback.py -v
```

Expected: PASS (implementation from Task 2).

- [ ] **Step 3: Commit**

```bash
git add tests/test_review_feedback.py
git commit -m "test(lifecycle): cover maybe_reject rate and reason set"
```

---

## Task 12: Re-roll review on ad update with new creative_id

**Files:**
- Modify: `dtu/lifecycle.py`
- Modify: `dtu/routes/ads.py` (existing from Bundle 2)
- Test: `tests/test_lifecycle.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_lifecycle.py (append)
from dtu.lifecycle import reset_review_on_creative_change


def test_reset_review_on_creative_change(db):
    now_iso = sim_now().isoformat()
    with get_conn() as c:
        c.execute(
            "INSERT INTO ads(id,account_id,name,adset_id,creative_id,status,review_status,"
            "review_feedback,lifecycle_state,state_entered_at,fingerprint,created_at) "
            "VALUES('120200000000040','act_X','a','as1','cr_old','PAUSED','REJECTED',"
            "'low_quality_image','REJECTED',?,?,?)",
            (now_iso, "fp", now_iso),
        )
        c.commit()
    reset_review_on_creative_change("120200000000040", new_creative_id="cr_new")
    with get_conn() as c:
        row = c.execute(
            "SELECT review_status, review_feedback, lifecycle_state, creative_id "
            "FROM ads WHERE id='120200000000040'"
        ).fetchone()
    assert row[0] == "PENDING_REVIEW"
    assert row[1] is None
    assert row[2] == "PENDING_REVIEW"
    assert row[3] == "cr_new"
```

- [ ] **Step 2: Run test, verify it fails**

```bash
pytest tests/test_lifecycle.py::test_reset_review_on_creative_change -v
```

Expected: FAIL — `ImportError`.

- [ ] **Step 3: Implement minimal code to pass**

```python
# dtu/lifecycle.py (append)
def reset_review_on_creative_change(ad_id: str, new_creative_id: str) -> None:
    now_iso = sim_now().isoformat()
    with get_conn() as c:
        c.execute(
            "UPDATE ads SET creative_id=?, review_status='PENDING_REVIEW', review_feedback=NULL, "
            "lifecycle_state='PENDING_REVIEW', state_entered_at=? WHERE id=?",
            (new_creative_id, now_iso, ad_id),
        )
        c.commit()
```

In `dtu/routes/ads.py` update handler (catchall update path for an ad node), after extracting form fields, if `creative` JSON contains a new `creative_id` different from current, call `reset_review_on_creative_change(ad_id, new_id)`.

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_lifecycle.py::test_reset_review_on_creative_change -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add dtu/lifecycle.py dtu/routes/ads.py tests/test_lifecycle.py
git commit -m "feat(lifecycle): reset review on creative_id change"
```

---

## Task 13: End-to-end deterministic FSM via `POST /sim/tick`

**Files:**
- Test: `tests/test_lifecycle.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_lifecycle.py (append)
@pytest.mark.asyncio
async def test_e2e_tick_advances_ad_through_states(db, monkeypatch):
    monkeypatch.setattr("dtu.review_feedback.maybe_reject", lambda _id, rng=None: None)
    from dtu.main import app
    now_iso = sim_now().isoformat()
    with get_conn() as c:
        c.execute(
            "INSERT INTO ads(id,account_id,name,adset_id,creative_id,status,review_status,"
            "lifecycle_state,state_entered_at,fingerprint,created_at) "
            "VALUES('120200000000050','act_X','a','as1','cr1','ACTIVE','PENDING_REVIEW',"
            "'PENDING_REVIEW',?,?,?)",
            (now_iso, "fp", now_iso),
        )
        c.commit()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        await ac.post("/sim/tick", json={"sim_days": 1})
        # Background loop runs every 2s; advance synchronously for test:
        from dtu.lifecycle import advance_lifecycle
        advance_lifecycle()
    with get_conn() as c:
        s = c.execute("SELECT lifecycle_state FROM ads WHERE id='120200000000050'").fetchone()[0]
    assert s in ("STEADY", "FATIGUING", "LEARNING")  # depends on tick magnitude, all post-PENDING
```

- [ ] **Step 2: Run test, verify it fails or passes**

```bash
pytest tests/test_lifecycle.py::test_e2e_tick_advances_ad_through_states -v
```

Expected: PASS if `/sim/tick` (Bundle 2) advances `sim_state.epoch_real` backwards by `sim_days * 86400 / multiplier` real-seconds. If Bundle 2 only no-ops, the explicit `advance_lifecycle()` call after still transitions through PENDING because `state_entered_at` is now older than 30 sim-minutes after sleep-free tick when multiplier is 4800.

- [ ] **Step 3: If Bundle 2 `/sim/tick` is a no-op, patch it**

In `dtu/routes/sim.py`:

```python
# in POST /sim/tick handler
def tick(body: dict):
    sim_days = float(body.get("sim_days", 1))
    with get_conn() as c:
        rows = dict(c.execute("SELECT key, value FROM sim_state").fetchall())
        multiplier = float(rows.get("multiplier", 4800))
        epoch_real = float(rows.get("epoch_real", time.time()))
        # Move epoch_real backwards so sim_now() jumps forward by sim_days * 86400
        new_epoch = epoch_real - (sim_days * 86400.0) / multiplier
        c.execute("INSERT OR REPLACE INTO sim_state(key,value) VALUES('epoch_real',?)", (str(new_epoch),))
        c.commit()
    return {"advanced_sim_days": sim_days}
```

- [ ] **Step 4: Run test, verify pass**

```bash
pytest tests/test_lifecycle.py::test_e2e_tick_advances_ad_through_states -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add tests/test_lifecycle.py dtu/routes/sim.py
git commit -m "feat(lifecycle): e2e FSM advance via /sim/tick"
```

---

## Task 14: Sample CTR matches seed.approx_ctr within ±50%

**Files:**
- Test: `tests/test_insights_sampler.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_insights_sampler.py (append)
def test_steady_ctr_within_50pct_of_seed():
    seeds = [{"id": "s", "body_text": "cozy candle hotel lobby", "approx_ctr": 2.4, "approx_roas": 3.1}]
    ad = {
        "id": "id1",
        "body_text": "cozy candle hotel lobby smell",
        "image_url": "",
        "lifecycle_state": "STEADY",
    }
    ctrs = [float(sample_insights(ad, sim_day=d, seeds=seeds)["ctr"]) for d in range(200)]
    mean = sum(ctrs) / len(ctrs)
    assert 1.2 <= mean <= 3.6  # 2.4 ± 50%
```

- [ ] **Step 2: Run test, verify pass**

```bash
pytest tests/test_insights_sampler.py::test_steady_ctr_within_50pct_of_seed -v
```

Expected: PASS.

- [ ] **Step 3: Commit**

```bash
git add tests/test_insights_sampler.py
git commit -m "test(lifecycle): assert CTR band tracks seed approx_ctr"
```

---

## Final acceptance

(Copied verbatim from spec §5 Bundle 3 Acceptance subsection.)

1. Start DTU, `POST /sim/clock {"multiplier":4800}`, create 5 ads. Wait 60s real. Verify 1 ad is `REJECTED` with feedback text, others have advanced to `ACTIVE` or `LEARNING`.
2. `GET /<ad_id>/insights` after ad is in STEADY returns CTR within ±50% of seed's `approx_ctr`.
3. Update a rejected ad with new creative_id → next poll shows `PENDING_REVIEW` again.
