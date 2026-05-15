#!/usr/bin/env bash
set -euo pipefail

PORT="${DASHBOARD_PORT:-8501}"
DB_PATH="${DTU_DB_PATH:-dtu/dtu.sqlite}"
LOG_FILE="${TMPDIR:-/tmp}/streamlit-dashboard-smoke.log"

if [[ ! -f "$DB_PATH" ]]; then
  echo "smoke: no DB at $DB_PATH - start DTU first" >&2
  exit 1
fi

if command -v streamlit >/dev/null 2>&1; then
  RUNNER=(streamlit run dashboard/app.py)
elif command -v python3 >/dev/null 2>&1; then
  RUNNER=(python3 -m streamlit run dashboard/app.py)
else
  RUNNER=(python -m streamlit run dashboard/app.py)
fi

DTU_DB_PATH="$DB_PATH" "${RUNNER[@]}" \
  --server.port "$PORT" \
  --server.headless true \
  --browser.gatherUsageStats false \
  >"$LOG_FILE" 2>&1 &
STREAMLIT_PID=$!
trap 'kill "$STREAMLIT_PID" 2>/dev/null || true' EXIT

for _ in $(seq 1 50); do
  if curl -fsS "http://localhost:$PORT/" >/dev/null; then
    echo "dashboard OK"
    exit 0
  fi
  sleep 0.2
done

echo "dashboard FAILED to come up" >&2
tail -n 50 "$LOG_FILE" >&2 || true
exit 1
