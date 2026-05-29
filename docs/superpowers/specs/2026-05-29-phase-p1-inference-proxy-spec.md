# Phase P1 — inference_proxy Spec

**Date:** 2026-05-29
**Status:** Ready to implement.
**Repo root:** `/Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/meta_ads`
**Worktree:** `feat/p1-inference-proxy` · **Parallel group:** A · **Depends on:** P0 merged.
**Authoritative contracts:** `docs/superpowers/specs/2026-05-29-shared-contracts.md` — this phase **OWNS §2 (inference_proxy)** and **reuses §1 (x402 wire shape)** verbatim-as-pattern. Master design: `2026-05-29-creative-roulette-cleaned-design.md` (§2 money flow ①, §7 ports).

---

## 1. Goal

Refactor the existing `image_proxy/` service into `inference_proxy/` on **port 8001**, exposing an x402-gated image-generation endpoint that matches shared-contracts §2 exactly. This is money flow ① ("every brain cycle on-chain"): the agent's Creator sub-agent (P3) pays per generated image via pay.sh x402, and the settle is visible on Solana devnet. Images only — no video, no text proxy.

The work is mostly a rename + an endpoint/response-shape change. The x402 wire behavior is **already implemented** in `dtu/x402_asgi.py` (the canonical middleware, shared-contracts §1) and is reused unchanged except for a new resolver and price.

---

## 2. Scope

In scope (shared-contracts §2 + §1):

1. **Rename** the package directory `image_proxy/` → `inference_proxy/` and the module `image_proxy.main` → `inference_proxy.main`. Move the cache dir default from `image_proxy/cache` → `inference_proxy/cache`.
2. **New endpoint** `POST /v1/images/generate` (replaces `POST /image/generate`):
   - Request body: `{"prompt": str, "size": "1024x1024"}` (`size` optional; default `"1024x1024"`).
   - x402-gated at a **fixed $0.039 USDC = 39000 micro** (was $0.04 / 40000). Reuse the §1 wire pattern from `dtu/x402_asgi.py`: `PAYMENT-SIGNATURE` (v2, preferred) and `X-PAYMENT` (v1) accepted; `extra.feePayer` required; `maxAmountRequired` → `amount` translation when forwarding to the facilitator `/verify` + `/settle`; `x402Version: 2`.
   - On settle (200) returns: `{"url": str, "cache_hit": bool, "cost_usdc": 0.039, "prompt_sha256": str}`.
3. **SHA256 cache** keyed by `prompt`. A cache hit **still emits 402** (so the on-chain settle stays visible) and then returns the cached bytes' URL. Bytes served at `GET /img/{sha256}.png` via the static mount.
4. **Upstream generation:** OpenRouter `google/gemini-2.5-flash-image` when `OPENROUTER_API_KEY` or `OPENAI_API_KEY` is set to a real value; otherwise return the existing **67-byte placeholder PNG** (`_placeholder_png()` — keep behavior, do not change the bytes).
5. `GET /healthz` → `{"ok": true}`.
6. `GET /` → `{"service": "inference_proxy", "status": "ok"}` (updated name).
7. **Update all references:** `scripts/start_all.sh`, `scripts/smoke.sh`, `scripts/smoke_payment.sh`, tests under `tests/image_proxy/` + `tests/test_image_proxy_hello.py`, and the `IMAGE_PROXY_PORT`/`IMAGE_PROXY_CACHE_DIR` env usage. Keep the `IMAGE_PROXY_PORT` env var name working as a fallback for the port (so existing `.env` keeps working) but the canonical service name is `inference_proxy`.
8. Keep `pytest` green (full suite, not just this phase).

Out of scope (non-goals):

- Video generation, text proxy, multi-model routing, streaming. Images only.
- Writing to the DTU DB (`tx_log`) from this service — the caller records spend (unchanged).
- Changing `dtu/x402_asgi.py`'s middleware class behavior. We only **add** an `inference_resolver` (or reuse the existing `image_resolver` re-pointed) — the resolver lives wherever §1 mandates (see §5 file structure).
- Real on-chain settlement in tests — the facilitator is **mocked** (no network in pytest).
- Pre-flight token counting / dynamic pricing — price is fixed (master design §8).

---

## 3. Inputs

- **Env** (read at request time, never hardcode — shared-contracts §1, §7): `SOLANA_NETWORK_CAIP`, `USDC_MINT_DEVNET`, `INFERENCE_TREASURY` (falls back to `DTU_TREASURY` if unset — see note below), `X402_FACILITATOR_URL`, `IMAGE_PROXY_PORT` (port, default 8001), `IMAGE_PROXY_CACHE_DIR` (cache dir), `OPENROUTER_API_KEY` / `OPENAI_API_KEY` (upstream).
  - **Treasury note:** shared-contracts §7 lists `inference-treasury` as the settle destination for this service. `.env` currently exposes only `DTU_TREASURY`. The resolver reads `INFERENCE_TREASURY` and falls back to `DTU_TREASURY` if `INFERENCE_TREASURY` is unset, so the demo works today and the dedicated wallet drops in without code change. Document this in the resolver.
- **Request body:** `{"prompt": str, "size"?: str}`.
- **Payment header:** `PAYMENT-SIGNATURE` (preferred) or `X-PAYMENT`, base64-encoded payment payload (signed by pay.sh on the client; this service does not sign).

## 4. Outputs

- **402 challenge** (no/invalid payment): body conforms to §1 —
  `{"x402Version": 2, "error": "<reason>", "accepts": [{"scheme": "exact", "network": "<CAIP>", "maxAmountRequired": "39000", "asset": "<USDC mint>", "payTo": "<treasury>", "resource": "<absolute url>", "description": "...", "mimeType": "application/json", "maxTimeoutSeconds": 60, "extra": {"feePayer": "<feePayer>"}}]}`.
- **200 settle:** `{"url": "http://<host>/img/<sha256>.png", "cache_hit": bool, "cost_usdc": 0.039, "prompt_sha256": "<sha256>"}`.
- **PNG bytes:** `GET /img/{sha256}.png` → `200`, `content-type: image/png`.
- **Health:** `GET /healthz` → `{"ok": true}`.

## 5. File structure (exact paths)

```
inference_proxy/
  __init__.py                         # CREATE (empty, package marker)
  main.py                             # MOVE from image_proxy/main.py, then MODIFY
  cache/                              # cache dir (gitignored content; .gitkeep optional)
image_proxy/                          # DELETE entire dir after move
dtu/
  x402_asgi.py                        # MODIFY: add inference_resolver ($0.039, /v1/images/generate, INFERENCE_TREASURY)
scripts/
  start_all.sh                        # MODIFY: image_proxy.main:app → inference_proxy.main:app; pidfile/log names
  smoke.sh                            # MODIFY: comment/var names (still curls :8001/ )
  smoke_payment.sh                    # MODIFY: /image/generate → /v1/images/generate
tests/
  test_image_proxy_hello.py           # MODIFY: import inference_proxy; expect service name "inference_proxy"
  inference_proxy/                    # MOVE from tests/image_proxy/
    __init__.py
    test_inference_402.py             # was test_image_402.py — MODIFY path/price/feePayer assertions
    test_inference_cache.py           # was test_image_cache.py — MODIFY + add facilitator mock
    test_static_mount.py              # MODIFY import only
    test_healthz.py                   # CREATE
  image_proxy/                        # DELETE entire dir after move
```

The service module `inference_proxy/main.py` imports the middleware + resolver from `dtu.x402_asgi` (same import site as today). The resolver function name is `inference_resolver`; keep `image_resolver` only if other code still imports it (it does not, per grep — safe to rename/replace, but renaming is the cleaner choice; if kept for `tests/dtu/test_x402_middleware.py` compatibility, note that test targets `dtu.x402_middleware.build_image_route_config`, a different module, so `image_resolver` in `x402_asgi.py` may be replaced).

## 6. Acceptance criteria

All via `pytest` with the facilitator **mocked** (no network). Run from repo root with `PYTHONPATH` defaulting to root.

1. **402 challenge shape correct** (`test_inference_402.py`): `POST /v1/images/generate` with no payment header → `402`; body `x402Version == 2`; `accepts[0]`: `scheme == "exact"`, `maxAmountRequired == "39000"`, `asset`, `payTo`, `network` read from env, `mimeType == "application/json"`, `maxTimeoutSeconds == 60`, and **`extra.feePayer` present and non-empty**, `resource == "http://test/v1/images/generate"`.
2. **With payment returns image** (`test_inference_cache.py::test_cache_miss_*`): mock the facilitator so `/verify` returns `{"isValid": true}` and `/settle` returns `{"success": true, "transaction": "FakeSig"}`; `POST` with `X-PAYMENT: <b64>` → `200`, body `{"url": endswith "/img/<sha>.png", "cache_hit": false, "cost_usdc": 0.039, "prompt_sha256": "<sha>"}`; PNG written to cache dir.
3. **Cache hit path** (`test_inference_cache.py::test_cache_hit_*`): pre-write `<sha>.png`; with mocked-OK facilitator, `POST` returns `200`, `cache_hit == true`, and `generate_image_bytes` is **not** called (the 402-then-settle still occurs — i.e. the request still passes through the gate).
4. **Static serve** (`test_static_mount.py`): `GET /img/<name>.png` returns `200` with `\x89PNG` prefix.
5. **Healthz** (`test_healthz.py`): `GET /healthz` → `200`, `{"ok": true}`.
6. **Root** (`test_image_proxy_hello.py`): `GET /` → `{"service": "inference_proxy", "status": "ok"}`.
7. **Placeholder fallback unchanged:** with no API key, `generate_image_bytes` returns exactly the existing placeholder PNG bytes (length asserted in a unit test).
8. **Full suite green:** `python -m pytest -q` passes (no `image_proxy` import errors remain anywhere).
9. **Smoke:** `scripts/smoke.sh` returns `200` for `:8001/` when the service runs; `scripts/smoke_payment.sh` references `/v1/images/generate` and the correct sha URL.

## 7. References

- shared-contracts **§1** (x402 wire shape, CANONICAL = `dtu/x402_asgi.py`) — conform exactly.
- shared-contracts **§2** (inference_proxy) — this phase produces it; P3 Creator + P5 consume it.
- shared-contracts **§7** (wallets: `inference-treasury` is the settle destination).
- master design **§2** (money flow ①), **§5** (P1 row), **§7** (port 8001).
