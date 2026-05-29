from __future__ import annotations

import hashlib
import random
import re
from datetime import date
from typing import Iterable

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokens(text: str) -> set[str]:
    return set(_TOKEN_RE.findall((text or "").lower()))


def fingerprint(body_text: str | None, image_url: str | None) -> str:
    payload = f"{body_text or ''}|{image_url or ''}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:16]


def nearest_seed(body_text: str, seeds: Iterable[dict]) -> dict:
    choices = list(seeds)
    if not choices:
        return {"approx_ctr": 1.5, "approx_roas": 2.0}

    query = _tokens(body_text)
    return max(choices, key=lambda seed: len(query & _tokens(seed.get("body_text", ""))))


def sample_insights(
    ad_row: dict,
    sim_day: int,
    seeds: list[dict],
    rng: random.Random | None = None,
) -> dict[str, object]:
    chooser = rng or random.Random()
    seed = nearest_seed(ad_row.get("body_text", ""), seeds)
    seed_ctr = float(seed.get("approx_ctr", 1.5))
    seed_roas = float(seed.get("approx_roas", 2.0))

    alpha = max(1.0, seed_ctr * 12.0)
    beta = max(1.0, 1000.0 - alpha)
    ctr_frac = chooser.betavariate(alpha, beta)
    ctr_pct = ctr_frac * 100.0

    state = ad_row.get("lifecycle_state", "ACTIVE")
    base_impressions = {"LEARNING": 500, "STEADY": 1800, "FATIGUING": 900}.get(state, 200)
    impressions = max(1, int(chooser.gauss(base_impressions, base_impressions * 0.15)))
    clicks = max(0, int(impressions * ctr_frac))
    cpm = chooser.uniform(5.0, 15.0)
    spend_cents = int(impressions / 1000.0 * cpm * 100.0)
    conversions = max(0, int(clicks * chooser.uniform(0.02, 0.08)))
    roas = max(0.0, chooser.lognormvariate(0.0, 0.35)) * seed_roas / 2.71828
    hook_rate = min(1.0, max(0.0, chooser.betavariate(2.0, 3.0)))
    hold_rate = min(1.0, max(0.0, chooser.betavariate(2.0, 4.0)))
    today = date.today().isoformat()

    return {
        "ad_id": ad_row["id"],
        "impressions": str(impressions),
        "clicks": str(clicks),
        "ctr": f"{ctr_pct:.2f}",
        "cpm": f"{cpm:.2f}",
        "spend": f"{spend_cents / 100:.2f}",
        "conversions": [
            {
                "action_type": "offsite_conversion.fb_pixel_purchase",
                "value": str(conversions),
            }
        ],
        "purchase_roas": [{"action_type": "omni_purchase", "value": f"{roas:.2f}"}],
        "hook_rate": round(hook_rate, 4),
        "hold_rate": round(hold_rate, 4),
        "date_start": today,
        "date_stop": today,
    }
