from __future__ import annotations

import asyncio
import time
from datetime import datetime, timedelta, timezone

from dtu import review_feedback
from dtu.db import db, iso_now


def _read_state() -> tuple[float, float]:
    with db() as conn:
        rows = {
            row["key"]: row["value"]
            for row in conn.execute("SELECT key, value FROM sim_state").fetchall()
        }

    epoch_real = float(rows.get("epoch_real", time.time()))
    multiplier = float(rows.get("multiplier", 4800))
    ticked_sim_days = float(rows.get("ticked_sim_days", 0))
    return epoch_real, multiplier, ticked_sim_days


def sim_now() -> datetime:
    epoch_real, multiplier, ticked_sim_days = _read_state()
    real_elapsed = max(0.0, time.time() - epoch_real)
    sim_elapsed = real_elapsed * multiplier + (ticked_sim_days * 86400)
    return datetime.fromtimestamp(epoch_real + sim_elapsed, tz=timezone.utc)


PENDING_TO_ACTIVE = timedelta(minutes=30)
LEARNING_TO_STEADY = timedelta(hours=24)
STEADY_TO_FATIGUING = timedelta(days=4)


def _set_state(
    conn,
    ad_id: str,
    state: str,
    now_iso: str,
    *,
    extra: dict[str, object] | None = None,
) -> None:
    assignments = ["lifecycle_state=?", "state_entered_at=?"]
    values: list[object] = [state, now_iso]
    if extra:
        for key, value in extra.items():
            assignments.append(f"{key}=?")
            values.append(value)
    values.append(ad_id)
    conn.execute(
        f"UPDATE ads SET {', '.join(assignments)} WHERE id=?",
        values,
    )


def advance_lifecycle() -> None:
    now = sim_now()
    now_iso = now.isoformat()
    with db() as conn:
        rows = conn.execute(
            "SELECT id, lifecycle_state, state_entered_at, destiny FROM ads "
            "WHERE lifecycle_state IN ('PENDING_REVIEW', 'ACTIVE', 'LEARNING', 'STEADY')"
        ).fetchall()
        for row in rows:
            entered = datetime.fromisoformat(row["state_entered_at"])
            age = now - entered
            if row["lifecycle_state"] == "PENDING_REVIEW" and age >= PENDING_TO_ACTIVE:
                feedback = review_feedback.maybe_reject(row["id"], destiny=row["destiny"])
                if feedback is not None:
                    _set_state(
                        conn,
                        row["id"],
                        "REJECTED",
                        now_iso,
                        extra={
                            "review_status": "REJECTED",
                            "review_feedback": feedback,
                        },
                    )
                else:
                    _set_state(
                        conn,
                        row["id"],
                        "ACTIVE",
                        now_iso,
                        extra={"review_status": "APPROVED"},
                    )
                    _set_state(conn, row["id"], "LEARNING", now_iso)
            elif row["lifecycle_state"] == "LEARNING" and age >= LEARNING_TO_STEADY:
                _set_state(conn, row["id"], "STEADY", now_iso)
            elif row["lifecycle_state"] == "STEADY" and age >= STEADY_TO_FATIGUING:
                _set_state(conn, row["id"], "FATIGUING", now_iso)


async def lifecycle_loop(interval_seconds: float = 2.0) -> None:
    while True:
        await asyncio.to_thread(advance_lifecycle)
        await asyncio.sleep(interval_seconds)


def reset_review_on_creative_change(ad_id: str, new_creative_id: str) -> None:
    now_iso = iso_now()
    with db() as conn:
        conn.execute(
            "UPDATE ads SET creative_id=?, review_status='PENDING_REVIEW', review_feedback=NULL, "
            "lifecycle_state='PENDING_REVIEW', state_entered_at=? WHERE id=?",
            (new_creative_id, now_iso, ad_id),
        )
