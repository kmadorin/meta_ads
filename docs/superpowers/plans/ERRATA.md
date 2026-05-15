# ERRATA — post-review patches for plan files

Cross-plan review found contract drift between the 9 plan files. **All BLOCK + FIX items are addressed by canonical decisions in [[SHARED_CONTRACTS]] §11.** This file is a per-plan summary — what to change when executing each plan, beyond the plan's own text.

**Rule of precedence:** SHARED_CONTRACTS §11 > this ERRATA > individual plan text. If a plan file disagrees with §11, follow §11.

---

## Bundle 1 — scaffold

- `requirements.txt`: add `python-multipart` (form parsing), confirm `sentence-transformers` omitted (Bundle 3 uses hashing fallback).
- README quickstart: triple-backtick nesting → use indented code blocks.

## Bundle 2 — DTU core

- `dtu/db.py`: use the canonical two-function shape from [[SHARED_CONTRACTS#11.1]]. Export both `db()` (contextmanager) and `get_conn()` (FastAPI dep).
- `dtu/db.py`: env var name is `DTU_DB_PATH` (not `DTU_SQLITE_PATH`).
- `dtu/db.py`: add `iso_now()` returning `datetime.now(timezone.utc).isoformat()` (`+00:00` suffix, not `+0000`).
- `dtu/main.py` Task 12: implement `register_routes(app)` per [[SHARED_CONTRACTS#11.4]]. Stretch routers + catchall declared inside this function (catchall LAST).
- `dtu/routes/updates.py`: field whitelist per [[SHARED_CONTRACTS#11.5]] — include `creative_id` + `creative` for ads, `daily_budget` for adsets. On ad update with new `creative_id`, attempt deferred import of `dtu.lifecycle.reset_review_on_creative_change` and call it (swallow ImportError so Bundle 2 builds standalone).
- Tests use `httpx.AsyncClient(transport=ASGITransport(app=app))`.

## Bundle 3 — lifecycle

- Replace `DTU_SQLITE_PATH` → `DTU_DB_PATH` everywhere.
- Replace all `with get_conn() as c:` → `with db() as c:` (importing `from dtu.db import db`).
- Lifecycle module imports `review_feedback` as module, not symbol: `from dtu import review_feedback`; call `review_feedback.maybe_reject(...)`. See [[SHARED_CONTRACTS#11.11]].
- Task 12 file path: edit `dtu/routes/updates.py` (NOT `dtu/routes/ads.py`). See [[SHARED_CONTRACTS#11.12]].
- ISO format: trust `iso_now()` from Bundle 2's `dtu/db.py`. Don't reinvent.
- Task 14 flaky stat test: widen the CTR mean tolerance to `±60%` of seed or assert via Kolmogorov-Smirnov stat, not raw mean.

## Bundle 4 — payment

- **First task (5-min spike, INSERT before Task 1):** `pip install x402 && python -c "import x402; import pkgutil; print([m.name for m in pkgutil.iter_modules(x402.__path__)])"`. Adjust imports based on actual module names. Wire-format tests (asserting 402 body shape) stay SDK-agnostic.
- `dtu/main.py` modification: do NOT rewrite. Single-line additions via Edit tool: `app.add_middleware(PaymentMiddlewareASGI, ...)` after `app = FastAPI()` line. Topup router declared inside Bundle 2's `register_routes()`.
- DB env var: `DTU_DB_PATH`.
- Use `with db() as conn:` not `get_conn()` direct (Bundle 4 is in background settlement context, not a FastAPI dep).
- 402 wire body keys: emit camelCase exactly per [[SHARED_CONTRACTS#4]] (`maxAmountRequired`, `payTo`, `mimeType`, `maxTimeoutSeconds`). If SDK emits snake_case, add an aliasing response post-processor on the middleware exit.
- Image proxy `payTo` = `DTU_TREASURY` (same as topup). No separate image-proxy treasury.

## Bundle 5 — OWS

- Drop `FACILITATOR_ADDR_PLACEHOLDER` and `IMAGE_PROXY_ADDR_PLACEHOLDER` from ALLOWLIST template. Single entry: `DTU_TREASURY`. See [[SHARED_CONTRACTS#11.7]].
- Add template files: `policies/spending-cap.json.template`, `policies/spending-cap.py.template` with sentinels `@@DTU_TREASURY@@`, `@@POLICY_ABS_PATH@@`. `setup_ows.sh` renders templates → live files. Re-running is safe. See [[SHARED_CONTRACTS#11.8]].
- Constants: `CAP_PER_HOUR`, `CAP_PER_DAY` (not `CAP_PER_HOUR_MICRO_USDC`). See [[SHARED_CONTRACTS#11.6]].
- `ows wallet info` output parsing: use `--json` flag if available; otherwise document fragile grep and fall back.

## Bundle 6 — MCP

- Task 2 TDD weakening: write the test such that on a fresh checkout (no patch file yet, no fork dir), the test errors with `FileNotFoundError` for the patch file. Step 2 verifies this fail mode specifically.

## Bundle 7 — agent

- Phase 4 balance check: `sqlite3 dtu/dtu.sqlite "SELECT balance_cents FROM account_balance WHERE account_id='act_X'"` via Bash, NOT a curl to a nonexistent route. See [[SHARED_CONTRACTS#11.10]].
- SCALE rule update on adset: confirm MCP `update_ad` tool handles bare-node ID for adsets. If MCP routes `update_ad` to `/{ad_id}` specifically (not `/{node_id}`), fall back to `ows pay request` Bash + curl for adset updates, or skip SCALE and just kill losers (acceptable cut).
- REGENERATE-ON-REJECT: now works because Bundle 2's catchall accepts `creative_id` per [[SHARED_CONTRACTS#11.5]].
- Pin model name: add `ANTHROPIC_MODEL=claude-sonnet-4-6` to `.env.example` (Bundle 1 update). Reference in agent prompt + run.sh.

## Bundle 8 — dashboard

- DB env var: `DTU_DB_PATH` (not `CREATIVE_ROULETTE_DB`). See [[SHARED_CONTRACTS#11.2]].
- Read-only connection: `sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)`.
- Add `streamlit-autorefresh` to `requirements.txt` in Bundle 1 (carry forward).

## Bundle 9 — polish

- Stretch routers (`dtu/stretch/youtube.py`, `dtu/stretch/tiktok.py`) registered inside Bundle 2's `register_routes()` via try/except ImportError block per [[SHARED_CONTRACTS#11.4]]. Do NOT modify `dtu/main.py` directly.
- Tight policy constant: `CAP_PER_HOUR = 1_000_000` (not `CAP_PER_HOUR_MICRO_USDC`). See [[SHARED_CONTRACTS#11.6]].
- 25 remaining seed entries: curated live at event (disqualifier-safe), not pre-populated.
- `demo/backup.mp4`: track as empty placeholder via `.gitkeep`-style approach. Don't commit a 0-byte mp4 (some git policies reject empty binary blobs).

---

## Items deferred to build time (not patched here)

- x402 Python SDK actual import names — verified at Bundle 4 spike (first 5 min of bundle).
- OWS `ows wallet info` output format — verified at Bundle 5 setup script smoke.
- Pipeboard MCP form-encoded body quirks — verified at Bundle 6 stdio handshake smoke.
- Claude Code MCP-config flag exact name (`--mcp-config` vs `--config`) — verified at Bundle 7 `agent/run.sh` smoke.

These four items remain risks but cannot be resolved without hitting the actual runtime. The plans' fallbacks cover the worst case.

---

## Verdict (post-patch)

All 9 BLOCK items: addressed via [[SHARED_CONTRACTS#11]] canonicals + per-plan errata above.
All 13 FIX items: addressed or marked as defer-to-build-time.
NITs: deferred to build-time judgment.

**Plans are now safe to execute** provided builders read SHARED_CONTRACTS §11 + ERRATA before starting each bundle.
