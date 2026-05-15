#!/usr/bin/env bash
# Launch DTU, image proxy, and dashboard in a 3-pane tmux session.
set -euo pipefail

SESSION="creative-roulette"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

cd "$ROOT"

if [[ -f .env ]]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
fi

DTU_PORT="${DTU_PORT:-8000}"
IMAGE_PROXY_PORT="${IMAGE_PROXY_PORT:-8001}"
DASHBOARD_PORT="${DASHBOARD_PORT:-8501}"

if ! command -v tmux >/dev/null 2>&1; then
  echo "tmux not installed. Install tmux or run each service manually:" >&2
  echo "  uvicorn dtu.main:app --port $DTU_PORT" >&2
  echo "  uvicorn image_proxy.main:app --port $IMAGE_PROXY_PORT" >&2
  echo "  streamlit run dashboard/app.py --server.port $DASHBOARD_PORT" >&2
  exit 1
fi

tmux kill-session -t "$SESSION" 2>/dev/null || true
tmux new-session -d -s "$SESSION" -n services \
  "cd '$ROOT' && .venv/bin/uvicorn dtu.main:app --port $DTU_PORT --reload"
tmux split-window -t "$SESSION:services" -h \
  "cd '$ROOT' && .venv/bin/uvicorn image_proxy.main:app --port $IMAGE_PROXY_PORT --reload"
tmux split-window -t "$SESSION:services" -v \
  "cd '$ROOT' && .venv/bin/streamlit run dashboard/app.py --server.port $DASHBOARD_PORT --server.headless true"
tmux select-layout -t "$SESSION:services" tiled

echo "tmux session '$SESSION' launched. Attach with: tmux attach -t $SESSION"
echo "DTU         -> http://localhost:$DTU_PORT"
echo "image_proxy -> http://localhost:$IMAGE_PROXY_PORT"
echo "dashboard   -> http://localhost:$DASHBOARD_PORT"
