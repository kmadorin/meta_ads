from __future__ import annotations

import asyncio
import os

# Set by Task 1 probe result: "native" or "subprocess".
# Probe A passed (NATIVE_OK) — claude_agent_sdk honors Claude Code OAuth with no
# ANTHROPIC_API_KEY, so the native query() branch is the default.
MODEL_CLIENT_MODE = os.environ.get("AGENT_MODEL_MODE", "native")


async def _reason_native(system: str, prompt: str, max_turns: int = 1) -> str:
    from claude_agent_sdk import (
        AssistantMessage,
        ClaudeAgentOptions,
        TextBlock,
        query,
    )

    opts = ClaudeAgentOptions(system_prompt=system, max_turns=max_turns, allowed_tools=[])
    out: list[str] = []
    async for msg in query(prompt=prompt, options=opts):
        if isinstance(msg, AssistantMessage):
            for block in msg.content:
                if isinstance(block, TextBlock):
                    out.append(block.text)
    return "".join(out).strip()


async def _reason_subprocess(system: str, prompt: str, max_turns: int = 1) -> str:
    proc = await asyncio.create_subprocess_exec(
        "claude", "-p", prompt,
        "--append-system-prompt", system,
        "--output-format", "text",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"claude -p failed: {stderr.decode()[:200]}")
    return stdout.decode().strip()


async def reason(system: str, prompt: str, max_turns: int = 3) -> str:
    """Single-shot text reasoning for brand inference / plan narration."""
    if MODEL_CLIENT_MODE == "subprocess":
        return await _reason_subprocess(system, prompt, max_turns)
    return await _reason_native(system, prompt, max_turns)
