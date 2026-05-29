# Phase P0 — Pre-flight Spec

**Date:** 2026-05-29
**Status:** Ready to implement
**Worktree:** `feat/p0-preflight` · run FIRST, alone (no parallel) · depends on nothing.
**Owns:** `2026-05-29-shared-contracts.md` **§3 (DTU extensions)** — conform exactly; do not touch other contract sections.

---

## 1. Goal

P0 is the BLOCKING prerequisite for the Creative Roulette finale. It extends the existing Meta DTU
(`dtu/`, FastAPI + SQLite on `:8000`) so the downstream parallel phases (P4 Ads Manager UI, P5 outer
loop) read **real, persisted, biasable** insight numbers. Concretely it must:

1. Make `insights_sampler` emit `hook_rate` and `hold_rate` alongside the existing metrics.
2. Make `GET /{ad_id}/insights` **persist** every computed snapshot into `insights_snapshots`.
3. Add a nullable `destiny TEXT` column to `ads` (idempotent migration).
4. Add `POST /sim/destiny_schedule` to set destiny per ad.
5. Make `insights_sampler` read `destiny` to bias the beta-CTR / hold-rate / ROAS draws and force the
   `REJECT` review path — guaranteeing one of each agent decision (KILL / SCALE / ROTATE / REGEN)
   fires per 5-sim-day run.
6. Add `GET /top_ad` returning the highest-ROAS ad id, backed by `get_top_performing_ad_id()`.

This is the authoritative source of behavior for these six items: the full contract text lives in
`2026-05-29-shared-contracts.md` §3 and is NOT restated here — conform to it exactly.

## 2. Scope

In scope: `dtu/insights_sampler.py`, `dtu/db.py`, `dtu/routes/insights.py`, `dtu/routes/sim.py`,
`dtu/review_feedback.py` (force-reject hook only), plus new tests under `tests/dtu/` and `tests/`.

Out of scope (NON-GOALS):
- No changes to existing route signatures, response envelopes (`{"data": [...], "paging": {...}}`),
  the lifecycle FSM (`dtu/lifecycle.py` state transitions), `review_feedback` random behavior for
  ads with no destiny, or `decision_log`. These stay byte-for-byte compatible.
- No new services, ports, x402 endpoints, MCP tools, or UI. (Those are P1–P6.)
- No removal of the existing `ctr`/`cpm`/`impressions`/`clicks`/`conversions`/`purchase_roas` fields
  or the existing Meta-shaped string/list encodings.
- No backfill of historic snapshots; persistence starts at first poll after merge.

## 3. Inputs

- `seed/seed_ads.json` — seed corpus (`approx_ctr`, `approx_roas`, `body_text`) used by `nearest_seed`.
- `ads.lifecycle_state` (`PENDING_REVIEW`/`ACTIVE`/`LEARNING`/`STEADY`/`FATIGUING`/`REJECTED`) — already
  drives base impressions in the sampler.
- NEW `ads.destiny` (nullable enum) — biases the draws.
- `sim_state` clock (`epoch_real`, `multiplier`, `ticked_sim_days`) via `dtu.lifecycle.sim_now()`.

## 4. Outputs

- `insights` response rows AND `insights_snapshots` rows now carry `hook_rate` and `hold_rate`
  (float 0–1) next to existing fields. (`insights_snapshots` already stores `ctr`, `cpm`,
  `impressions`, `clicks`, `spend_cents`, `conversions`, `purchase_roas` — gain two REAL columns.)
- A persisted row in `insights_snapshots` for every `GET /{ad_id}/insights` poll.
- `ads.destiny` column populated via `POST /sim/destiny_schedule`.
- `GET /top_ad` → `{"ad_id": "<id>"}` (or `{"ad_id": null}` when no eligible ad).

### Destiny enum → effect (the bias map)

`destiny ∈ {WINNER, WINNER_2, LOSER, FATIGUE, REJECT, DERIVATIVE, ORGANIC}` (per §3). The sampler
applies a multiplicative/clamping bias so a 5-sim-day run guarantees each agent decision fires:

| destiny | hook_rate | hold_rate | roas | review path | drives decision |
|---|---|---|---|---|---|
| `WINNER`    | high (~0.85) | high (~0.80) | high (×2.2) | normal | SCALE |
| `WINNER_2`  | high (~0.80) | high (~0.75) | high (×2.0) | normal | SCALE (2nd) |
| `LOSER`     | low (~0.10)  | low (~0.08)  | low (×0.3)  | normal | KILL |
| `FATIGUE`   | mid (~0.45)  | decaying (~0.20) | mid (×1.0) | normal | ROTATE |
| `REJECT`    | n/a | n/a | n/a | FORCE reject | REGEN |
| `DERIVATIVE`| mid-high (~0.6) | mid (~0.5) | mid (×1.3) | normal | (none required) |
| `ORGANIC`   | mid (~0.5) | mid (~0.5) | mid (×1.1) | normal | (none required) |

`hook_rate`/`hold_rate`/`roas` for ads with `destiny IS NULL` are unchanged from a neutral draw
(no regression for the existing tests, which insert ads with no destiny).

## 5. File structure (exact paths)

**Modify:**
- `dtu/db.py` — add `hook_rate REAL` + `hold_rate REAL` to the `insights_snapshots` CREATE; add an
  idempotent migration in `init_db()` adding `ads.destiny TEXT` and the two snapshot columns when an
  older DB lacks them (SQLite has no `IF NOT EXISTS` for `ADD COLUMN`; detect via `PRAGMA table_info`).
- `dtu/insights_sampler.py` — `sample_insights` emits `hook_rate`/`hold_rate`; read `ad_row["destiny"]`
  and apply the bias map; add `force_reject_for_destiny(destiny)` helper used by the review path.
- `dtu/review_feedback.py` — `maybe_reject(ad_id, rng=None, destiny=None)`: when `destiny == "REJECT"`
  return a deterministic reason; otherwise unchanged.
- `dtu/routes/insights.py` — pass `destiny` into the sampler payload; INSERT each computed snapshot
  into `insights_snapshots` (both `/{ad_id}/insights` and `/act_{account_id}/insights`); add
  `get_top_performing_ad_id()` + `GET /top_ad`.
- `dtu/routes/sim.py` — add `POST /sim/destiny_schedule`.
- `dtu/lifecycle.py` — pass the ad's `destiny` into `review_feedback.maybe_reject` so the forced
  REJECT actually flips lifecycle to `REJECTED` (single call-site change, no FSM edit).

**Create (tests):**
- `tests/dtu/test_destiny_schedule.py`
- `tests/dtu/test_top_ad.py`
- `tests/test_insights_persistence.py`
- additions to `tests/test_insights_sampler.py` (hook/hold + destiny bias)

## 6. Acceptance criteria

- AC1: `sample_insights(...)` returns `hook_rate` and `hold_rate` as floats in `[0, 1]`.
- AC2: After one `GET /{ad_id}/insights`, exactly one row exists in `insights_snapshots` for that ad
  with non-null `hook_rate`/`hold_rate`; a second poll within the same 60-sim-sec bucket reuses the
  cached sample and writes at most one snapshot per bucket (no duplicate spam).
- AC3: `PRAGMA table_info(ads)` includes `destiny`; `init_db()` is idempotent on a DB that already has
  the column (no exception, no duplicate column).
- AC4: `POST /sim/destiny_schedule` with `[{"ad_id": "...", "destiny": "WINNER"}]` sets the column;
  returns the count updated; unknown destiny → 400; unknown ad_id → skipped (not an error).
- AC5: With destinies `WINNER`, `LOSER`, `FATIGUE`, `REJECT` assigned across ads, over a sampled run
  the `WINNER` ad's mean ROAS > `LOSER` ad's mean ROAS; the `REJECT` ad's lifecycle reaches `REJECTED`
  with `review_feedback` set; `LOSER` hook/hold means are materially below `WINNER`.
- AC6: `GET /top_ad` returns the ad id with the highest persisted ROAS; `{"ad_id": null}` when no
  snapshots exist.
- AC7: The DTU-scoped suite stays green:
  `pytest tests/dtu/ tests/test_insights_sampler.py tests/test_insights_routes.py tests/test_sim.py tests/test_lifecycle.py tests/test_db.py tests/test_insights_persistence.py -p no:randomly -q`
  → all pass. Existing response shapes unchanged.

## 7. Non-goals / pre-existing baseline notes

- Two failures in `tests/image_proxy/test_image_cache.py` exist on `main` BEFORE P0 (they are P1's
  x402-gating domain, not DTU) — P0 does not touch or fix them.
- `tests/test_insights_routes.py::test_insights_cached_within_60_sim_sec` is timing-flaky under the
  full suite (passes in isolation). P0 must not make it worse; persistence is keyed off the same
  60-sim-sec bucket so it does not change cache semantics.
