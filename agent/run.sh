#!/usr/bin/env bash
# Creative Roulette agent launcher.
# Sources .env, then starts Claude Code with the meta-ads MCP stdio server
# wired via .mcp.json, plus our system prompt appended.

set -euo pipefail

# Resolve repo root (this script lives in agent/).
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

# Source environment.
if [[ -f .env ]]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
else
  echo "warning: .env not found at $ROOT/.env" >&2
fi

# Pin model unless caller already set it.
export ANTHROPIC_MODEL="${ANTHROPIC_MODEL:-claude-sonnet-4-6}"

# Sanity-check prereqs.
for var in META_TARGET DTU_BASE_URL DTU_TOKEN; do
  if [[ -z "${!var:-}" ]]; then
    echo "warning: $var not set; relying on .mcp.json env block" >&2
  fi
done

if ! command -v claude >/dev/null 2>&1; then
  echo "error: claude CLI not on PATH" >&2
  exit 1
fi

PROMPT_FILE="$ROOT/agent/system_prompt.md"
if [[ ! -f "$PROMPT_FILE" ]]; then
  echo "error: system prompt missing at $PROMPT_FILE" >&2
  exit 1
fi

echo "Launching Claude Code (model=$ANTHROPIC_MODEL) with .mcp.json"
exec claude \
  --mcp-config "$ROOT/.mcp.json" \
  --append-system-prompt "$(cat "$PROMPT_FILE")" \
  --permission-mode acceptEdits \
  "$@"
