#!/usr/bin/env bash
# Launch DTU, image proxy, and dashboard in a 3-pane tmux session.
# Fall back to background processes when tmux is unavailable or unusable.
set -euo pipefail

SESSION="creative-roulette"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TMUX_TMPDIR="${TMUX_TMPDIR:-$ROOT/.tmux}"
TMUX_SOCKET="$TMUX_TMPDIR/default"
RUN_DIR="$ROOT/.run"

cd "$ROOT"

mkdir -p "$TMUX_TMPDIR"
mkdir -p "$RUN_DIR"

if [[ -f .env ]]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
fi

DTU_PORT="${DTU_PORT:-8000}"
IMAGE_PROXY_PORT="${IMAGE_PROXY_PORT:-8001}"
DASHBOARD_PORT="${DASHBOARD_PORT:-8501}"
SHOPIFY_PORT="${SHOPIFY_PORT:-8002}"

resolve_bin() {
  local name="$1"
  if [[ -x "$ROOT/.venv/bin/$name" ]]; then
    echo "$ROOT/.venv/bin/$name"
    return 0
  fi
  command -v "$name"
}

stop_pidfile() {
  local pidfile="$1"
  if [[ -f "$pidfile" ]]; then
    local pid
    pid="$(cat "$pidfile")"
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
      kill "$pid" 2>/dev/null || true
      wait "$pid" 2>/dev/null || true
    fi
    rm -f "$pidfile"
  fi
}

start_background() {
  local uvicorn_bin streamlit_bin
  uvicorn_bin="$(resolve_bin uvicorn)"
  streamlit_bin="$(resolve_bin streamlit)"

  stop_pidfile "$RUN_DIR/dtu.pid"
  stop_pidfile "$RUN_DIR/inference_proxy.pid"
  stop_pidfile "$RUN_DIR/shopify.pid"
  stop_pidfile "$RUN_DIR/dashboard.pid"

  PYTHONPATH="$ROOT" nohup "$uvicorn_bin" dtu.main:app --port "$DTU_PORT" >"$RUN_DIR/dtu.log" 2>&1 &
  echo "$!" >"$RUN_DIR/dtu.pid"

  PYTHONPATH="$ROOT" nohup "$uvicorn_bin" inference_proxy.main:app --port "$IMAGE_PROXY_PORT" >"$RUN_DIR/inference_proxy.log" 2>&1 &
  echo "$!" >"$RUN_DIR/inference_proxy.pid"

  PYTHONPATH="$ROOT" nohup "$uvicorn_bin" shopify_dtu.main:app --port "$SHOPIFY_PORT" >"$RUN_DIR/shopify.log" 2>&1 &
  echo "$!" >"$RUN_DIR/shopify.pid"

  PYTHONPATH="$ROOT" nohup "$streamlit_bin" run dashboard/app.py --server.port "$DASHBOARD_PORT" --server.headless true >"$RUN_DIR/dashboard.log" 2>&1 &
  echo "$!" >"$RUN_DIR/dashboard.pid"

  echo "services launched in background"
}

start_tmux() {
  local tmux_cmd
  tmux_cmd="$(command -v tmux)"
  "$tmux_cmd" -S "$TMUX_SOCKET" kill-session -t "$SESSION" 2>/dev/null || true
  "$tmux_cmd" -S "$TMUX_SOCKET" new-session -d -s "$SESSION" -n services \
    "cd '$ROOT' && PYTHONPATH='$ROOT' $(resolve_bin uvicorn) dtu.main:app --port $DTU_PORT" || return 1
  "$tmux_cmd" -S "$TMUX_SOCKET" split-window -t "$SESSION:services" -h \
    "cd '$ROOT' && PYTHONPATH='$ROOT' $(resolve_bin uvicorn) inference_proxy.main:app --port $IMAGE_PROXY_PORT" || return 1
  "$tmux_cmd" -S "$TMUX_SOCKET" split-window -t "$SESSION:services" -v \
    "cd '$ROOT' && PYTHONPATH='$ROOT' $(resolve_bin uvicorn) shopify_dtu.main:app --port $SHOPIFY_PORT" || return 1
  "$tmux_cmd" -S "$TMUX_SOCKET" split-window -t "$SESSION:services" -v \
    "cd '$ROOT' && PYTHONPATH='$ROOT' $(resolve_bin streamlit) run dashboard/app.py --server.port $DASHBOARD_PORT --server.headless true" || return 1
  "$tmux_cmd" -S "$TMUX_SOCKET" select-layout -t "$SESSION:services" tiled || return 1
  echo "tmux session '$SESSION' launched. Attach with: tmux -S $TMUX_SOCKET attach -t $SESSION"
}

if command -v tmux >/dev/null 2>&1 && start_tmux; then
  :
else
  echo "tmux unavailable or unusable here; falling back to background processes" >&2
  start_background
fi

echo "DTU         -> http://localhost:$DTU_PORT"
echo "inference_proxy -> http://localhost:$IMAGE_PROXY_PORT"
echo "shopify     -> http://localhost:$SHOPIFY_PORT"
echo "dashboard   -> http://localhost:$DASHBOARD_PORT"
