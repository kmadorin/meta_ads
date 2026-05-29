from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends

from dtu.db import get_conn

router = APIRouter()

VALID_DESTINIES = {
    "WINNER", "WINNER_2", "LOSER", "FATIGUE", "REJECT", "DERIVATIVE", "ORGANIC",
}


def _get_value(conn, key: str, default: str) -> str:
    row = conn.execute("SELECT value FROM sim_state WHERE key=?", (key,)).fetchone()
    return str(row["value"]) if row else default


def _set_value(conn, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO sim_state(key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )


def _sim_state(conn) -> tuple[str, int, int]:
    epoch_real = float(_get_value(conn, "epoch_real", str(time.time())))
    multiplier = int(_get_value(conn, "multiplier", "4800"))
    ticked_sim_days = int(_get_value(conn, "ticked_sim_days", "0"))
    elapsed_real = max(0.0, time.time() - epoch_real)
    sim_seconds = int(elapsed_real * multiplier) + (ticked_sim_days * 86400)
    sim_now = datetime.fromtimestamp(epoch_real + sim_seconds, tz=timezone.utc)
    sim_day = sim_seconds // 86400
    return sim_now.isoformat(), sim_day, multiplier


@router.get("/sim/time")
async def get_sim_time(conn=Depends(get_conn)) -> dict[str, Any]:
    now, sim_day, multiplier = _sim_state(conn)
    return {"now": now, "sim_day": sim_day, "multiplier": multiplier}


@router.post("/sim/clock")
async def set_sim_clock(payload: dict[str, Any], conn=Depends(get_conn)) -> dict[str, int]:
    multiplier = int(payload.get("multiplier", 4800))
    _set_value(conn, "multiplier", str(multiplier))
    return {"multiplier": multiplier}


@router.post("/sim/seed")
async def seed_sim(payload: dict[str, Any]) -> dict[str, int]:
    path = Path(str(payload.get("path", "seed/seed_ads.json")))
    if not path.exists():
        return {"loaded": 0}
    data = json.loads(path.read_text())
    return {"loaded": len(data) if isinstance(data, list) else 0}


@router.post("/sim/tick")
async def tick_sim(payload: dict[str, Any], conn=Depends(get_conn)) -> dict[str, int]:
    sim_days = int(payload.get("sim_days", 0))
    current = int(_get_value(conn, "ticked_sim_days", "0"))
    _set_value(conn, "ticked_sim_days", str(current + sim_days))
    return {"advanced_sim_days": sim_days}


@router.post("/sim/destiny_schedule")
async def set_destiny_schedule(
    payload: list[dict[str, Any]], conn=Depends(get_conn)
) -> dict[str, int]:
    from fastapi import HTTPException

    # All-or-nothing: an invalid destiny raises before db() commits, so SQLite
    # rolls back any earlier UPDATEs in this batch (get_conn commits only on
    # clean exit).
    updated = 0
    for entry in payload:
        destiny = str(entry.get("destiny", ""))
        ad_id = str(entry.get("ad_id", ""))
        if destiny not in VALID_DESTINIES:
            raise HTTPException(status_code=400, detail=f"invalid destiny: {destiny}")
        cursor = conn.execute("UPDATE ads SET destiny=? WHERE id=?", (destiny, ad_id))
        updated += cursor.rowcount if cursor.rowcount > 0 else 0
    return {"updated": updated}
