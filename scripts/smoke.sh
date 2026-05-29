#!/usr/bin/env bash
# Smoke-check that all three services answer GET / with 200.
set -euo pipefail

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

curl_code() {
  local code
  code="$(curl -o /dev/null -s -w "%{http_code}" --max-time 5 "$1" || true)"
  if [[ -z "$code" ]]; then
    code="000"
  fi
  echo "$code"
}

dtu_code=$(curl_code "http://localhost:${DTU_PORT}/")
inference_code=$(curl_code "http://localhost:${IMAGE_PROXY_PORT}/")
dash_code=$(curl_code "http://localhost:${DASHBOARD_PORT}/")

echo "$dtu_code $inference_code $dash_code"

if [[ "$dtu_code" == "200" && "$inference_code" == "200" && "$dash_code" == "200" ]]; then
  exit 0
else
  exit 1
fi
