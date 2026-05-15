from __future__ import annotations

import time
from datetime import datetime, timezone

from dtu.db import db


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
