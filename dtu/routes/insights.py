from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException

from dtu.db import get_conn
from dtu.insights_sampler import sample_insights
from dtu.lifecycle import sim_now

router = APIRouter()


def _load_seeds() -> list[dict]:
    path = Path("seed/seed_ads.json")
    if not path.exists():
        return []
    return json.loads(path.read_text())


def _sim_day() -> int:
    return int(sim_now().timestamp() // 86400)


@router.get("/act_{account_id}/insights")
async def get_account_insights(
    account_id: str,
    level: str = "ad",
    conn=Depends(get_conn),
) -> dict[str, object]:
    rows = conn.execute(
        "SELECT ads.id, ads.lifecycle_state, adcreatives.body_text, adcreatives.image_url "
        "FROM ads "
        "LEFT JOIN adcreatives ON adcreatives.id = ads.creative_id "
        "WHERE ads.account_id=?",
        (f"act_{account_id}",),
    ).fetchall()
    sim_day = _sim_day()
    seeds = _load_seeds()
    data = [
        sample_insights(
            {
                "id": row["id"],
                "lifecycle_state": row["lifecycle_state"],
                "body_text": row["body_text"],
                "image_url": row["image_url"],
            },
            sim_day=sim_day,
            seeds=seeds,
        )
        for row in rows
    ]
    return {"data": data, "paging": {"cursors": {"before": "", "after": ""}}}


@router.get("/{ad_id}/insights")
async def get_ad_insights(ad_id: str, conn=Depends(get_conn)) -> dict[str, object]:
    row = conn.execute(
        "SELECT ads.id, ads.lifecycle_state, adcreatives.body_text, adcreatives.image_url "
        "FROM ads "
        "LEFT JOIN adcreatives ON adcreatives.id = ads.creative_id "
        "WHERE ads.id=?",
        (ad_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="ad not found")

    ad = {
        "id": row["id"],
        "lifecycle_state": row["lifecycle_state"],
        "body_text": row["body_text"],
        "image_url": row["image_url"],
    }
    data = sample_insights(ad, sim_day=_sim_day(), seeds=_load_seeds())
    return {"data": [data], "paging": {"cursors": {"before": "", "after": ""}}}
