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
    choices = list(seeds)
    if not choices:
        return {"approx_ctr": 1.5, "approx_roas": 2.0}

    query = _tokens(body_text)
    return max(choices, key=lambda seed: len(query & _tokens(seed.get("body_text", ""))))
