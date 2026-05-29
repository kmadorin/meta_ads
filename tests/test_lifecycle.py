from __future__ import annotations

import asyncio
import time
from datetime import timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient

from dtu.db import db
from dtu.lifecycle import advance_lifecycle, lifecycle_loop, reset_review_on_creative_change, sim_now


def test_sim_now_advances_by_multiplier() -> None:
    epoch_real = time.time()
    with db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO sim_state(key, value) VALUES(?, ?)",
            ("epoch_real", str(epoch_real)),
        )
        conn.execute(
            "INSERT OR REPLACE INTO sim_state(key, value) VALUES(?, ?)",
            ("multiplier", "4800"),
        )

    t0 = sim_now()
    time.sleep(0.05)
    t1 = sim_now()

    delta = (t1 - t0).total_seconds()
    assert delta > 4800 * 0.04
    assert t0.tzinfo == timezone.utc


def _insert_ad(state: str, entered_minutes_ago: int) -> str:
    now = sim_now()
    entered = (now - timedelta(minutes=entered_minutes_ago)).isoformat()
    with db() as conn:
        conn.execute(
            "INSERT INTO ads("
            "id, account_id, name, adset_id, creative_id, status, review_status, "
            "lifecycle_state, state_entered_at, fingerprint, created_at"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "120200000000001",
                "act_X",
                "a",
                "as1",
                "cr1",
                "ACTIVE",
                "PENDING_REVIEW" if state == "PENDING_REVIEW" else "APPROVED",
                state,
                entered,
                "fp",
                entered,
            ),
        )
    return "120200000000001"


def test_pending_review_to_active_after_30_sim_min(monkeypatch) -> None:
    monkeypatch.setattr("dtu.review_feedback.maybe_reject", lambda _id, rng=None, destiny=None: None)
    _insert_ad("PENDING_REVIEW", entered_minutes_ago=31)

    advance_lifecycle()

    with db() as conn:
        row = conn.execute(
            "SELECT lifecycle_state FROM ads WHERE id='120200000000001'"
        ).fetchone()
    assert row["lifecycle_state"] == "LEARNING"


def test_learning_to_steady_after_24_sim_hours() -> None:
    now = sim_now()
    entered = (now - timedelta(hours=25)).isoformat()
    with db() as conn:
        conn.execute(
            "INSERT INTO ads("
            "id, account_id, name, adset_id, creative_id, status, review_status, "
            "lifecycle_state, state_entered_at, fingerprint, created_at"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "120200000000002",
                "act_X",
                "a",
                "as1",
                "cr1",
                "ACTIVE",
                "APPROVED",
                "LEARNING",
                entered,
                "fp",
                entered,
            ),
        )

    advance_lifecycle()

    with db() as conn:
        row = conn.execute(
            "SELECT lifecycle_state FROM ads WHERE id='120200000000002'"
        ).fetchone()
    assert row["lifecycle_state"] == "STEADY"


def test_steady_to_fatiguing_after_4_sim_days() -> None:
    now = sim_now()
    entered = (now - timedelta(days=5)).isoformat()
    with db() as conn:
        conn.execute(
            "INSERT INTO ads("
            "id, account_id, name, adset_id, creative_id, status, review_status, "
            "lifecycle_state, state_entered_at, fingerprint, created_at"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "120200000000003",
                "act_X",
                "a",
                "as1",
                "cr1",
                "ACTIVE",
                "APPROVED",
                "STEADY",
                entered,
                "fp",
                entered,
            ),
        )

    advance_lifecycle()

    with db() as conn:
        row = conn.execute(
            "SELECT lifecycle_state FROM ads WHERE id='120200000000003'"
        ).fetchone()
    assert row["lifecycle_state"] == "FATIGUING"


async def test_lifecycle_loop_cancellable() -> None:
    task = asyncio.create_task(lifecycle_loop(interval_seconds=0.01))
    await asyncio.sleep(0.05)
    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task


async def test_app_startup_registers_lifecycle_task() -> None:
    from dtu.main import app

    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/sim/time")
            assert response.status_code == 200
            assert getattr(app.state, "lifecycle_task", None) is not None
            assert not app.state.lifecycle_task.done()

    assert app.state.lifecycle_task.cancelled()


def test_reset_review_on_creative_change() -> None:
    now_iso = sim_now().isoformat()
    with db() as conn:
        conn.execute(
            "INSERT INTO ads("
            "id, account_id, name, adset_id, creative_id, status, review_status, "
            "review_feedback, lifecycle_state, state_entered_at, fingerprint, created_at"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "120200000000040",
                "act_X",
                "a",
                "as1",
                "cr_old",
                "PAUSED",
                "REJECTED",
                "low_quality_image",
                "REJECTED",
                now_iso,
                "fp",
                now_iso,
            ),
        )

    reset_review_on_creative_change("120200000000040", new_creative_id="cr_new")

    with db() as conn:
        row = conn.execute(
            "SELECT review_status, review_feedback, lifecycle_state, creative_id "
            "FROM ads WHERE id=?",
            ("120200000000040",),
        ).fetchone()

    assert row["review_status"] == "PENDING_REVIEW"
    assert row["review_feedback"] is None
    assert row["lifecycle_state"] == "PENDING_REVIEW"
    assert row["creative_id"] == "cr_new"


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
