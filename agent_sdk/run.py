from __future__ import annotations

import sys

import anyio
import httpx

from agent_sdk.deps import live_deps
from agent_sdk.loop import outer_loop


async def _main() -> None:
    deps = live_deps()
    async with httpx.AsyncClient(timeout=10) as http:
        await outer_loop(deps, http=http)


if __name__ == "__main__":
    if "--dry-run" in sys.argv:
        print("dry-run: use tests/agent_sdk/test_outer_loop.py for the mocked full run")
        sys.exit(0)
    anyio.run(_main)
