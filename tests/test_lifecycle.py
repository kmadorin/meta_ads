from __future__ import annotations

import time
from datetime import timezone

from dtu.db import db
from dtu.lifecycle import sim_now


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
