#!/usr/bin/env bash
# scripts/smoke_payment.sh — manual end-to-end x402 round-trip via `ows pay request`.
#
# Prereqs:
#   - DTU running on http://localhost:8000 (start_all.sh or `uvicorn dtu.main:app --port 8000`)
#   - inference_proxy running on http://localhost:8001 (`uvicorn inference_proxy.main:app --port 8001`)
#   - .env populated with DTU_TREASURY, SOLANA_NETWORK_CAIP, USDC_MINT_DEVNET, X402_FACILITATOR_URL
#   - `ows wallet create --name creative-roulette` already run, funded on Solana devnet
#   - `ows policy create --file ./policies/spending-cap.json` already applied
#
# Fallback if `ows pay request` is unavailable: use curl + a manually-signed
# X-PAYMENT header (see x402 docs). The wire-format tests in tests/dtu/ and
# tests/inference_proxy/ verify the 402 challenge body SDK-agnostically.

set -euo pipefail

DTU_URL="${DTU_URL:-http://localhost:8000}"
IMG_URL="${IMG_URL:-http://localhost:8001}"

echo "=== 1. Bare curl to /topup → expect 402 challenge ==="
curl -sS -X POST "$DTU_URL/act_X/topup" \
  -H "content-type: application/json" \
  -d '{"amount_usdc": "25"}' | tee /tmp/topup_402.json
echo
echo

echo "=== 2. ows pay request → POST /act_X/topup ==="
ows pay request \
  --url "$DTU_URL/act_X/topup" \
  --method POST \
  --json '{"amount_usdc": "25"}' \
  --wallet creative-roulette
echo

echo "=== 3. Verify balance ==="
sqlite3 "${DTU_DB_PATH:-dtu/dtu.sqlite}" \
  "SELECT account_id, balance_cents FROM account_balance WHERE account_id='act_X'"
echo

echo "=== 4. Bare curl to /v1/images/generate → expect 402 challenge ==="
curl -sS -X POST "$IMG_URL/v1/images/generate" \
  -H "content-type: application/json" \
  -d '{"prompt": "a red apple on a wooden table"}' | tee /tmp/image_402.json
echo
echo

echo "=== 5. ows pay request → POST /v1/images/generate ==="
ows pay request \
  --url "$IMG_URL/v1/images/generate" \
  --method POST \
  --json '{"prompt": "a red apple on a wooden table"}' \
  --wallet creative-roulette
echo

echo "=== DONE. Cached PNG should be at: ==="
echo "$IMG_URL/img/$(printf 'a red apple on a wooden table' | shasum -a 256 | awk '{print $1}').png"
