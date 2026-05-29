from __future__ import annotations

import pytest

from agent_sdk.events import Event, emit_action


class FakeResp:
    status_code = 200


class FakeHTTP:
    def __init__(self):
        self.posts = []

    async def post(self, url, json=None, **kw):
        self.posts.append((url, json))
        return FakeResp()


@pytest.mark.asyncio
async def test_emit_action_writes_three_sinks(capsys):
    http = FakeHTTP()
    ev = Event(
        agent="ads-manager",
        action="killed",
        thought="hook_rate 0.18 below threshold after LEARNING",
        tool_call="update_ad",
        args={"ad_id": "ad_1", "status": "PAUSED"},
        result={"ok": True},
        target_id="ad_1",
    )
    await emit_action(ev, http=http)

    urls = [u for u, _ in http.posts]
    # Sink 1: dashboard SSE timeline
    assert any("/api/timeline" in u for u in urls)
    # Sink 2: DTU /decision
    decision_posts = [(u, b) for u, b in http.posts if u.endswith("/decision")]
    assert decision_posts, "DTU /decision not posted"
    _, body = decision_posts[0]
    assert body["action"] == "killed"
    assert body["target_id"] == "ad_1"
    assert body["reasoning"]  # required by route, must be non-empty
    # Sink 3: stdout plain-english line
    out = capsys.readouterr().out
    assert "killed" in out and "ad_1" in out


def test_event_to_wire_preserves_target_id_as_args_ad_id():
    ev = Event(
        agent="ads-manager",
        action="scaled",
        thought="scale winner",
        target_id="ad_1",
    )

    body = ev.to_wire()

    assert "target_id" not in body
    assert body["args"]["ad_id"] == "ad_1"


@pytest.mark.asyncio
async def test_emit_action_survives_sse_failure(capsys):
    class FlakyHTTP(FakeHTTP):
        async def post(self, url, json=None, **kw):
            if "/api/timeline" in url:
                raise ConnectionError("dashboard down")
            return await super().post(url, json=json, **kw)

    http = FlakyHTTP()
    ev = Event(agent="ads-manager", action="plan", thought="t", target_id=None)
    await emit_action(ev, http=http)  # must not raise
    # DTU still got the event despite SSE failure
    assert any(u.endswith("/decision") for u, _ in http.posts)
