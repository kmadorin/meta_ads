from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

from agent_sdk.config import DECISION_URL, TIMELINE_URL

ACTIONS = {
    "read_brand", "plan", "creative_generated", "creative_rejected", "shipped",
    "sim_advanced", "killed", "scaled", "rotated", "regenerated", "order_seen",
    "topup", "run_complete", "surplus_returned",
}


@dataclass
class Event:
    agent: str
    action: str
    thought: str = ""
    tool_call: str | None = None
    args: dict[str, Any] = field(default_factory=dict)
    result: dict[str, Any] = field(default_factory=dict)
    cost_usdc: float = 0.0
    tx_sig: str | None = None
    asset_preview: str | None = None
    target_id: str | None = None
    ts: str = ""

    def __post_init__(self) -> None:
        if self.action not in ACTIONS:
            raise ValueError(f"unknown action: {self.action}")
        if not self.ts:
            self.ts = datetime.now(timezone.utc).isoformat()

    def to_wire(self) -> dict[str, Any]:
        d = asdict(self)
        if self.target_id and self.action in {
            "shipped",
            "killed",
            "scaled",
            "rotated",
            "regenerated",
            "creative_rejected",
            "creative_generated",
            "order_seen",
        }:
            d["args"].setdefault("ad_id", self.target_id)
        d.pop("target_id", None)
        return d


def _plain_line(ev: Event) -> str:
    tgt = ev.target_id or "-"
    cost = f" ${ev.cost_usdc:.3f}" if ev.cost_usdc else ""
    thought = f" — {ev.thought}" if ev.thought else ""
    return f"[{ev.action}] {tgt}{cost}{thought}"


async def emit_action(ev: Event, http) -> None:
    """Write the §4 event to all three sinks. Sinks fail independently."""
    # Sink 3: stdout (always, first — never lost)
    print(_plain_line(ev), flush=True)

    # Sink 1: dashboard SSE timeline (P6-owned; degrade gracefully)
    try:
        await http.post(TIMELINE_URL, json=ev.to_wire())
    except Exception as exc:  # noqa: BLE001
        print(f"[warn] SSE sink unreachable: {exc}", flush=True)

    # Sink 2: DTU /decision (reasoning is required by the route)
    try:
        await http.post(
            DECISION_URL,
            json={
                "action": ev.action,
                "target_id": ev.target_id,
                "reasoning": ev.thought or f"{ev.action} (no detail)",
            },
        )
    except Exception as exc:  # noqa: BLE001
        print(f"[warn] DTU /decision sink failed: {exc}", flush=True)
